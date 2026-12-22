from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.crypto import decrypt
from app.modules.bola.models import TestIdentity
from app.modules.exposure import engine
from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingStatus
from app.modules.inventory.models import Api, Endpoint


class ExposureSummary(BaseModel):
    checked: int  # endpoints that answered 2xx and were scanned
    skipped: int
    unreachable: int
    findings: int
    created: int
    resolved: int
    sent_as: str


class UnknownIdentityError(Exception):
    pass


class NoEndpointsError(Exception):
    pass


def run_exposure_test(
    db: Session, api: Api, client, identity_id: int | None = None, *, use_default_identity: bool = False,
    pause: float = engine.PAUSE_SECONDS,
) -> ExposureSummary:  # fmt: skip
    """Caller must have verified the API is authorized. Raises UnknownIdentityError / NoEndpointsError and
    DecryptionError. `use_default_identity` picks the first test identity (by label), or anonymous if none."""
    identity = None
    if identity_id is not None:
        identity = db.scalar(select(TestIdentity).where(TestIdentity.id == identity_id, TestIdentity.api_id == api.id))
        if identity is None:
            raise UnknownIdentityError
    elif use_default_identity:
        identity = db.scalar(select(TestIdentity).where(TestIdentity.api_id == api.id).order_by(TestIdentity.label))
    endpoints = list(
        db.scalars(
            select(Endpoint).where(Endpoint.api_id == api.id, Endpoint.method == "GET").order_by(Endpoint.path)
        )
    )
    if not endpoints:
        raise NoEndpointsError

    header = None
    if identity is not None:
        header = (identity.header_name, f"{identity.token_prefix}{decrypt(identity.secret_encrypted)}")
    who = f"as {identity.label}" if identity else "anonymously"
    result = engine.run(
        client, api.base_url, [engine.Target(e.id, e.method, e.path) for e in endpoints], header=header, who=who,
        pause=pause,
    )  # fmt: skip

    created = 0
    fingerprints: set[str] = set()
    for draft in result.drafts:
        finding, was_created = findings.record_finding(db, api, draft)
        fingerprints.add(finding.fingerprint)
        created += was_created
    # Fixed only where we looked again and saw a 2xx without sensitive data: an endpoint we could not reach proves nothing.
    seen_clean = {(t.method, t.path) for t in result.checked}
    stale = [
        f.id
        for f in db.scalars(
            select(Finding).where(
                Finding.api_id == api.id,
                Finding.check_id == engine.CHECK_ID,
                Finding.status.in_([FindingStatus.open.value, FindingStatus.confirmed.value]),
            )
        )
        if f.fingerprint not in fingerprints and (f.method, f.path) in seen_clean
    ]
    if stale:
        db.execute(update(Finding).where(Finding.id.in_(stale)).values(status=FindingStatus.fixed.value))
    db.commit()
    return ExposureSummary(
        checked=len(result.checked), skipped=result.skipped, unreachable=result.unreachable,
        findings=len(result.drafts), created=created, resolved=len(stale), sent_as=who,
    )  # fmt: skip
