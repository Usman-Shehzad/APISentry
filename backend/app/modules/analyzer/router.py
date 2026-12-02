from fastapi import APIRouter, HTTPException, status

from app.core.db import DbSession
from app.modules.analyzer import service
from app.modules.analyzer.schemas import AnalysisSummary
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory.deps import ApiDep
from app.modules.organizations.deps import AnalystMember

router = APIRouter(prefix="/apis/{api_id}/analysis", tags=["analyzer"])


@router.post("", response_model=AnalysisSummary)
def run_analysis(api: ApiDep, member: AnalystMember, db: DbSession):
    """Re-run the static checks on the API's imported specification. Sends no traffic to the API."""
    try:
        summary = service.analyze_api(db, api)
    except service.NoSpecError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No specification imported for this API") from None
    audit.record(
        db, member.organization_id, member.user_id, Action.SPEC_ANALYZED, target_type="api",
        target_id=api.id, target_label=api.name,
        details={"findings": summary.findings, "created": summary.created, "resolved": summary.resolved},
    )  # fmt: skip
    return summary
