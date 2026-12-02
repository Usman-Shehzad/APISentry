from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.accounts.deps import CurrentUser
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.invitations import service
from app.modules.invitations.schemas import (
    InvitationCreate,
    InvitationCreated,
    InvitationPreview,
    InvitationRead,
    TokenBody,
)
from app.modules.organizations import service as orgs
from app.modules.organizations.deps import require_role
from app.modules.organizations.models import Membership
from app.modules.organizations.schemas import OrgRead, Role

# Managing invitations: admins and owners, scoped by the organization in the path.
org_router = APIRouter(prefix="/orgs/{org_id}/invitations", tags=["invitations"])
# Redeeming an invitation: any signed-in user holding the token.
router = APIRouter(prefix="/invitations", tags=["invitations"])

AdminMembership = Annotated[Membership, Depends(require_role(Role.admin))]

_INVALID = HTTPException(status.HTTP_404_NOT_FOUND, "This invitation is invalid or has expired")
_WRONG_ACCOUNT = HTTPException(
    status.HTTP_403_FORBIDDEN, "This invitation was sent to a different email address"
)


@org_router.get("", response_model=list[InvitationRead])
def list_invitations(membership: AdminMembership, db: DbSession):
    return service.list_pending(db, membership.organization_id)


@org_router.post("", response_model=InvitationCreated, status_code=status.HTTP_201_CREATED)
def create_invitation(data: InvitationCreate, membership: AdminMembership, db: DbSession):
    try:
        inv, token = service.create_invitation(db, membership, data.email, data.role)
    except service.ForbiddenError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only owners can invite owners") from None
    except service.AlreadyMemberError:
        raise HTTPException(status.HTTP_409_CONFLICT, "That person is already a member") from None
    audit.record(db, membership.organization_id, membership.user_id, Action.INVITATION_CREATED, target_type="invitation",
                 target_id=inv.id, target_label=inv.email, details={"role": inv.role})
    return InvitationCreated(**service.to_read(db, inv).model_dump(), token=token)


@org_router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(invitation_id: int, membership: AdminMembership, db: DbSession):
    try:
        inv = service.revoke(db, membership, invitation_id)
    except service.NotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found") from None
    except service.ForbiddenError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only owners can revoke owner invitations") from None
    audit.record(db, membership.organization_id, membership.user_id, Action.INVITATION_REVOKED, target_type="invitation",
                 target_id=inv.id, target_label=inv.email)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# The token travels in the body, not the URL, so it stays out of access logs.
@router.post("/preview", response_model=InvitationPreview)
def preview_invitation(data: TokenBody, user: CurrentUser, db: DbSession):
    try:
        inv, org = service.preview(db, user, data.token)
    except service.InvalidInvitationError:
        raise _INVALID from None
    except service.WrongAccountError:
        raise _WRONG_ACCOUNT from None
    return InvitationPreview(organization_name=org.name, role=Role(inv.role), email=inv.email)


@router.post("/accept", response_model=OrgRead)
def accept_invitation(data: TokenBody, user: CurrentUser, db: DbSession):
    try:
        org = service.accept(db, user, data.token)
    except service.InvalidInvitationError:
        raise _INVALID from None
    except service.WrongAccountError:
        raise _WRONG_ACCOUNT from None
    role = Role(orgs.get_membership(db, org.id, user.id).role)
    audit.record(db, org.id, user.id, Action.INVITATION_ACCEPTED, target_type="user", target_id=user.id,
                 target_label=user.email, details={"role": role.value})
    return OrgRead(id=org.id, name=org.name, slug=org.slug, created_at=org.created_at, role=role)
