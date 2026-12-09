from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    actor_email: str | None
    target_type: str | None
    target_id: int | None
    target_label: str | None
    details: dict | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int


class DailyCount(BaseModel):
    date: str  # YYYY-MM-DD, UTC
    count: int


class ActivitySummary(BaseModel):
    days: int
    total: int
    daily: list[DailyCount]  # one entry per day, zero-filled
    by_category: dict[str, int]
    last_action_at: datetime | None
