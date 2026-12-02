from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.findings import service
from app.modules.findings.schemas import (
    FindingDetail,
    FindingPage,
    FindingsSummary,
    FindingStatus,
    FindingStatusUpdate,
    Severity,
)
from app.modules.organizations.deps import AnalystMember, OrgMember

router = APIRouter(prefix="/findings", tags=["findings"])


@router.get("", response_model=FindingPage)
def list_findings(
    member: OrgMember,
    db: DbSession,
    api_id: int | None = None,
    severity: Severity | None = None,
    status: FindingStatus | None = None,
    check_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = service.list_findings(
        db,
        member.organization_id,
        api_id=api_id,
        severity=severity,
        status=status,
        check_id=check_id,
        limit=limit,
        offset=offset,
    )
    return FindingPage(items=items, total=total)


# Declared before "/{finding_id}" so "summary" is not parsed as an id.
@router.get("/summary", response_model=FindingsSummary)
def findings_summary(member: OrgMember, db: DbSession):
    return service.get_summary(db, member.organization_id)


@router.get("/{finding_id}", response_model=FindingDetail)
def get_finding(finding_id: int, member: OrgMember, db: DbSession):
    finding = service.get_finding(db, member.organization_id, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    return finding


@router.patch("/{finding_id}", response_model=FindingDetail)
def update_finding_status(finding_id: int, data: FindingStatusUpdate, member: AnalystMember, db: DbSession):
    finding = service.get_finding(db, member.organization_id, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    before = finding.status
    updated = service.set_status(db, finding, data.status)
    if before != updated.status:
        audit.record(db, member.organization_id, member.user_id, Action.FINDING_STATUS_CHANGED, target_type="finding",
                     target_id=updated.id, target_label=updated.title, details={"from": before, "to": updated.status})
    return updated
