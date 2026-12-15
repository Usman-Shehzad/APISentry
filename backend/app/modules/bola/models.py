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
    secret_encrypted: Mapped[str] = mapped_column(Text)  # Fernet token; never returned by the API
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)
