from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.crypto import decrypt
from app.modules.authz import engine
from app.modules.authz.models import AuthzResult
from app.modules.authz.roles import RANK, suggest_min_role
from app.modules.authz.schemas import (
    AuthzRunSummary,
    Matrix,
    MatrixIdentity,
    MatrixRow,
    RoleAssignment,
)
from app.modules.bola.models import TestIdentity
from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingStatus
from app.modules.inventory.models import Api, Endpoint


class NotEnoughIdentitiesError(Exception):
    pass


class NoRolesError(Exception):
    """No endpoint has an expected minimum role yet."""


def _identities(db: Session, api: Api) -> list[TestIdentity]:
    return list(db.scalars(select(TestIdentity).where(TestIdentity.api_id == api.id).order_by(TestIdentity.label)))


def _role_endpoints(db: Session, api: Api) -> list[Endpoint]:
    return list(
        db.scalars(
            select(Endpoint)
            .where(Endpoint.api_id == api.id, Endpoint.min_role.is_not(None))
            .order_by(Endpoint.path, Endpoint.method)
        )
    )


def assign_roles(db: Session, api: Api, items: list[RoleAssignment]) -> int:
    """Set (or clear) expected minimum roles. Endpoint ids from other APIs are ignored. Returns rows changed."""
    wanted = {i.endpoint_id: i.min_role for i in items}
    changed = 0
    for ep in db.scalars(select(Endpoint).where(Endpoint.api_id == api.id, Endpoint.id.in_(wanted))):
        if ep.min_role != wanted[ep.id]:
            ep.min_role = wanted[ep.id]
            changed += 1
    db.commit()
    return changed


def suggest_roles(db: Session, api: Api) -> int:
    """Give endpoints with privileged-looking paths (/admin/...) a minimum role of admin. Never overwrites."""
    n = 0
    for ep in db.scalars(select(Endpoint).where(Endpoint.api_id == api.id, Endpoint.min_role.is_(None))):
        role = suggest_min_role(ep.path)
        if role:
            ep.min_role = role
            n += 1
    db.commit()
    return n


def get_matrix(db: Session, api: Api) -> Matrix:
    identities = _identities(db, api)
    result = db.scalar(select(AuthzResult).where(AuthzResult.api_id == api.id))
    stored = result.cells if result else {}
    rows = []
    for ep in _role_endpoints(db, api):
        cells = {int(k): v for k, v in stored.get(str(ep.id), {}).items()}
        flagged = [
            i.id for i in identities if RANK[i.role] < RANK[ep.min_role] and (cells.get(i.id) or 0) // 100 == 2
        ]
        rows.append(MatrixRow(endpoint_id=ep.id, method=ep.method, path=ep.path, min_role=ep.min_role, cells=cells, flagged=flagged))  # fmt: skip
    return Matrix(
        ran_at=result.ran_at if result else None,
        identities=[MatrixIdentity(id=i.id, label=i.label, role=i.role) for i in identities],
        rows=rows,
    )


def run_authz_test(db: Session, api: Api, client, *, pause: float = engine.PAUSE_SECONDS) -> AuthzRunSummary:
    """Caller must have verified the API is authorized. Raises NotEnoughIdentitiesError / NoRolesError, and
    DecryptionError (from app.core.crypto) if a stored credential cannot be read."""
    identities = _identities(db, api)
    if len(identities) < 2:
        raise NotEnoughIdentitiesError
    endpoints = _role_endpoints(db, api)
    if not endpoints:
        raise NoRolesError

    engine_ids = [
        engine.Identity(i.id, i.label, i.role, i.header_name, f"{i.token_prefix}{decrypt(i.secret_encrypted)}")
        for i in identities
    ]
    targets = [engine.Target(e.id, e.method, e.path, e.min_role) for e in endpoints]
    result = engine.run(client, api.base_url, targets, engine_ids, pause=pause)

    created = 0
    fingerprints: set[str] = set()
    for draft in result.drafts:
        finding, was_created = findings.record_finding(db, api, draft)
        fingerprints.add(finding.fingerprint)
        created += was_created
    stale = [
        f.id
        for f in db.scalars(
            select(Finding).where(
                Finding.api_id == api.id,
                Finding.check_id == engine.CHECK_ID,
                Finding.status.in_([FindingStatus.open.value, FindingStatus.confirmed.value]),
            )
        )
        if f.fingerprint not in fingerprints
    ]
    if stale:
        db.execute(update(Finding).where(Finding.id.in_(stale)).values(status=FindingStatus.fixed.value))

    stored = db.scalar(select(AuthzResult).where(AuthzResult.api_id == api.id))
    cells = {str(ep): {str(i): s for i, s in row.items()} for ep, row in result.cells.items()}
    if stored is None:
        stored = AuthzResult(organization_id=api.organization_id, api_id=api.id)
        db.add(stored)
    stored.cells, stored.ran_at = cells, datetime.now(UTC)
    db.commit()

    return AuthzRunSummary(
        tested_endpoints=result.tested_endpoints,
        requests=result.requests,
        skipped=result.skipped,
        findings=len(result.drafts),
        created=created,
        resolved=len(stale),
    )
