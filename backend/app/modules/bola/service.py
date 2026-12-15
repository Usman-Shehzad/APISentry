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
