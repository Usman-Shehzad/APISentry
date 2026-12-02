from datetime import datetime

from pydantic import BaseModel, EmailStr, field_validator

from app.modules.organizations.schemas import Role


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Role = Role.analyst

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class InvitationRead(BaseModel):
    id: int
    email: str
    role: Role
    invited_by: str | None
    expires_at: datetime
    created_at: datetime


class InvitationCreated(InvitationRead):
    """Returned once, on creation. The token is never retrievable afterwards."""

    token: str


class TokenBody(BaseModel):
    token: str


class InvitationPreview(BaseModel):
    organization_name: str
    role: Role
    email: str
