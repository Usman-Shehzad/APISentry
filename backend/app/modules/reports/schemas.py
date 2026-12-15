from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ReportCreate(BaseModel):
    api_id: int | None = None  # none = every API in the organization
    scan_run_id: int | None = None  # include what this scan changed (needs api_id)
    since: datetime | None = None  # only findings seen since then
    include_resolved: bool = False  # also list fixed findings
    title: str | None = Field(default=None, max_length=200)


class ReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    api_id: int | None
    scan_run_id: int | None
    title: str
    scope_label: str
    summary: dict[str, Any]
    generated_by_user_id: int | None
    created_at: datetime
