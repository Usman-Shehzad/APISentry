import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.authtest import engine
from app.modules.authtest.schemas import AuthTestSummary
from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingStatus
from app.modules.inventory.models import Api, Endpoint


class TargetUnreachableError(Exception):
    """Every request failed to connect: the API is down or the base URL is wrong."""


def run_auth_test(db: Session, api: Api, client: httpx.Client, *, pause: float = engine.PAUSE_SECONDS) -> AuthTestSummary:
    """Caller must have verified the API is authorized for testing."""
    endpoints = list(db.scalars(select(Endpoint).where(Endpoint.api_id == api.id).order_by(Endpoint.id)))
    secured = [e for e in endpoints if e.auth_required]
    safe = [e for e in secured if e.method in engine.SAFE_METHODS]
    targets = [engine.Target(e.id, e.method, e.path) for e in safe]

    result = engine.run(client, api.base_url, targets, pause=pause)
    if result.tested and result.unreachable >= len(result.tested) * len(engine.PROBES):
        raise TargetUnreachableError

    created = 0
    fingerprints: set[str] = set()
    for draft in result.drafts:
        finding, was_created = findings.record_finding(db, api, draft)
        fingerprints.add(finding.fingerprint)
        created += was_created

    tested = {(t.method, t.path) for t in result.tested}
    stale = [
        f.id
        for f in db.scalars(
            select(Finding).where(
                Finding.api_id == api.id,
                Finding.check_id.startswith("auth."),
                Finding.status.in_([FindingStatus.open.value, FindingStatus.confirmed.value]),
            )
        )
        if (f.method, f.path) in tested and f.fingerprint not in fingerprints
    ]
    if stale:
        db.execute(update(Finding).where(Finding.id.in_(stale)).values(status=FindingStatus.fixed.value))
    db.commit()

    return AuthTestSummary(
        tested=len(result.tested),
        skipped_mutating=len(secured) - len(safe),
        skipped_unsecured=len(endpoints) - len(secured),
        unreachable=result.unreachable,
        findings=len(result.drafts),
        created=created,
        resolved=len(stale),
    )
