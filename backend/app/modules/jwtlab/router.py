from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.jwtlab import service
from app.modules.jwtlab.engine import TokenError
from app.modules.jwtlab.schemas import JwtAnalysisRequest, JwtAnalysisResult
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/jwt-analysis", tags=["jwt"])


@router.post("", response_model=JwtAnalysisResult)
def analyze_jwt(
    data: JwtAnalysisRequest, api: ApiDep, member: AnalystMember, db: DbSession, client: HttpClient
):
    """Inspect a token you supply. Tamper tests (extra requests) need an endpoint and an authorized API."""
    if data.endpoint_id is not None:
        try:
            inventory.require_authorized(api)
        except inventory.NotAuthorizedError:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "API is not marked as authorized for security testing"
            ) from None
    try:
        result = service.analyze(db, api, data.token, data.endpoint_id, client)
    except TokenError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except service.UnsafeEndpointError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a GET or HEAD endpoint of this API"
        ) from None
    audit.record(
        db, member.organization_id, member.user_id, Action.JWT_ANALYZED, target_type="api",
        target_id=api.id, target_label=api.name,
        details={"issues": len(result.issues), "tamper": result.tamper_status},
    )  # fmt: skip
    return result
