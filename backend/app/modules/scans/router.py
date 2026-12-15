from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.config import settings
from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory.deps import ApiDep
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember, OrgMember
from app.modules.scans import jobs, service
from app.modules.scans.schemas import ScanCreate, ScanRunRead

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/scans", tags=["scans"])


@router.post("", response_model=ScanRunRead, status_code=status.HTTP_201_CREATED)
def launch_scan(
    data: ScanCreate,
    api: ApiDep,
    member: AnalystMember,
    db: DbSession,
    client: HttpClient,
):
    """Run the selected engines against the API and record the run. Static checks run on any API;
    network tests (auth, BOLA) are skipped with a reason unless the API is authorized."""
    if not data.modules:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Select at least one module")
    if service.has_active_run(db, api):
        raise HTTPException(status.HTTP_409_CONFLICT, "A scan is already queued or running for this API")
    run = service.create_run(db, api, data.modules, member.user_id)
    if settings.scan_executor == "celery":
        try:
            jobs.enqueue(run.id)
        except jobs.QueueUnavailableError:
            service.fail_run(db, run.id, "Could not reach the job queue")
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "The scan queue is unavailable; the scan was not started",
            ) from None
    else:
        service.execute_run(db, run.id, client)
        db.refresh(run)
    audit.record(
        db, member.organization_id, member.user_id, Action.SCAN_LAUNCHED, target_type="api",
        target_id=api.id, target_label=api.name,
        details={"modules": data.modules, "status": run.status, "created": run.findings_created},
    )  # fmt: skip
    return run


@router.get("", response_model=list[ScanRunRead])
def list_scans(
    api: ApiDep,
    _: OrgMember,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    service.reap_stale(db)
    return service.list_runs(db, api, limit)


@router.get("/{run_id}", response_model=ScanRunRead)
def get_scan(run_id: int, api: ApiDep, _: OrgMember, db: DbSession):
    service.reap_stale(db)
    run = service.get_run(db, api, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan run not found")
    return run


from app.modules.findings import service as findings
from app.modules.inventory import service as inventory
from app.modules.scans.schemas import RetestResult, ScanRunWithApi

org_router = APIRouter(prefix="/scans", tags=["scans"])
retest_router = APIRouter(prefix="/findings", tags=["scans"])


@org_router.get("/recent", response_model=list[ScanRunWithApi])
def recent_scans(member: OrgMember, db: DbSession, limit: Annotated[int, Query(ge=1, le=50)] = 10):
    """Latest scan runs across every API in the organization."""
    service.reap_stale(db)
    return [
        ScanRunWithApi(**ScanRunRead.model_validate(run).model_dump(), api_name=name)
        for run, name in service.list_recent(db, member.organization_id, limit)
    ]


@org_router.get("/trend")
def scan_trend(member: OrgMember, db: DbSession, days: Annotated[int, Query(ge=7, le=90)] = 30):
    """Open findings per day (total and by severity), built from each API's latest scan snapshot."""
    return service.trend(db, member.organization_id, days)


@retest_router.post("/{finding_id}/retest", response_model=RetestResult)
def retest_finding(finding_id: int, member: AnalystMember, db: DbSession, client: HttpClient):
    """Re-run the engine that produced this finding and report whether it still reproduces."""
    finding = findings.get_finding(db, member.organization_id, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    api = inventory.get_api(db, member.organization_id, finding.api_id)
    if api is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API not found")
    try:
        before, run = service.retest_finding(db, api, finding, client, member.user_id)
    except service.NotRetestableError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "This finding cannot be retested automatically (JWT findings need a fresh token: use the JWT analyzer)",
        ) from None
    audit.record(
        db, member.organization_id, member.user_id, Action.FINDING_RETESTED, target_type="finding",
        target_id=finding.id, target_label=finding.title, details={"from": before, "to": finding.status},
    )  # fmt: skip
    return RetestResult(
        finding_id=finding.id, module=service.module_for(finding) or "", status_before=before,
        status_after=finding.status, scan_run=ScanRunRead.model_validate(run),
    )  # fmt: skip


@router.post("/{run_id}/cancel", response_model=ScanRunRead)
def cancel_scan(run_id: int, api: ApiDep, member: AnalystMember, db: DbSession):
    """Cancel a queued scan now, or stop a running one before its next module."""
    run = service.get_run(db, api, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan run not found")
    try:
        run = service.request_cancel(db, run)
    except service.NotCancellableError:
        raise HTTPException(status.HTTP_409_CONFLICT, "This scan has already finished") from None
    audit.record(
        db, member.organization_id, member.user_id, Action.SCAN_CANCELLED, target_type="api",
        target_id=api.id, target_label=api.name, details={"run": run.id, "status": run.status},
    )  # fmt: skip
    return run
