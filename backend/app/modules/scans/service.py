"""Scan orchestration: run several engines against one API and record what each did.

Each module runs independently; one module failing or being skipped never stops the others. The
static spec analyzer runs without network access; the auth and BOLA engines need the API to be
authorized and send real (safe) requests.
"""

import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.analyzer import service as analyzer
from app.modules.authtest import service as authtest
from app.modules.bola import service as bola
from app.modules.inventory.models import Api
from app.modules.scans.models import ScanRun
from app.modules.scans.schemas import ModuleResult

log = logging.getLogger("apisentry.scans")


def _run_spec(db: Session, api: Api, _client: httpx.Client) -> ModuleResult:
    try:
        s = analyzer.analyze_api(db, api)
    except analyzer.NoSpecError:
        return ModuleResult(module="spec", status="skipped", message="No specification imported")
    return ModuleResult(module="spec", status="ok", summary=s.model_dump())


def _run_auth(db: Session, api: Api, client: httpx.Client) -> ModuleResult:
    if not api.authorized:
        return ModuleResult(module="auth", status="skipped", message="API is not authorized for testing")
    try:
        s = authtest.run_auth_test(db, api, client)
    except authtest.TargetUnreachableError:
        return ModuleResult(module="auth", status="failed", message=f"Could not reach {api.base_url}")
    return ModuleResult(module="auth", status="ok", summary=s.model_dump())


def _run_bola(db: Session, api: Api, client: httpx.Client) -> ModuleResult:
    if not api.authorized:
        return ModuleResult(module="bola", status="skipped", message="API is not authorized for testing")
    try:
        s = bola.run_bola_test(db, api, client)
    except bola.NotEnoughIdentitiesError:
        return ModuleResult(module="bola", status="skipped", message="Needs at least two test identities")
    except bola.NoObjectsError:
        return ModuleResult(module="bola", status="skipped", message="Needs at least one object reference")
    except bola.DecryptionError:
        return ModuleResult(module="bola", status="failed", message="A stored credential could not be decrypted")
    return ModuleResult(module="bola", status="ok", summary=s.model_dump())


_RUNNERS = {"spec": _run_spec, "auth": _run_auth, "bola": _run_bola}


def run_scan(
    db: Session, api: Api, client: httpx.Client, modules: list[str], launched_by: int | None
) -> ScanRun:
    """Run the requested modules in order and persist one ScanRun. Each module is isolated."""
    results: list[ModuleResult] = []
    for name in modules:
        runner = _RUNNERS.get(name)
        if runner is None:
            continue
        try:
            results.append(runner(db, api, client))
        except Exception:
            log.exception("Scan module %s crashed for api %s", name, api.id)
            db.rollback()
            results.append(ModuleResult(module=name, status="failed", message="The module crashed; see server logs"))

    ok = [r for r in results if r.status == "ok"]
    failed = [r for r in results if r.status == "failed"]
    status = "failed" if failed and not ok else "partial" if failed else "completed"

    run = ScanRun(
        organization_id=api.organization_id,
        api_id=api.id,
        launched_by_user_id=launched_by,
        status=status,
        results=[r.model_dump() for r in results],
        findings_created=sum(int(r.summary.get("created", 0)) for r in ok if r.summary),
        findings_resolved=sum(int(r.summary.get("resolved", 0)) for r in ok if r.summary),
        finished_at=datetime.now(UTC),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def list_runs(db: Session, api: Api, limit: int) -> list[ScanRun]:
    return list(
        db.scalars(select(ScanRun).where(ScanRun.api_id == api.id).order_by(ScanRun.id.desc()).limit(limit))
    )


def get_run(db: Session, api: Api, run_id: int) -> ScanRun | None:
    return db.scalar(select(ScanRun).where(ScanRun.id == run_id, ScanRun.api_id == api.id))


# --- Retest one finding / recent runs across the organization -------------------------------------

from app.modules.findings.models import Finding

# Which scan module produced a finding, from its check_id prefix. JWT findings need a fresh token
# from the user, so they cannot be retested automatically.
_MODULE_FOR_PREFIX = {"spec": "spec", "auth": "auth", "bola": "bola"}


class NotRetestableError(Exception):
    pass


def module_for(finding: Finding) -> str | None:
    return _MODULE_FOR_PREFIX.get(finding.check_id.split(".", 1)[0])


def retest_finding(db: Session, api: Api, finding: Finding, client: httpx.Client, launched_by: int | None) -> tuple[str, ScanRun]:
    """Re-run the engine that produced the finding. Returns (status before, scan run)."""
    module = module_for(finding)
    if module is None:
        raise NotRetestableError
    before = finding.status
    run = run_scan(db, api, client, [module], launched_by)
    db.refresh(finding)
    return before, run


def list_recent(db: Session, org_id: int, limit: int) -> list[tuple[ScanRun, str]]:
    rows = db.execute(
        select(ScanRun, Api.name)
        .join(Api, Api.id == ScanRun.api_id)
        .where(ScanRun.organization_id == org_id)
        .order_by(ScanRun.id.desc())
        .limit(limit)
    ).all()
    return [(run, name) for run, name in rows]
