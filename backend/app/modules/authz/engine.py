"""Function-level authorization (OWASP API5) engine.

Each endpoint has an expected minimum role. The engine calls it as every test identity and records the HTTP
status, building an allow/deny matrix. A 2xx for an identity whose role ranks below the endpoint's minimum is a
finding. Only GET/HEAD requests, only to the registered base URL; endpoints with other methods are skipped.
"""

import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import httpx

from app.modules.authtest.engine import fill_path
from app.modules.authz.roles import RANK
from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

SAFE_METHODS = {"GET", "HEAD"}
MAX_ENDPOINTS = 150
MAX_BODY = 4000
PAUSE_SECONDS = 0.1
SIMILAR_THRESHOLD = 0.85
CHECK_ID = "authz.function_level_access"


@dataclass(frozen=True)
class Identity:
    id: int
    label: str
    role: str
    header_name: str
    header_value: str


@dataclass(frozen=True)
class Target:
    endpoint_id: int
    method: str
    path: str
    min_role: str


@dataclass
class RunResult:
    drafts: list[FindingDraft] = field(default_factory=list)
    cells: dict[int, dict[int, int | None]] = field(default_factory=dict)  # endpoint -> identity -> status
    tested_endpoints: int = 0
    requests: int = 0
    skipped: int = 0  # not GET/HEAD, or the path cannot be requested safely


def _similarity(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    return SequenceMatcher(None, a[:MAX_BODY], b[:MAX_BODY]).ratio()


def _ok(resp: httpx.Response | None) -> bool:
    return resp is not None and 200 <= resp.status_code < 300


def _evidence(label: str, identity: Identity, resp: httpx.Response, method: str) -> EvidenceDraft:
    return EvidenceDraft(
        label=label,
        account_context=f"{identity.label} ({identity.role})",
        request_method=resp.request.method,
        request_url=str(resp.request.url),
        request_headers=dict(resp.request.headers),
        response_status=resp.status_code,
        response_headers=dict(resp.headers),
        response_body=resp.text[:MAX_BODY] if method != "HEAD" else None,
    )


def run(
    client: httpx.Client, base_url: str, targets: list[Target], identities: list[Identity],
    *, pause: float = PAUSE_SECONDS,
) -> RunResult:  # fmt: skip
    result = RunResult()
    base = base_url.rstrip("/")
    for target in targets[:MAX_ENDPOINTS]:
        filled = fill_path(target.path)
        if filled is None or target.method not in SAFE_METHODS:
            result.skipped += 1
            continue
        url = f"{base}{filled}"
        responses: dict[int, httpx.Response | None] = {}
        for identity in identities:
            try:
                responses[identity.id] = client.request(
                    target.method, url, headers={identity.header_name: identity.header_value}
                )
            except httpx.HTTPError:
                responses[identity.id] = None
            result.requests += 1
            if pause:
                time.sleep(pause)
        result.tested_endpoints += 1
        result.cells[target.endpoint_id] = {i: (r.status_code if r else None) for i, r in responses.items()}

        need = RANK[target.min_role]
        # A sufficiently privileged identity that got through gives us a baseline to compare against.
        baseline = next(((i, responses[i.id]) for i in identities if RANK[i.role] >= need and _ok(responses[i.id])), None)
        for identity in identities:
            resp = responses[identity.id]
            if RANK[identity.role] >= need or not _ok(resp):
                continue
            result.drafts.append(_draft(target, identity, resp, baseline))
    return result


def _draft(
    target: Target, low: Identity, resp: httpx.Response, baseline: tuple[Identity, httpx.Response] | None
) -> FindingDraft:  # fmt: skip
    similarity = None
    if baseline is not None:
        is_head = target.method == "HEAD"
        similarity = _similarity("" if is_head else baseline[1].text, "" if is_head else resp.text)
    likely = similarity is not None and similarity >= SIMILAR_THRESHOLD
    verdict = "confirmed-likely" if likely else "needs-review"
    desc = (
        f"{target.method} {target.path} is expected to require the '{target.min_role}' role, but '{low.label}' "
        f"(role '{low.role}') received HTTP {resp.status_code}"
    )
    if likely:
        desc += (
            f", with a response {int(similarity * 100)}% similar to what a privileged account receives. "
            "The server appears not to enforce function-level authorization (BFLA)."
        )
    elif similarity is not None:
        desc += f", but the response differs from the privileged one ({int(similarity * 100)}% similar); review it manually."
    else:
        desc += ". No privileged identity could be compared, so review this manually."
    evidence = [_evidence(f"Attempt as {low.label} ({low.role})", low, resp, target.method)]
    if baseline is not None:
        owner, owner_resp = baseline
        evidence.insert(0, _evidence(f"Baseline as {owner.label} ({owner.role})", owner, owner_resp, target.method))
    return FindingDraft(
        check_id=CHECK_ID,
        title=f"{target.method} {target.path}: '{low.label}' ({low.role}) reached a {target.min_role}-only function ({verdict})",
        description=desc,
        severity=Severity.high if likely else Severity.medium,
        confidence=Confidence.medium if likely else Confidence.low,
        owasp_category="API5:2023",
        remediation="Enforce role checks on the server for every privileged function, not only in the client or by hiding links.",
        method=target.method,
        path=target.path,
        discriminator=low.label,
        evidence=evidence,
    )
