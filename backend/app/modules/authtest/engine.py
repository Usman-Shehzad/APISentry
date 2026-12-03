"""Authentication tester engine: sends three credential-less probes to GET/HEAD endpoints.

Pure with respect to the database: an HTTP client and endpoint descriptions in, observations out.
Safety: only safe methods are sent, the URL is always the registered base URL plus a spec path,
redirects are not followed, and the number of endpoints is capped.
"""

import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx
import jwt

from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

SAFE_METHODS = {"GET", "HEAD"}
MAX_ENDPOINTS = 100
MAX_BODY = 2000
PAUSE_SECONDS = 0.1  # courtesy delay between requests
_PATH_OK = re.compile(r"^/[A-Za-z0-9._~!$&'()*+,;=:@%/{}\-]*$")


@dataclass(frozen=True)
class Target:
    endpoint_id: int
    method: str
    path: str


@dataclass
class RunResult:
    drafts: list[FindingDraft] = field(default_factory=list)
    tested: list[Target] = field(default_factory=list)
    unreachable: int = 0


def _forged_expired_jwt() -> str:
    """Structurally valid JWT whose exp is in the past, signed with a throwaway key."""
    return jwt.encode({"sub": "1", "exp": int(time.time()) - 3600}, "apisentry-probe-key-0123456789abcdef", "HS256")


PROBES = (
    ("auth.no_token_accepted", "no credentials", None, "No credentials were sent"),
    ("auth.malformed_token_accepted", "malformed token", "Bearer not-a-valid-token", "A malformed bearer token was sent"),
    ("auth.expired_token_accepted", "forged expired JWT", None, "A forged, already-expired JWT was sent"),
)


def fill_path(path: str) -> str | None:
    """Replace `{param}` with a placeholder. None if the path is not safe to request."""
    if not _PATH_OK.match(path) or ".." in path:
        return None
    return re.sub(r"\{[^}]*\}", "1", path)


def _evidence(label: str, request: httpx.Request, response: httpx.Response, note: str) -> EvidenceDraft:
    return EvidenceDraft(
        label=label,
        account_context="unauthenticated",
        request_method=request.method,
        request_url=str(request.url),
        request_headers=dict(request.headers),
        response_status=response.status_code,
        response_headers=dict(response.headers),
        response_body=response.text[:MAX_BODY] if request.method != "HEAD" else None,
        note=note,
    )


def run(
    client: httpx.Client, base_url: str, targets: Sequence[Target], *, pause: float = PAUSE_SECONDS
) -> RunResult:
    result = RunResult()
    base = base_url.rstrip("/")
    expired = _forged_expired_jwt()
    for target in targets[:MAX_ENDPOINTS]:
        filled = fill_path(target.path)
        if filled is None or target.method not in SAFE_METHODS:
            continue
        url = f"{base}{filled}"
        result.tested.append(target)
        for check_id, label, auth_header, note in PROBES:
            headers = {"User-Agent": "APISentry-auth-test"}
            if auth_header:
                headers["Authorization"] = auth_header
            elif check_id == "auth.expired_token_accepted":
                headers["Authorization"] = f"Bearer {expired}"
            try:
                response = client.request(target.method, url, headers=headers)
            except httpx.HTTPError:
                result.unreachable += 1
                continue
            finally:
                if pause:
                    time.sleep(pause)
            if not 200 <= response.status_code < 300:
                continue
            result.drafts.append(
                FindingDraft(
                    check_id=check_id,
                    title=f"{target.method} {target.path} accepted a request with {label}",
                    description=(
                        f"The specification says this endpoint requires authentication, but it answered "
                        f"{response.status_code} to a request with {label}. The response may still be generic "
                        "or public content, so review the evidence to confirm that protected data is exposed."
                    ),
                    severity=Severity.high if check_id == "auth.no_token_accepted" else Severity.critical,
                    confidence=Confidence.medium,
                    owasp_category="API2:2023",
                    remediation="Reject requests without a valid, unexpired token with 401 before any handler runs.",
                    endpoint_id=target.endpoint_id,
                    method=target.method,
                    path=target.path,
                    evidence=[_evidence(label.capitalize(), response.request, response, note)],
                )
            )
    return result
