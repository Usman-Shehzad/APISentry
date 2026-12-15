"""BOLA (Broken Object Level Authorization) engine.

For each object owned by one test identity, fetch it as the owner (baseline), then as every other
identity (attack). If another identity receives the owner's data, that is a suspected BOLA. Only
GET/HEAD requests are sent, only to the registered base URL, and never to anything that mutates.
"""

from dataclasses import dataclass, field
from difflib import SequenceMatcher

import httpx

from app.modules.authtest.engine import fill_path
from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

SAFE_METHODS = {"GET", "HEAD"}
MAX_OBJECTS = 100
MAX_BODY = 4000
PAUSE_SECONDS = 0.1
SIMILAR_THRESHOLD = 0.85  # body similarity above which the attacker clearly received the owner's data

CHECK_ID = "bola.cross_user_access"


@dataclass(frozen=True)
class Identity:
    id: int
    label: str
    header_name: str
    header_value: str  # already built: token_prefix + decrypted secret


@dataclass(frozen=True)
class ObjectTarget:
    ref_id: int
    method: str
    path: str
    owner: Identity
    label: str


@dataclass
class RunResult:
    drafts: list[FindingDraft] = field(default_factory=list)
    tested_objects: int = 0
    comparisons: int = 0
    no_baseline: int = 0  # owner could not fetch its own object (can't establish a baseline)
    unreachable: int = 0


def _similarity(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    return SequenceMatcher(None, a[:MAX_BODY], b[:MAX_BODY]).ratio()


def _evidence(label: str, identity: Identity, resp: httpx.Response, method: str) -> EvidenceDraft:
    return EvidenceDraft(
        label=label,
        account_context=identity.label,
        request_method=resp.request.method,
        request_url=str(resp.request.url),
        request_headers=dict(resp.request.headers),
        response_status=resp.status_code,
        response_headers=dict(resp.response.headers) if hasattr(resp, "response") else dict(resp.headers),
        response_body=resp.text[:MAX_BODY] if method != "HEAD" else None,
    )


def _request(client: httpx.Client, method: str, url: str, identity: Identity) -> httpx.Response | None:
    try:
        return client.request(method, url, headers={identity.header_name: identity.header_value})
    except httpx.HTTPError:
        return None


def run(
    client: httpx.Client, base_url: str, targets: list[ObjectTarget], all_identities: list[Identity],
    *, pause: float = PAUSE_SECONDS,
) -> RunResult:  # fmt: skip
    import time

    result = RunResult()
    base = base_url.rstrip("/")
    by_id = {i.id: i for i in all_identities}

    for target in targets[:MAX_OBJECTS]:
        filled = fill_path(target.path)
        if filled is None or target.method not in SAFE_METHODS or target.owner.id not in by_id:
            continue
        url = f"{base}{filled}"

        baseline = _request(client, target.method, url, target.owner)
        if pause:
            time.sleep(pause)
        if baseline is None:
            result.unreachable += 1
            continue
        if not 200 <= baseline.status_code < 300:
            result.no_baseline += 1
            continue
        result.tested_objects += 1
        baseline_body = baseline.text if target.method != "HEAD" else ""

        for attacker in all_identities:
            if attacker.id == target.owner.id:
                continue
            result.comparisons += 1
            attack = _request(client, target.method, url, attacker)
            if pause:
                time.sleep(pause)
            if attack is None:
                result.unreachable += 1
                continue
            if not 200 <= attack.status_code < 300:
                continue  # access denied as it should be: no finding

            similarity = _similarity(baseline_body, attack.text if target.method != "HEAD" else "")
            likely = similarity >= SIMILAR_THRESHOLD
            result.drafts.append(
                _draft(target, attacker, baseline, attack, similarity, likely)
            )
    return result


def _draft(
    target: ObjectTarget, attacker: Identity, baseline: httpx.Response, attack: httpx.Response,
    similarity: float, likely: bool,
) -> FindingDraft:  # fmt: skip
    verdict = "confirmed-likely" if likely else "needs-review"
    desc = (
        f"'{target.owner.label}' owns the object at {target.method} {target.path} and received "
        f"HTTP {baseline.status_code}. '{attacker.label}', a different account, requested the same "
        f"object and also received HTTP {attack.status_code}"
    )
    if likely:
        desc += (
            f", with a response {int(similarity * 100)}% similar to the owner's. The server appears "
            "not to check object-level ownership, so one user can read another's data (BOLA)."
        )
    else:
        desc += (
            f", but the response differs from the owner's ({int(similarity * 100)}% similar). This "
            "needs manual review: the endpoint may return a generic or filtered response rather than "
            "the owner's private data."
        )
    return FindingDraft(
        check_id=CHECK_ID,
        title=f"{target.method} {target.path}: '{attacker.label}' accessed '{target.owner.label}'s object ({verdict})",
        description=desc,
        severity=Severity.high if likely else Severity.medium,
        confidence=Confidence.medium if likely else Confidence.low,
        owasp_category="API1:2023",
        remediation="Enforce object-level authorization on every request: verify the caller owns or may access the object, not just that they are authenticated.",
        method=target.method,
        path=target.path,
        discriminator=f"{target.owner.label}->{attacker.label}",
        evidence=[
            _evidence(f"Baseline as {target.owner.label} (owner)", target.owner, baseline, target.method),
            _evidence(f"Attack as {attacker.label}", attacker, attack, target.method),
        ],
    )
