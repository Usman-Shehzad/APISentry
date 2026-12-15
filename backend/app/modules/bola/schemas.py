from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.authz.roles import ROLE_PATTERN


class TestIdentityCreate(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    secret: str = Field(min_length=1, max_length=4096)  # the token/credential; write-only
    header_name: str = Field(default="Authorization", max_length=60)
    token_prefix: str = Field(default="Bearer ", max_length=40)
    role: str = Field(default="user", pattern=ROLE_PATTERN)
    note: str | None = Field(default=None, max_length=300)


class TestIdentityUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=60)
    secret: str | None = Field(default=None, min_length=1, max_length=4096)
    header_name: str | None = Field(default=None, max_length=60)
    token_prefix: str | None = Field(default=None, max_length=40)
    role: str | None = Field(default=None, pattern=ROLE_PATTERN)
    note: str | None = Field(default=None, max_length=300)


class TestIdentityRead(BaseModel):
    """Public view: carries no secret. `secret_set` says whether a credential is stored."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    api_id: int
    label: str
    header_name: str
    token_prefix: str
    role: str
    secret_set: bool
    note: str | None
    created_at: datetime
    updated_at: datetime


class ObjectRefCreate(BaseModel):
    owner_identity_id: int
    label: str = Field(min_length=1, max_length=120)
    path: str = Field(min_length=1, max_length=1000)
    method: str = Field(default="GET", pattern="^(GET|HEAD)$")


class ObjectRefRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    api_id: int
    owner_identity_id: int
    label: str
    method: str
    path: str
    created_at: datetime


class BolaRunSummary(BaseModel):
    tested_objects: int  # objects whose owner could fetch them (baseline established)
    comparisons: int  # owner-object × other-identity requests made
    no_baseline: int  # objects the owner itself could not fetch (skipped)
    unreachable: int
    findings: int
    created: int
    resolved: int
