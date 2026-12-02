from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.core.db import DbSession
from app.modules.accounts.deps import CurrentUser
from app.modules.organizations import service
from app.modules.organizations.models import Membership
from app.modules.organizations.schemas import Role

_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")


def _resolve(db: DbSession, user: CurrentUser, org_id: int) -> Membership:
    # Non-members get the same 404 as a missing organization, so ids can't be probed.
    membership = service.get_membership(db, org_id, user.id)
    if membership is None:
        raise _NOT_FOUND
    return membership


def get_path_membership(org_id: int, db: DbSession, user: CurrentUser) -> Membership:
    """Membership for the `{org_id}` in the URL path."""
    return _resolve(db, user, org_id)


def get_header_membership(
    db: DbSession,
    user: CurrentUser,
    x_organization_id: Annotated[int | None, Header()] = None,
) -> Membership:
    """Membership for the organization named in the `X-Organization-Id` header."""
    if x_organization_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "X-Organization-Id header is required")
    return _resolve(db, user, x_organization_id)


def require_role(minimum: Role, source=get_path_membership):
    """Dependency factory: the caller must hold at least `minimum` in the organization."""

    def check(membership: Annotated[Membership, Depends(source)]) -> Membership:
        if not Role(membership.role).at_least(minimum):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires the {minimum.value} role or higher")
        return membership

    return check


PathMembership = Annotated[Membership, Depends(get_path_membership)]
OrgMember = Annotated[Membership, Depends(get_header_membership)]

AnalystMember = Annotated[Membership, Depends(require_role(Role.analyst, source=get_header_membership))]
AdminMember = Annotated[Membership, Depends(require_role(Role.admin, source=get_header_membership))]
