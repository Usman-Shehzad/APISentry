from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory.deps import ApiDep
from app.modules.openapi.fetch import get_http_client
from app.modules.organizations.deps import AnalystMember, OrgMember
from app.modules.scans import service
from app.modules.scans.schemas import ScanCreate, ScanRunRead

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
router = APIRouter(prefix="/apis/{api_id}/scans", tags=["scans"])


@router.post("", response_model=ScanRunRead, status_code=status.HTTP_201_CREATED)
def launch_scan(data: ScanCreate, api: ApiDep, member: AnalystMember, db: DbSession, client: HttpClient):
    """Run the selected engines against the API and record the run. Static checks run on any API;
    network tests (auth, BOLA) are skipped with a reason unless the API is authorized."""
    if not data.modules:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Select at least one module")
    run = service.run_scan(db, api, client, data.modules, member.user_id)
    audit.record(
        db, member.organization_id, member.user_id, Action.SCAN_LAUNCHED, target_type="api",
        target_id=api.id, target_label=api.name,
        details={"modules": data.modules, "status": run.status, "created": run.findings_created},
    )  # fmt: skip
    return run


@router.get("", response_model=list[ScanRunRead])
def list_scans(api: ApiDep, _: OrgMember, db: DbSession, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return service.list_runs(db, api, limit)


@router.get("/{run_id}", response_model=ScanRunRead)
def get_scan(run_id: int, api: ApiDep, _: OrgMember, db: DbSession):
    run = service.get_run(db, api, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan run not found")
    return run
