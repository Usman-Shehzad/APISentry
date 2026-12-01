from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class ApiCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    base_url: str = Field(max_length=500)
    environment: Environment = Environment.dev
    auth_type: AuthType = AuthType.none
    authorized: bool = False
    notes: str | None = None

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if not v.startswith(("http://", "https://")) or len(v.split("//", 1)[1]) == 0:
            raise ValueError("base_url must start with http:// or https:// and include a host")
        return v


class ApiRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    base_url: str
    environment: Environment
    auth_type: AuthType
    authorized: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime
