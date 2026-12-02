from fastapi import APIRouter, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.inventory.schemas import (
    ApiCreate,
    ApiRead,
    ApiUpdate,
    InventorySummary,
)
from app.modules.organizations.deps import AnalystMember, OrgMember
from app.modules.organizations.schemas import Role

router = APIRouter(prefix="/apis", tags=["apis"])

_DUPLICATE = HTTPException(status.HTTP_409_CONFLICT, "An API with this name already exists")
_ADMIN_ONLY_AUTHORIZE = HTTPException(
    status.HTTP_403_FORBIDDEN, "Only an admin or owner can mark an API as authorized for testing"
)


def _can_grant_authorization(member) -> bool:
    return Role(member.role).at_least(Role.admin)


@router.post("", response_model=ApiRead, status_code=status.HTTP_201_CREATED)
def register_api(data: ApiCreate, member: AnalystMember, db: DbSession):
    if data.authorized and not _can_grant_authorization(member):
        raise _ADMIN_ONLY_AUTHORIZE
    try:
        return inventory.create_api(db, member.organization_id, member.user_id, data)
    except inventory.DuplicateApiError:
        raise _DUPLICATE from None


@router.get("", response_model=list[ApiRead])
def list_apis(member: OrgMember, db: DbSession):
    return inventory.list_apis(db, member.organization_id)


# Declared before "/{api_id}" so "summary" is not parsed as an id.
@router.get("/summary", response_model=InventorySummary)
def inventory_summary(member: OrgMember, db: DbSession):
    return inventory.get_summary(db, member.organization_id)


@router.get("/{api_id}", response_model=ApiRead)
def get_api(api: ApiDep):
    return api


@router.patch("/{api_id}", response_model=ApiRead)
def update_api(data: ApiUpdate, api: ApiDep, member: AnalystMember, db: DbSession):
    # Anyone with write access may revoke authorization; granting is an admin decision.
    if data.authorized and not api.authorized and not _can_grant_authorization(member):
        raise _ADMIN_ONLY_AUTHORIZE
    try:
        return inventory.update_api(db, api, data, member.user_id)
    except inventory.DuplicateApiError:
        raise _DUPLICATE from None


@router.delete("/{api_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_api(api: ApiDep, _: AnalystMember, db: DbSession):
    inventory.delete_api(db, api)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
