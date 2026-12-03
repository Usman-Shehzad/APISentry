from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.authtest import service
from app.modules.authtest.schemas import AuthTestSummary
from app.modules.inventory.deps import AuthorizedApiDep
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/auth-test", tags=["authtest"])


@router.post("", response_model=AuthTestSummary)
def run_auth_test(api: AuthorizedApiDep, member: AnalystMember, db: DbSession, client: HttpClient):
    """Probe the API's secured GET/HEAD endpoints without valid credentials. Authorized APIs only."""
    try:
        summary = service.run_auth_test(db, api, client)
    except service.TargetUnreachableError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Could not reach {api.base_url}") from None
    audit.record(
        db, member.organization_id, member.user_id, Action.AUTH_TEST_RUN, target_type="api",
        target_id=api.id, target_label=api.name,
        details={"tested": summary.tested, "findings": summary.findings},
    )  # fmt: skip
    return summary
