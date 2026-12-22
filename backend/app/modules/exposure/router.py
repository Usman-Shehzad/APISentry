from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.crypto import DecryptionError
from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.exposure import service
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/exposure-test", tags=["exposure"])


class ExposureRequest(BaseModel):
    identity_id: int | None = None  # fetch as this test identity; none = anonymous


@router.post("", response_model=service.ExposureSummary)
def run_exposure_test(data: ExposureRequest, api: ApiDep, member: AnalystMember, db: DbSession, client: HttpClient):
    """Fetch GET endpoints and look for secrets and personal data in the responses. Authorized APIs only."""
    try:
        inventory.require_authorized(api)
    except inventory.NotAuthorizedError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API is not marked as authorized for security testing") from None
    try:
        summary = service.run_exposure_test(db, api, client, data.identity_id)
    except service.UnknownIdentityError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Test identity not found on this API") from None
    except service.NoEndpointsError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Add or import at least one GET endpoint") from None
    except DecryptionError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A stored credential could not be decrypted; re-enter the identity") from None
    audit.record(db, member.organization_id, member.user_id, Action.EXPOSURE_TEST_RUN, target_type="api",
                 target_id=api.id, target_label=api.name,
                 details={"checked": summary.checked, "findings": summary.findings})  # fmt: skip
    return summary
