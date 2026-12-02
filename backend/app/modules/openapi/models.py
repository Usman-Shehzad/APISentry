from datetime import UTC, datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.types import UTCDateTime


def _now() -> datetime:
    return datetime.now(UTC)


class ApiSpec(Base):
    """The most recently imported specification for an API (one per API)."""

    __tablename__ = "api_specs"

    id: Mapped[int] = mapped_column(primary_key=True)
    api_id: Mapped[int] = mapped_column(
        ForeignKey("apis.id", ondelete="CASCADE"), unique=True, index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    version: Mapped[str] = mapped_column(String(100))
    spec_version: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))  # "upload" | "url"
    content: Mapped[str] = mapped_column(Text)  # normalized JSON of the document
    imported_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
