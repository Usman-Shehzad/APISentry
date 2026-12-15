from datetime import UTC, datetime

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.types import UTCDateTime


def _now() -> datetime:
    return datetime.now(UTC)


class Report(Base):
    """A generated security report. The HTML is stored; the PDF is rendered from it on download."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    api_id: Mapped[int | None] = mapped_column(ForeignKey("apis.id", ondelete="SET NULL"), nullable=True)
    scan_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    scope_label: Mapped[str] = mapped_column(String(200))  # API name or "All APIs", kept if the API is deleted
    summary: Mapped[dict] = mapped_column(JSON, default=dict)  # risk score and counts, shown in the list
    html: Mapped[str] = mapped_column(Text)
    generated_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, index=True)
