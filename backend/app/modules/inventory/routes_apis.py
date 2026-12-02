from fastapi import APIRouter, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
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
        api = inventory.create_api(db, member.organization_id, member.user_id, data)
    except inventory.DuplicateApiError:
        raise _DUPLICATE from None
    org, uid = member.organization_id, member.user_id
    audit.record(db, org, uid, Action.API_CREATED, target_type="api", target_id=api.id, target_label=api.name,
                 details={"environment": api.environment, "authorized": api.authorized})
    if api.authorized:
        audit.record(db, org, uid, Action.API_AUTHORIZATION_GRANTED, target_type="api", target_id=api.id, target_label=api.name)
    return api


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
    was_authorized = api.authorized
    changed = [f for f in data.model_dump(exclude_unset=True) if f != "authorized"]
    try:
        api = inventory.update_api(db, api, data, member.user_id)
    except inventory.DuplicateApiError:
        raise _DUPLICATE from None
    org, uid = member.organization_id, member.user_id
    target = {"target_type": "api", "target_id": api.id, "target_label": api.name}
    if api.authorized != was_authorized:
        action = Action.API_AUTHORIZATION_GRANTED if api.authorized else Action.API_AUTHORIZATION_REVOKED
        audit.record(db, org, uid, action, **target)
    if changed:
        audit.record(db, org, uid, Action.API_UPDATED, **target, details={"fields": changed})
    return api


@router.delete("/{api_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_api(api: ApiDep, member: AnalystMember, db: DbSession):
    api_id, name = api.id, api.name
    inventory.delete_api(db, api)
    audit.record(db, member.organization_id, member.user_id, Action.API_DELETED,
                 target_type="api", target_id=api_id, target_label=name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
