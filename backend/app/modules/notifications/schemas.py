from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["email", "slack", "webhook"]
Event = Literal["new_finding", "regression", "scan_failed"]
SeverityName = Literal["critical", "high", "medium", "low", "info"]


class ChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Kind
    target: str = Field(min_length=3, max_length=1000)  # email addresses (comma separated) or URL; write-only
    secret: str | None = Field(default=None, min_length=16, max_length=200)  # webhook signing key; write-only
    min_severity: SeverityName = "high"
    events: list[Event] = Field(default=["new_finding", "regression"], min_length=1)
    api_ids: list[int] = Field(default=[], max_length=200)
    enabled: bool = True


class ChannelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    target: str | None = Field(default=None, min_length=3, max_length=1000)
    secret: str | None = Field(default=None, min_length=16, max_length=200)
    min_severity: SeverityName | None = None
    events: list[Event] | None = Field(default=None, min_length=1)
    api_ids: list[int] | None = Field(default=None, max_length=200)
    enabled: bool | None = None


class ChannelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: str
    target_hint: str
    enabled: bool
    min_severity: str
    events: list[str]
    api_ids: list[int]
    created_at: datetime


class ChannelCreated(ChannelRead):
    signing_secret: str | None = None  # shown once, when the server generated it


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    channel_id: int
    scan_run_id: int | None
    message: dict[str, Any]
    status: str
    attempts: int
    error: str | None
    created_at: datetime
    sent_at: datetime | None
