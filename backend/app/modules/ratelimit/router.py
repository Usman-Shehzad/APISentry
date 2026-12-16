from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.crypto import DecryptionError
from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember, OrgMember
from app.modules.ratelimit import service
from app.modules.ratelimit.schemas import RateLimitRead, RateLimitRequest

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/rate-limit", tags=["rate-limit"])


@router.get("", response_model=RateLimitRead | None)
def get_check(api: ApiDep, _: OrgMember, db: DbSession):
    return service.get_check(db, api)


@router.post("/test", response_model=RateLimitRead)
def run_check(data: RateLimitRequest, api: ApiDep, member: AnalystMember, db: DbSession, client: HttpClient):
    """Send a short, capped, sequential burst to one GET/HEAD endpoint of an authorized API."""
    try:
        inventory.require_authorized(api)
    except inventory.NotAuthorizedError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API is not marked as authorized for security testing") from None
    try:
        check = service.run_check(db, api, data, client)
    except service.UnknownTargetError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except service.UnsafeTargetError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a GET or HEAD endpoint") from None
    except service.CooldownError:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "This API was just tested; wait a moment") from None
    except DecryptionError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A stored credential could not be decrypted; re-enter the identity") from None
    audit.record(db, member.organization_id, member.user_id, Action.RATE_LIMIT_TEST_RUN, target_type="api",
                 target_id=api.id, target_label=api.name,
                 details={"sent": check.result["sent"], "outcome": check.result["outcome"]})  # fmt: skip
    return check
