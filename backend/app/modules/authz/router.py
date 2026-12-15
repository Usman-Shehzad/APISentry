from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.crypto import DecryptionError
from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.authz import service
from app.modules.authz.schemas import (
    AuthzRunSummary,
    Matrix,
    RoleAssignments,
    SuggestResult,
)
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember, OrgMember

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/authz", tags=["authz"])


@router.get("/matrix", response_model=Matrix)
def get_matrix(api: ApiDep, _: OrgMember, db: DbSession):
    return service.get_matrix(db, api)


@router.put("/roles", response_model=Matrix)
def set_roles(data: RoleAssignments, api: ApiDep, member: AnalystMember, db: DbSession):
    changed = service.assign_roles(db, api, data.assignments)
    audit.record(db, member.organization_id, member.user_id, Action.AUTHZ_ROLES_UPDATED, target_type="api",
                 target_id=api.id, target_label=api.name, details={"changed": changed})  # fmt: skip
    return service.get_matrix(db, api)


@router.post("/suggest", response_model=SuggestResult)
def suggest_roles(api: ApiDep, member: AnalystMember, db: DbSession):
    """Mark privileged-looking paths (e.g. /admin/...) as admin-only. Only fills endpoints with no role yet."""
    n = service.suggest_roles(db, api)
    audit.record(db, member.organization_id, member.user_id, Action.AUTHZ_ROLES_UPDATED, target_type="api",
                 target_id=api.id, target_label=api.name, details={"suggested": n})  # fmt: skip
    return SuggestResult(suggested=n)


@router.post("/test", response_model=AuthzRunSummary)
def run_test(api: ApiDep, member: AnalystMember, db: DbSession, client: HttpClient):
    """Call each role-tagged endpoint as every test identity. Authorized APIs only; GET/HEAD only."""
    try:
        inventory.require_authorized(api)
    except inventory.NotAuthorizedError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API is not marked as authorized for security testing") from None
    try:
        summary = service.run_authz_test(db, api, client)
    except service.NotEnoughIdentitiesError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Add at least two test identities with different roles") from None
    except service.NoRolesError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Set an expected minimum role on at least one endpoint") from None
    except DecryptionError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A stored credential could not be decrypted; re-enter the test identities") from None
    audit.record(db, member.organization_id, member.user_id, Action.AUTHZ_TEST_RUN, target_type="api",
                 target_id=api.id, target_label=api.name,
                 details={"requests": summary.requests, "findings": summary.findings})  # fmt: skip
    return summary
