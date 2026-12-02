from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class Role(StrEnum):
    viewer = "viewer"  # read-only
    analyst = "analyst"  # run scans, triage findings, manage inventory
    admin = "admin"  # manage members and organization settings
    owner = "owner"  # everything, including owners and deleting the organization

    @property
    def rank(self) -> int:
        return list(Role).index(self)

    def at_least(self, minimum: "Role") -> bool:
        return self.rank >= minimum.rank


OrgName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class OrgCreate(BaseModel):
    name: OrgName


class OrgUpdate(BaseModel):
    name: OrgName


class OrgRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    created_at: datetime
    role: Role  # the requesting user's role in this organization


class MemberRead(BaseModel):
    user_id: int
    email: str
    full_name: str | None
    role: Role
    joined_at: datetime


class RoleUpdate(BaseModel):
    role: Role
