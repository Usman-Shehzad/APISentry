from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.modules.ratelimit.engine import DEFAULT_REQUESTS, MAX_REQUESTS, MIN_REQUESTS


class RateLimitRequest(BaseModel):
    endpoint_id: int
    identity_id: int | None = None  # send as this test identity; none = anonymous
    requests: int = Field(default=DEFAULT_REQUESTS, ge=MIN_REQUESTS, le=MAX_REQUESTS)


class RateLimitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    endpoint_id: int
    identity_id: int | None
    requests: int
    ran_at: datetime | None
    result: dict[str, Any] | None
