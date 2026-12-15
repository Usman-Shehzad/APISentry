from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Severity(StrEnum):
    info = "info"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Confidence(StrEnum):
    low = "low"  # heuristic / needs review
    medium = "medium"
    high = "high"  # behaviour directly observed


class FindingStatus(StrEnum):
    open = "open"
    confirmed = "confirmed"
    false_positive = "false_positive"
    fixed = "fixed"


# --- Contract used by engines (spec analyzer, auth tester, BOLA, ...) -------------------------


class EvidenceDraft(BaseModel):
    label: str = Field(max_length=120)
    account_context: str | None = Field(default=None, max_length=120)
    request_method: str | None = None
    request_url: str | None = Field(default=None, max_length=2000)
    request_headers: dict[str, Any] | None = None
    request_body: str | None = None
    response_status: int | None = None
    response_headers: dict[str, Any] | None = None
    response_body: str | None = None
    note: str | None = None


class FindingDraft(BaseModel):
    check_id: str = Field(max_length=80)
    title: str = Field(max_length=300)
    description: str
    severity: Severity
    confidence: Confidence = Confidence.medium
    remediation: str | None = None
    owasp_category: str | None = Field(default=None, max_length=20)
    endpoint_id: int | None = None
    method: str | None = None
    path: str | None = None
    # Distinguishes several findings of the same check on one endpoint (e.g. one per parameter).
    discriminator: str = ""
    evidence: list[EvidenceDraft] = []


# --- API responses ---------------------------------------------------------------------------


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    account_context: str | None
    request_method: str | None
    request_url: str | None
    request_headers: dict[str, Any] | None
    request_body: str | None
    response_status: int | None
    response_headers: dict[str, Any] | None
    response_body: str | None
    note: str | None
    captured_at: datetime


class FindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    api_id: int
    endpoint_id: int | None
    method: str | None
    path: str | None
    check_id: str
    title: str
    description: str
    remediation: str | None
    severity: Severity
    confidence: Confidence
    owasp_category: str | None
    status: FindingStatus
    first_seen_at: datetime
    last_seen_at: datetime
    regressed_at: datetime | None = None
    regression_count: int = 0
    updated_at: datetime


class FindingDetail(FindingRead):
    evidence: list[EvidenceRead]


class FindingPage(BaseModel):
    items: list[FindingRead]
    total: int


class FindingStatusUpdate(BaseModel):
    status: FindingStatus


class FindingsSummary(BaseModel):
    # Unresolved = status open or confirmed.
    unresolved_by_severity: dict[str, int]
    total_unresolved: int
    total: int
