from datetime import UTC, datetime

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.types import UTCDateTime


def _now() -> datetime:
    return datetime.now(UTC)


class Api(Base):
    __tablename__ = "apis"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_api_org_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120), index=True)
    base_url: Mapped[str] = mapped_column(String(500))
    environment: Mapped[str] = mapped_column(String(20), default="dev")
    auth_type: Mapped[str] = mapped_column(String(20), default="none")
    authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    # Who attested that we may test this API, and when (cleared when authorization is revoked).
    authorized_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    authorized_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=_now, onupdate=_now
    )
    endpoints: Mapped[list["Endpoint"]] = relationship(
        back_populates="api", cascade="all, delete-orphan", passive_deletes=True
    )


class Endpoint(Base):
    __tablename__ = "endpoints"
    __table_args__ = (UniqueConstraint("api_id", "method", "path", name="uq_endpoint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    api_id: Mapped[int] = mapped_column(ForeignKey("apis.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(String(500))
    method: Mapped[str] = mapped_column(String(10))
    auth_required: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    spec_status: Mapped[str] = mapped_column(String(20), default="undocumented")
    # Lowest role expected to call this endpoint (user | manager | admin); None = not set, not tested.
    min_role: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    api: Mapped[Api] = relationship(back_populates="endpoints")
