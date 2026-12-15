from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.authz.roles import ROLE_PATTERN


class RoleAssignment(BaseModel):
    endpoint_id: int
    min_role: str | None = Field(default=None, pattern=ROLE_PATTERN)  # none clears it


class RoleAssignments(BaseModel):
    assignments: list[RoleAssignment] = Field(max_length=500)


class SuggestResult(BaseModel):
    suggested: int  # endpoints that just received a suggested minimum role


class MatrixIdentity(BaseModel):
    id: int
    label: str
    role: str


class MatrixRow(BaseModel):
    endpoint_id: int
    method: str
    path: str
    min_role: str
    cells: dict[int, int | None]  # identity id -> HTTP status (null = no response); empty before the first run
    flagged: list[int]  # identity ids that got through although their role is too low


class Matrix(BaseModel):
    ran_at: datetime | None
    identities: list[MatrixIdentity]
    rows: list[MatrixRow]


class AuthzRunSummary(BaseModel):
    tested_endpoints: int
    requests: int
    skipped: int
    findings: int
    created: int
    resolved: int
