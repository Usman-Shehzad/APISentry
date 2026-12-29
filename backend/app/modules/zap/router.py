from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember
from app.modules.zap import engine, service

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/zap-scan", tags=["zap"])


class ZapRequest(BaseModel):
    budget_seconds: int = Field(default=engine.DEFAULT_BUDGET, ge=engine.MIN_BUDGET, le=engine.MAX_BUDGET)


@router.post("", response_model=service.ZapSummary)
def run_zap_scan(data: ZapRequest, api: ApiDep, member: AnalystMember, db: DbSession, client: HttpClient):
    """Spider the API with OWASP ZAP and import its passive-scan alerts. Authorized APIs only; no active scan."""
    try:
        inventory.require_authorized(api)
    except inventory.NotAuthorizedError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API is not marked as authorized for security testing") from None
    try:
        summary = service.run_zap_scan(db, api, client, data.budget_seconds)
    except service.NotConfiguredError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "OWASP ZAP is not configured (set ZAP_URL)") from None
    except service.AlreadyRunningError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A ZAP scan is already in progress for this API") from None
    except service.ZapError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"ZAP failed: {exc}") from None
    audit.record(db, member.organization_id, member.user_id, Action.ZAP_SCAN_RUN, target_type="api", target_id=api.id,
                 target_label=api.name, details={"alerts": summary.alerts, "findings": summary.findings})  # fmt: skip
    return summary
