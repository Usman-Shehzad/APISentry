"""Rate-limit check (OWASP API4): does one endpoint throttle a short burst from a single caller?

This is a conformance check, not a load test. Requests are sequential (never concurrent), spread over a few
seconds, capped at MAX_REQUESTS whatever the caller asks for, GET/HEAD only, and the run stops at the first
sign of throttling or of trouble.
"""

import time
from dataclasses import dataclass, field

import httpx

from app.modules.authtest.engine import fill_path
from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

SAFE_METHODS = {"GET", "HEAD"}
MAX_REQUESTS = 50  # hard ceiling
DEFAULT_REQUESTS = 30
MIN_REQUESTS = 10
SPREAD_SECONDS = 5.0
MAX_BODY = 1000
CHECK_ID = "ratelimit.no_throttling"
_LIMIT_HEADERS = ("retry-after", "ratelimit", "ratelimit-limit", "ratelimit-remaining", "ratelimit-policy",
                  "x-ratelimit-limit", "x-ratelimit-remaining", "x-rate-limit-limit", "x-rate-limit-remaining")  # fmt: skip


@dataclass
class RunResult:
    outcome: str  # throttled | not_throttled | inconclusive
    sent: int
    detail: str
    statuses: dict[str, int] = field(default_factory=dict)
    draft: FindingDraft | None = None


def _evidence(label: str, resp: httpx.Response, method: str, note: str | None = None) -> EvidenceDraft:
    return EvidenceDraft(
        label=label, request_method=resp.request.method, request_url=str(resp.request.url),
        request_headers=dict(resp.request.headers), response_status=resp.status_code,
        response_headers=dict(resp.headers), response_body=resp.text[:MAX_BODY] if method != "HEAD" else None, note=note,
    )  # fmt: skip


def run(
    client: httpx.Client, base_url: str, method: str, path: str, *, endpoint_id: int | None = None,
    auth_header: tuple[str, str] | None = None, requests: int = DEFAULT_REQUESTS, spread: float = SPREAD_SECONDS,
) -> RunResult:  # fmt: skip
    filled = fill_path(path)
    if filled is None or method not in SAFE_METHODS:
        return RunResult("inconclusive", 0, "Only GET/HEAD endpoints with a plain path can be tested")
    total = max(MIN_REQUESTS, min(requests, MAX_REQUESTS))
    url = f"{base_url.rstrip('/')}{filled}"
    headers = {"User-Agent": "APISentry-rate-limit-check"}
    if auth_header:
        headers[auth_header[0]] = auth_header[1]

    statuses: dict[str, int] = {}
    first: httpx.Response | None = None
    for n in range(1, total + 1):
        try:
            resp = client.request(method, url, headers=headers)
        except httpx.HTTPError as exc:
            return RunResult("inconclusive", n, f"Stopped: request failed ({type(exc).__name__})", statuses)
        statuses[str(resp.status_code)] = statuses.get(str(resp.status_code), 0) + 1
        signal = next((h for h in _LIMIT_HEADERS if h in resp.headers), None)
        if resp.status_code == 429:
            return RunResult("throttled", n, f"HTTP 429 after {n} request(s)", statuses)
        if signal:
            return RunResult("throttled", n, f"The API advertises a limit ({signal} header)", statuses)
        if not 200 <= resp.status_code < 300:
            return RunResult(
                "inconclusive", n, f"Stopped: HTTP {resp.status_code}; use an endpoint (and identity) that answers 2xx",
                statuses,
            )  # fmt: skip
        first = first or resp
        if spread and n < total:
            time.sleep(spread / total)

    detail = f"All {total} requests succeeded with no 429 and no rate-limit headers"
    draft = FindingDraft(
        check_id=CHECK_ID,
        title=f"{method} {path}: no rate limiting observed in {total} requests",
        description=(
            f"{total} sequential requests from one caller over about {int(spread)} seconds all succeeded, with no "
            "HTTP 429, Retry-After or rate-limit headers. A higher limit may exist, or throttling may happen at a "
            "layer that was not exercised, so confirm the intended limit."
        ),
        severity=Severity.medium,
        confidence=Confidence.low,
        owasp_category="API4:2023",
        remediation="Limit requests per caller and per endpoint, answer 429 with Retry-After, and advertise the limit.",
        endpoint_id=endpoint_id,
        method=method,
        path=path,
        evidence=[
            _evidence("First request of the burst", first, method),
            _evidence(f"Request {total} of the burst", resp, method, detail),
        ],
    )
    return RunResult("not_throttled", total, detail, statuses, draft)
