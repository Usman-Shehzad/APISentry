import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.authtest.engine import fill_path
from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingStatus
from app.modules.inventory.models import Api, Endpoint
from app.modules.jwtlab import engine
from app.modules.jwtlab.schemas import IssueRead, JwtAnalysisResult, TamperResult

TAMPER_CHECKS = (
    "jwt.alg_none_accepted",
    "jwt.tampered_payload_accepted",
    "jwt.signature_not_verified",
    "jwt.forged_token_accepted",
)


class UnsafeEndpointError(Exception):
    """The endpoint cannot be probed (not found for this API, not GET/HEAD, or an unsafe path)."""


def _masked(claims: dict) -> dict:
    return {k: ("[redacted]" if engine.SENSITIVE_CLAIM.search(str(k)) else v) for k, v in claims.items()}


def _get(client: httpx.Client, method: str, url: str, token: str | None) -> int | None:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        return client.request(method, url, headers=headers).status_code
    except httpx.HTTPError:
        return None


def analyze(
    db: Session, api: Api, token: str, endpoint_id: int | None, client: httpx.Client
) -> JwtAnalysisResult:
    """Static analysis always; tamper tests only when an endpoint is given (caller checked authorization).

    The token is analysed in memory and never stored: findings keep only redacted evidence.
    Raises engine.TokenError for an undecodable token and UnsafeEndpointError for a bad endpoint.
    """
    tok, drafts = engine.analyze_token(token)

    endpoint = None
    if endpoint_id is not None:
        endpoint = db.scalar(select(Endpoint).where(Endpoint.id == endpoint_id, Endpoint.api_id == api.id))
        if endpoint is None or endpoint.method not in {"GET", "HEAD"} or fill_path(endpoint.path) is None:
            raise UnsafeEndpointError

    status = "not_run"
    outcomes: list[engine.TamperOutcome] = []
    if endpoint is not None:
        url = f"{api.base_url.rstrip('/')}{fill_path(endpoint.path)}"
        baseline = _get(client, endpoint.method, url, token)
        if baseline is None:
            status = "unreachable"
        elif not 200 <= baseline < 300:
            status = "inconclusive_baseline"  # the genuine token is not accepted: nothing to compare against
        elif (public := _get(client, endpoint.method, url, None)) is not None and 200 <= public < 300:
            status = "inconclusive_public"  # works without a token too: the endpoint is not protected at all
        else:
            outcomes = engine.run_tamper_tests(client, api.base_url, endpoint.method, endpoint.path, token, tok)
            status = "done"
            tamper_drafts = engine.tamper_findings(endpoint.method, endpoint.path, outcomes)
            for d in tamper_drafts:
                d.endpoint_id = endpoint.id
            drafts += tamper_drafts

    created = 0
    seen: set[str] = set()
    for draft in drafts:
        finding, was_created = findings.record_finding(db, api, draft)
        seen.add(finding.fingerprint)
        created += was_created

    resolved = 0
    if status == "done" and endpoint is not None:
        stale = [
            f.id
            for f in db.scalars(
                select(Finding).where(
                    Finding.api_id == api.id,
                    Finding.check_id.in_(TAMPER_CHECKS),
                    Finding.method == endpoint.method,
                    Finding.path == endpoint.path,
                    Finding.status.in_([FindingStatus.open.value, FindingStatus.confirmed.value]),
                )
            )
            if f.fingerprint not in seen
        ]
        if stale:
            db.execute(update(Finding).where(Finding.id.in_(stale)).values(status=FindingStatus.fixed.value))
        resolved = len(stale)
    db.commit()

    return JwtAnalysisResult(
        header=tok.header,
        claims=_masked(tok.claims),
        issues=[IssueRead(check_id=d.check_id, severity=d.severity.value, title=d.title) for d in drafts],
        tamper_status=status,
        tamper=[TamperResult(name=o.name, status=o.status, accepted=o.accepted) for o in outcomes],
        created=created,
        resolved=resolved,
    )
