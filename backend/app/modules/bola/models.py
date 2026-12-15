from datetime import UTC, datetime

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.types import UTCDateTime


def _now() -> datetime:
    return datetime.now(UTC)


class TestIdentity(Base):
    """A disposable test account for an API (e.g. "User A" / "User B"), used by the BOLA engine.

    The credential is stored encrypted and never returned by the API. Only `header_name` +
    `token_prefix` + the decrypted secret form the request header the engine sends as this identity.
    """

    __test__ = False  # not a pytest test class
    __tablename__ = "test_identities"
    __table_args__ = (UniqueConstraint("api_id", "label", name="uq_identity_api_label"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    api_id: Mapped[int] = mapped_column(ForeignKey("apis.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(60))
    header_name: Mapped[str] = mapped_column(String(60), default="Authorization")
    token_prefix: Mapped[str] = mapped_column(String(40), default="Bearer ")
    role: Mapped[str] = mapped_column(String(10), default="user", server_default="user")  # user | manager | admin
    secret_encrypted: Mapped[str] = mapped_column(Text)  # Fernet token; never returned by the API
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)


class ObjectRef(Base):
    """A concrete resource that belongs to one test identity, e.g. "User A owns GET /vehicle/abc".

    The BOLA engine fetches it as its owner (baseline), then as every other identity (attack), and
    flags it when another identity receives the owner's data. GET/HEAD only: never mutates.
    """

    __test__ = False
    __tablename__ = "object_refs"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    api_id: Mapped[int] = mapped_column(ForeignKey("apis.id", ondelete="CASCADE"), index=True)
    owner_identity_id: Mapped[int] = mapped_column(
        ForeignKey("test_identities.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(120))
    method: Mapped[str] = mapped_column(String(10), default="GET")
    path: Mapped[str] = mapped_column(String(1000))  # concrete, e.g. /vehicle/abc/location
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
