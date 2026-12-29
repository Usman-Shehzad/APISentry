from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.crypto import DecryptionError
from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.fuzz import engine, service
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.organizations.deps import AnalystMember

router = APIRouter(prefix="/apis/{api_id}/fuzz-test", tags=["fuzz"])


class FuzzRequest(BaseModel):
    identity_id: int | None = None  # send as this test identity; none = anonymous
    examples: int = Field(default=engine.DEFAULT_EXAMPLES, ge=engine.MIN_EXAMPLES, le=engine.MAX_EXAMPLES)
    budget_seconds: int = Field(default=engine.DEFAULT_BUDGET, ge=engine.MIN_BUDGET, le=engine.MAX_BUDGET)


@router.post("", response_model=service.FuzzSummary)
def run_fuzz_test(data: FuzzRequest, api: ApiDep, member: AnalystMember, db: DbSession):
    """Generate inputs from the imported spec for its GET/HEAD operations and look for 5xx and schema violations.
    Authorized APIs only; read-only methods, capped volume and time."""
    try:
        inventory.require_authorized(api)
    except inventory.NotAuthorizedError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API is not marked as authorized for security testing") from None
    try:
        summary = service.run_fuzz_test(db, api, data.identity_id, examples=data.examples, budget=data.budget_seconds)
    except service.NoSpecError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Import an OpenAPI specification first") from None
    except service.ExternalRefError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except service.UnknownIdentityError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Test identity not found on this API") from None
    except service.AlreadyRunningError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A fuzzing run is already in progress for this API") from None
    except DecryptionError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A stored credential could not be decrypted; re-enter the identity") from None
    audit.record(db, member.organization_id, member.user_id, Action.FUZZ_TEST_RUN, target_type="api",
                 target_id=api.id, target_label=api.name,
                 details={"requests": summary.requests, "findings": summary.findings})  # fmt: skip
    return summary
