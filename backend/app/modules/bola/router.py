from fastapi import APIRouter, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.bola import service
from app.modules.bola.schemas import (
    TestIdentityCreate,
    TestIdentityRead,
    TestIdentityUpdate,
)
from app.modules.inventory.deps import ApiDep
from app.modules.organizations.deps import AnalystMember, OrgMember

router = APIRouter(prefix="/apis/{api_id}/test-identities", tags=["bola"])

_DUPLICATE = HTTPException(status.HTTP_409_CONFLICT, "An identity with this label already exists")
_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Test identity not found")


@router.get("", response_model=list[TestIdentityRead])
def list_test_identities(api: ApiDep, _: OrgMember, db: DbSession):
    return [service.to_read(i) for i in service.list_identities(db, api)]


@router.post("", response_model=TestIdentityRead, status_code=status.HTTP_201_CREATED)
def create_test_identity(data: TestIdentityCreate, api: ApiDep, member: AnalystMember, db: DbSession):
    try:
        identity = service.create_identity(db, api, data)
    except service.DuplicateLabelError:
        raise _DUPLICATE from None
    audit.record(db, member.organization_id, member.user_id, Action.IDENTITY_CREATED, target_type="api",
                 target_id=api.id, target_label=api.name, details={"label": identity.label})  # fmt: skip
    return service.to_read(identity)


@router.patch("/{identity_id}", response_model=TestIdentityRead)
def update_test_identity(identity_id: int, data: TestIdentityUpdate, api: ApiDep, member: AnalystMember, db: DbSession):
    identity = service.get_identity(db, api, identity_id)
    if identity is None:
        raise _NOT_FOUND
    try:
        identity = service.update_identity(db, identity, data)
    except service.DuplicateLabelError:
        raise _DUPLICATE from None
    audit.record(db, member.organization_id, member.user_id, Action.IDENTITY_UPDATED, target_type="api",
                 target_id=api.id, target_label=api.name, details={"label": identity.label})  # fmt: skip
    return service.to_read(identity)


@router.delete("/{identity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test_identity(identity_id: int, api: ApiDep, member: AnalystMember, db: DbSession):
    identity = service.get_identity(db, api, identity_id)
    if identity is None:
        raise _NOT_FOUND
    label = identity.label
    service.delete_identity(db, identity)
    audit.record(db, member.organization_id, member.user_id, Action.IDENTITY_DELETED, target_type="api",
                 target_id=api.id, target_label=api.name, details={"label": label})  # fmt: skip
    return Response(status_code=status.HTTP_204_NO_CONTENT)
