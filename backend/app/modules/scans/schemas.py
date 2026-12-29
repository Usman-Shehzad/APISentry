from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

MODULES = ("spec", "auth", "bola", "authz", "exposure", "ratelimit", "fuzz", "zap")
DEFAULT_MODULES = ("spec", "auth", "bola", "authz", "exposure")  # the rate-limit burst only runs when asked for
Module = Literal["spec", "auth", "bola", "authz", "exposure", "ratelimit", "fuzz", "zap"]


class ScanCreate(BaseModel):
    # Which engines to run; default is all applicable. Unknown names are rejected by the router.
    modules: list[Module] = list(DEFAULT_MODULES)


class ModuleResult(BaseModel):
    module: str
    status: str  # ok | skipped | failed
    message: str | None = None
    summary: dict[str, Any] | None = None


class ScanRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    api_id: int
    status: str  # queued | running | completed | partial | failed | cancelled
    modules: list[str]
    results: list[ModuleResult]
    cancel_requested: bool
    trigger: str = "manual"
    changes: dict[str, Any] | None = None
    findings_created: int
    findings_resolved: int
    started_at: datetime
    heartbeat_at: datetime
    finished_at: datetime | None


class ScanRunWithApi(ScanRunRead):
    api_name: str


class RetestResult(BaseModel):
    finding_id: int
    module: str
    status_before: str
    status_after: str
    scan_run: ScanRunRead
