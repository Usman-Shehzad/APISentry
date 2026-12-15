from datetime import datetime
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


class Environment(str, Enum):
    dev = "dev"
    staging = "staging"
    prod = "prod"
    lab = "lab"


class AuthType(str, Enum):
    none = "none"
    bearer = "bearer"
    api_key = "api_key"
    basic = "basic"


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def _normalize_base_url(v: str) -> str:
    v = v.strip().rstrip("/")
    scheme, sep, host = v.partition("://")
    if scheme not in ("http", "https") or not sep or not host:
        raise ValueError("base_url must start with http:// or https:// and include a host")
    return v


class _ApiFields(BaseModel):
    @field_validator("base_url", check_fields=False)
    @classmethod
    def _validate_base_url(cls, v: str | None) -> str | None:
        return None if v is None else _normalize_base_url(v)


class ApiCreate(_ApiFields):
    name: Name
    base_url: str = Field(max_length=500)
    environment: Environment = Environment.dev
    auth_type: AuthType = AuthType.none
    authorized: bool = False
    notes: str | None = None


class ApiUpdate(_ApiFields):
    """Partial update: only fields present in the request are changed."""

    name: Name | None = None
    base_url: str | None = Field(default=None, max_length=500)
    environment: Environment | None = None
    auth_type: AuthType | None = None
    authorized: bool | None = None
    notes: str | None = None


class ApiRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    base_url: str
    environment: Environment
    auth_type: AuthType
    authorized: bool
    authorized_by_user_id: int | None
    authorized_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class HttpMethod(str, Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


class EndpointSource(str, Enum):
    manual = "manual"
    openapi = "openapi"
    discovered = "discovered"


class SpecStatus(str, Enum):
    documented = "documented"
    undocumented = "undocumented"


class EndpointCreate(BaseModel):
    path: str = Field(max_length=500)
    method: HttpMethod
    auth_required: bool | None = None

    @field_validator("path")
    @classmethod
    def _validate_path(cls, v: str) -> str:
        v = v.strip()
        if not v.startswith("/") or "?" in v or "#" in v or " " in v:
            raise ValueError("path must start with '/' and contain no query, fragment or spaces")
        return v


class EndpointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    api_id: int
    path: str
    method: HttpMethod
    auth_required: bool | None
    source: EndpointSource
    spec_status: SpecStatus
    min_role: str | None = None
    created_at: datetime


class InventorySummary(BaseModel):
    total_apis: int
    authorized_apis: int
    total_endpoints: int
    unauthenticated_endpoints: int  # auth_required is explicitly false
    unknown_auth_endpoints: int  # auth_required not yet determined
    undocumented_endpoints: int
    endpoints_by_method: dict[str, int]
