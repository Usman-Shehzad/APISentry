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


from typing import Annotated

import httpx
from fastapi import Depends

from app.modules.bola.schemas import BolaRunSummary, ObjectRefCreate, ObjectRefRead
from app.modules.inventory import service as inventory
from app.modules.openapi.fetch import get_http_client

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]

refs_router = APIRouter(prefix="/apis/{api_id}/object-refs", tags=["bola"])
run_router = APIRouter(prefix="/apis/{api_id}/bola-test", tags=["bola"])

_REF_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Object reference not found")


@refs_router.get("", response_model=list[ObjectRefRead])
def list_object_refs(api: ApiDep, _: OrgMember, db: DbSession):
    return service.list_object_refs(db, api)


@refs_router.post("", response_model=ObjectRefRead, status_code=status.HTTP_201_CREATED)
def create_object_ref(data: ObjectRefCreate, api: ApiDep, member: AnalystMember, db: DbSession):
    try:
        ref = service.create_object_ref(db, api, data)
    except service.UnknownOwnerError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "owner_identity_id is not an identity of this API") from None
    audit.record(db, member.organization_id, member.user_id, Action.OBJECTREF_CREATED, target_type="api",
                 target_id=api.id, target_label=api.name, details={"path": ref.path})  # fmt: skip
    return ref


@refs_router.delete("/{ref_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_object_ref(ref_id: int, api: ApiDep, member: AnalystMember, db: DbSession):
    ref = service.get_object_ref(db, api, ref_id)
    if ref is None:
        raise _REF_NOT_FOUND
    path = ref.path
    service.delete_object_ref(db, ref)
    audit.record(db, member.organization_id, member.user_id, Action.OBJECTREF_DELETED, target_type="api",
                 target_id=api.id, target_label=api.name, details={"path": path})  # fmt: skip
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@run_router.post("", response_model=BolaRunSummary)
def run_bola_test(api: ApiDep, member: AnalystMember, db: DbSession, client: HttpClient):
    """Fetch each object as its owner, then as every other identity. Authorized APIs only; GET/HEAD only."""
    try:
        inventory.require_authorized(api)
    except inventory.NotAuthorizedError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API is not marked as authorized for security testing") from None
    try:
        summary = service.run_bola_test(db, api, client)
    except service.NotEnoughIdentitiesError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Add at least two test identities (an owner and an attacker)") from None
    except service.NoObjectsError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Add at least one object reference to test") from None
    except service.DecryptionError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A stored credential could not be decrypted; re-enter the test identities") from None
    audit.record(db, member.organization_id, member.user_id, Action.BOLA_TEST_RUN, target_type="api",
                 target_id=api.id, target_label=api.name,
                 details={"comparisons": summary.comparisons, "findings": summary.findings})  # fmt: skip
    return summary
