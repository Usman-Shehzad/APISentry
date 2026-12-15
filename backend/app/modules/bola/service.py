from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import encrypt
from app.modules.bola.models import TestIdentity
from app.modules.bola.schemas import (
    TestIdentityCreate,
    TestIdentityRead,
    TestIdentityUpdate,
)
from app.modules.inventory.models import Api


class DuplicateLabelError(Exception):
    """Another identity on this API already uses that label."""


def to_read(identity: TestIdentity) -> TestIdentityRead:
    return TestIdentityRead(
        id=identity.id,
        api_id=identity.api_id,
        label=identity.label,
        header_name=identity.header_name,
        token_prefix=identity.token_prefix,
        role=identity.role,
        secret_set=bool(identity.secret_encrypted),
        note=identity.note,
        created_at=identity.created_at,
        updated_at=identity.updated_at,
    )


def list_identities(db: Session, api: Api) -> list[TestIdentity]:
    return list(db.scalars(select(TestIdentity).where(TestIdentity.api_id == api.id).order_by(TestIdentity.label)))


def get_identity(db: Session, api: Api, identity_id: int) -> TestIdentity | None:
    return db.scalar(
        select(TestIdentity).where(TestIdentity.id == identity_id, TestIdentity.api_id == api.id)
    )


def create_identity(db: Session, api: Api, data: TestIdentityCreate) -> TestIdentity:
    identity = TestIdentity(
        organization_id=api.organization_id,
        api_id=api.id,
        label=data.label.strip(),
        header_name=data.header_name.strip() or "Authorization",
        token_prefix=data.token_prefix,
        role=data.role,
        secret_encrypted=encrypt(data.secret),
        note=data.note,
    )
    db.add(identity)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateLabelError(data.label) from exc
    db.refresh(identity)
    return identity


def update_identity(db: Session, identity: TestIdentity, data: TestIdentityUpdate) -> TestIdentity:
    changes = data.model_dump(exclude_unset=True)
    if "secret" in changes and changes["secret"] is not None:
        identity.secret_encrypted = encrypt(changes.pop("secret"))
    changes.pop("secret", None)
    for field, value in changes.items():
        if value is not None:
            setattr(identity, field, value.strip() if field in {"label", "header_name"} else value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateLabelError(identity.label) from exc
    db.refresh(identity)
    return identity


def delete_identity(db: Session, identity: TestIdentity) -> None:
    db.delete(identity)
    db.commit()


# --- Object references ----------------------------------------------------------------------------

from sqlalchemy import update

from app.core.crypto import DecryptionError, decrypt
from app.modules.bola import engine
from app.modules.bola.models import ObjectRef
from app.modules.bola.schemas import BolaRunSummary, ObjectRefCreate
from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingStatus


class UnknownOwnerError(Exception):
    """The owner_identity_id does not belong to this API."""


class NotEnoughIdentitiesError(Exception):
    """BOLA needs at least two test identities (an owner and an attacker)."""


class NoObjectsError(Exception):
    """No object references to test."""


def list_object_refs(db: Session, api: Api) -> list[ObjectRef]:
    return list(db.scalars(select(ObjectRef).where(ObjectRef.api_id == api.id).order_by(ObjectRef.id)))


def get_object_ref(db: Session, api: Api, ref_id: int) -> ObjectRef | None:
    return db.scalar(select(ObjectRef).where(ObjectRef.id == ref_id, ObjectRef.api_id == api.id))


def create_object_ref(db: Session, api: Api, data: ObjectRefCreate) -> ObjectRef:
    owner = get_identity(db, api, data.owner_identity_id)
    if owner is None:
        raise UnknownOwnerError
    ref = ObjectRef(
        organization_id=api.organization_id,
        api_id=api.id,
        owner_identity_id=owner.id,
        label=data.label.strip(),
        method=data.method,
        path=data.path.strip(),
    )
    db.add(ref)
    db.commit()
    db.refresh(ref)
    return ref


def delete_object_ref(db: Session, ref: ObjectRef) -> None:
    db.delete(ref)
    db.commit()


def _to_engine_identity(identity: TestIdentity) -> engine.Identity:
    return engine.Identity(
        id=identity.id,
        label=identity.label,
        header_name=identity.header_name,
        header_value=f"{identity.token_prefix}{decrypt(identity.secret_encrypted)}",
    )


def run_bola_test(db: Session, api: Api, client, *, pause: float = engine.PAUSE_SECONDS) -> BolaRunSummary:
    """Caller must have verified the API is authorized for testing.

    Raises NotEnoughIdentitiesError / NoObjectsError when the test cannot run, and DecryptionError
    if a stored credential cannot be decrypted (e.g. after a SECRET_KEY change).
    """
    identities = list_identities(db, api)
    if len(identities) < 2:
        raise NotEnoughIdentitiesError
    refs = list_object_refs(db, api)
    if not refs:
        raise NoObjectsError

    engine_identities = [_to_engine_identity(i) for i in identities]
    by_db_id = {i.id: ei for i, ei in zip(identities, engine_identities, strict=True)}
    targets = [
        engine.ObjectTarget(ref.id, ref.method, ref.path, by_db_id[ref.owner_identity_id], ref.label)
        for ref in refs
        if ref.owner_identity_id in by_db_id
    ]

    result = engine.run(client, api.base_url, targets, engine_identities, pause=pause)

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
    db.commit()

    return BolaRunSummary(
        tested_objects=result.tested_objects,
        comparisons=result.comparisons,
        no_baseline=result.no_baseline,
        unreachable=result.unreachable,
        findings=len(result.drafts),
        created=created,
        resolved=len(stale),
    )


__all__ = ["DecryptionError"]  # re-exported for the router's error handling
