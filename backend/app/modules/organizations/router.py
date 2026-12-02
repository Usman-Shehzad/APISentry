from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.accounts.deps import CurrentUser
from app.modules.organizations import service
from app.modules.organizations.deps import PathMembership, require_role
from app.modules.organizations.models import Membership, Organization
from app.modules.organizations.schemas import (
    MemberRead,
    OrgCreate,
    OrgRead,
    OrgUpdate,
    Role,
    RoleUpdate,
)

router = APIRouter(prefix="/orgs", tags=["organizations"])

AdminMembership = Annotated[Membership, Depends(require_role(Role.admin))]
OwnerMembership = Annotated[Membership, Depends(require_role(Role.owner))]

_ERRORS = {
    service.NotFoundError: (status.HTTP_404_NOT_FOUND, "Member not found"),
    service.ForbiddenError: (status.HTTP_403_FORBIDDEN, "You are not allowed to do that"),
    service.LastOwnerError: (status.HTTP_409_CONFLICT, "An organization must keep at least one owner"),
    service.LastOrganizationError: (status.HTTP_409_CONFLICT, "You cannot leave or delete your only organization"),
}


def _http_error(exc: Exception) -> HTTPException:
    code, message = _ERRORS[type(exc)]
    return HTTPException(code, message)


def _read(org: Organization, role: str) -> OrgRead:
    return OrgRead(id=org.id, name=org.name, slug=org.slug, created_at=org.created_at, role=Role(role))


@router.get("", response_model=list[OrgRead])
def my_organizations(user: CurrentUser, db: DbSession):
    return [_read(org, role) for org, role in service.list_user_orgs(db, user)]


@router.post("", response_model=OrgRead, status_code=status.HTTP_201_CREATED)
def create_organization(data: OrgCreate, user: CurrentUser, db: DbSession):
    return _read(service.create_org(db, user, data.name), Role.owner)


@router.get("/{org_id}", response_model=OrgRead)
def get_organization(membership: PathMembership, db: DbSession):
    return _read(service.get_org(db, membership.organization_id), membership.role)


@router.patch("/{org_id}", response_model=OrgRead)
def rename_organization(data: OrgUpdate, membership: AdminMembership, db: DbSession):
    org = service.rename_org(db, service.get_org(db, membership.organization_id), data.name)
    return _read(org, membership.role)


@router.delete("/{org_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_organization(membership: OwnerMembership, user: CurrentUser, db: DbSession):
    try:
        service.delete_org(db, service.get_org(db, membership.organization_id), user)
    except service.LastOrganizationError as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{org_id}/members", response_model=list[MemberRead])
def list_members(membership: PathMembership, db: DbSession):
    return service.list_members(db, membership.organization_id)


@router.patch("/{org_id}/members/{user_id}", response_model=MemberRead)
def change_member_role(user_id: int, data: RoleUpdate, membership: AdminMembership, db: DbSession):
    try:
        service.set_member_role(db, membership, user_id, data.role)
    except (service.NotFoundError, service.ForbiddenError, service.LastOwnerError) as exc:
        raise _http_error(exc) from None
    return next(m for m in service.list_members(db, membership.organization_id) if m.user_id == user_id)


@router.delete("/{org_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(user_id: int, membership: PathMembership, db: DbSession):
    """Admins remove others; any member may remove themselves (leave)."""
    try:
        service.remove_member(db, membership, user_id)
    except (
        service.NotFoundError,
        service.ForbiddenError,
        service.LastOwnerError,
        service.LastOrganizationError,
    ) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
