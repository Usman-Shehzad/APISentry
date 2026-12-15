from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, ForeignKey, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.types import UTCDateTime

QUEUED, RUNNING = "queued", "running"
ACTIVE = (QUEUED, RUNNING)  # not finished yet
FINISHED = ("completed", "partial", "failed", "cancelled")


def _now() -> datetime:
    return datetime.now(UTC)


class ScanRun(Base):
    """One orchestrated scan of an API.

    Created `queued`, picked up by a worker (or run inline) and moved to `running`, then ends as
    completed / partial / failed / cancelled. `results` grows one entry per module as each finishes,
    which is what the UI shows as live progress. `heartbeat_at` is bumped on every step so a scan whose
    worker died can be detected and abandoned.
    """

    __tablename__ = "scan_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    api_id: Mapped[int] = mapped_column(ForeignKey("apis.id", ondelete="CASCADE"), index=True)
    launched_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    modules: Mapped[list] = mapped_column(JSON, default=list)  # requested, in order
    results: Mapped[list] = mapped_column(JSON, default=list)  # finished modules so far
    # What this run changed: new / resolved / regressed findings and the open totals afterwards.
    changes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    trigger: Mapped[str] = mapped_column(
        String(20), default="manual", server_default="manual"
    )  # manual | schedule | retest
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    findings_created: Mapped[int] = mapped_column(default=0)
    findings_resolved: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)  # when it was launched
    heartbeat_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
