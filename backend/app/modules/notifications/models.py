from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.types import UTCDateTime


def _now() -> datetime:
    return datetime.now(UTC)


class NotificationChannel(Base):
    """Where to send alerts, and which ones. The destination and signing secret are stored encrypted."""

    __tablename__ = "notification_channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(10))  # email | slack | webhook
    target_encrypted: Mapped[str] = mapped_column(Text)  # recipients (comma separated) or URL
    secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)  # webhook HMAC key
    target_hint: Mapped[str] = mapped_column(String(200))  # safe to show: masked address or host
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    min_severity: Mapped[str] = mapped_column(String(10), default="high")
    events: Mapped[list] = mapped_column(JSON, default=list)  # new_finding | regression | scan_failed
    api_ids: Mapped[list] = mapped_column(JSON, default=list)  # empty = every API
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class NotificationDelivery(Base):
    """One message to one channel. The unique pair keeps a redelivered scan job from alerting twice."""

    __tablename__ = "notification_deliveries"
    __table_args__ = (UniqueConstraint("channel_id", "scan_run_id", name="uq_delivery_channel_run"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("notification_channels.id", ondelete="CASCADE"), index=True)
    scan_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id", ondelete="CASCADE"), nullable=True)
    message: Mapped[dict] = mapped_column(JSON)  # what is (or was) sent; no evidence, no secrets
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | sent | failed
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
