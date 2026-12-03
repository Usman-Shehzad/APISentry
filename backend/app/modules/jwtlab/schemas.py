from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.jwtlab.engine import MAX_TOKEN_BYTES


class JwtAnalysisRequest(BaseModel):
    token: str = Field(min_length=10, max_length=MAX_TOKEN_BYTES)
    # Optional: a GET/HEAD endpoint of this API to run the tamper tests against (API must be authorized).
    endpoint_id: int | None = None


class IssueRead(BaseModel):
    check_id: str
    severity: str
    title: str


class TamperResult(BaseModel):
    name: str
    status: int | None
    accepted: bool


class JwtAnalysisResult(BaseModel):
    header: dict[str, Any]
    claims: dict[str, Any]  # sensitive-looking values are masked
    issues: list[IssueRead]
    tamper_status: Literal["not_run", "done", "inconclusive_baseline", "inconclusive_public", "unreachable"]
    tamper: list[TamperResult]
    created: int
    resolved: int
