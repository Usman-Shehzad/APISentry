from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.scans.schemas import DEFAULT_MODULES, Module


class ScheduleWrite(BaseModel):
    enabled: bool = True
    cron: str = Field(min_length=9, max_length=100)  # e.g. "0 6 * * *" (UTC)
    modules: list[Module] = list(DEFAULT_MODULES)

    @field_validator("cron")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("modules")
    @classmethod
    def _modules(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("Select at least one module")
        return list(dict.fromkeys(v))


class ScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    api_id: int
    enabled: bool
    cron: str
    modules: list[str]
    next_run_at: datetime | None
    last_run_at: datetime | None
    last_run_id: int | None
