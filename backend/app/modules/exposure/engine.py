"""Sensitive-data exposure check (OWASP API3): what do real responses actually contain?

GET/HEAD only, registered base URL only, capped endpoints and body size. Detected values are masked before
anything leaves this module, so findings and evidence never hold the raw data.
"""

import time
from dataclasses import dataclass, field

import httpx

from app.modules.authtest.engine import fill_path
from app.modules.exposure import detectors
from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

MAX_ENDPOINTS = 40
MAX_BYTES = 200_000
PAUSE_SECONDS = 0.1
CHECK_ID = "exposure.sensitive_data"
_RANK = {"medium": 1, "high": 2, "critical": 3}


@dataclass(frozen=True)
class Target:
    endpoint_id: int
    method: str
    path: str


@dataclass
class RunResult:
    drafts: list[FindingDraft] = field(default_factory=list)
    checked: list[Target] = field(default_factory=list)  # endpoints that answered 2xx (so their absence is meaningful)
    unreachable: int = 0
    skipped: int = 0


def _draft(target: Target, who: str, resp: httpx.Response, scan: detectors.ScanResult) -> FindingDraft:
    paths = detectors.dedupe_paths(scan.hits)
    worst = max((detectors.KINDS[k][0] for k in paths), key=lambda s: _RANK[s])
    labels = [detectors.KINDS[k][1] for k in paths]
    secret = any(k in detectors.SECRET_KINDS for k in paths)
    parts = [
        f"{detectors.KINDS[k][1]}: {', '.join(v[:8])}{' …' if len(v) > 8 else ''} ({scan.kinds[k]} value(s))"
        for k, v in paths.items()
    ]
    desc = (
        f"The response of {target.method} {target.path}, fetched {who}, contains data that should not normally be "
        "returned to a client. Found in field(s): " + "; ".join(parts) + ". Values are masked in the evidence. "
        + (
            "Secrets and credentials should never appear in API responses."
            if secret
            else "Check that this data belongs to the caller and that the endpoint needs to return it."
        )
    )
    return FindingDraft(
        check_id=CHECK_ID,
        title=f"{target.method} {target.path} exposes {', '.join(labels)}",
        description=desc,
        severity=Severity(worst),
        confidence=Confidence.medium if secret else Confidence.low,
        owasp_category="API3:2023",
        remediation="Return only the fields a client needs, never secrets or credentials, and mask or omit personal data that the caller has no need to see.",
        endpoint_id=target.endpoint_id,
        method=target.method,
        path=target.path,
        evidence=[
            EvidenceDraft(
                label=f"Response {who} (sensitive values masked)",
                account_context=who,
                request_method=resp.request.method,
                request_url=str(resp.request.url),
                request_headers=dict(resp.request.headers),
                response_status=resp.status_code,
                response_headers=dict(resp.headers),
                response_body=scan.masked[:4000],
            )
        ],
    )


def run(
    client: httpx.Client, base_url: str, targets: list[Target], *, header: tuple[str, str] | None = None,
    who: str = "anonymously", pause: float = PAUSE_SECONDS,
) -> RunResult:  # fmt: skip
    result = RunResult()
    base = base_url.rstrip("/")
    headers = {"User-Agent": "APISentry-exposure-check"}
    if header:
        headers[header[0]] = header[1]
    for target in targets[:MAX_ENDPOINTS]:
        filled = fill_path(target.path)
        if filled is None or target.method != "GET":
            result.skipped += 1
            continue
        try:
            resp = client.get(f"{base}{filled}", headers=headers)
        except httpx.HTTPError:
            result.unreachable += 1
            continue
        finally:
            if pause:
                time.sleep(pause)
        if not 200 <= resp.status_code < 300:
            continue
        result.checked.append(target)
        scan = detectors.scan_body(resp.text[:MAX_BYTES])
        if scan.hits:
            result.drafts.append(_draft(target, who, resp, scan))
    return result
