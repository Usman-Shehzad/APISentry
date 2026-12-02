from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.analyzer.schemas import AnalysisSummary


class SpecRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    api_id: int
    title: str
    version: str
    spec_version: str
    source: str
    imported_at: datetime


class ImportResult(BaseModel):
    spec: SpecRead
    analysis: AnalysisSummary | None = None  # findings raised by the automatic analysis
    servers: list[str]
    security_schemes: dict[str, str]
    created: int
    updated: int
    marked_undocumented: int
    skipped: list[str]


class UrlImportRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
