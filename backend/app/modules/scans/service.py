"""Scan orchestration: run several engines against one API and record what each did.

Each module runs independently; one module failing or being skipped never stops the others. The
static spec analyzer runs without network access; the auth and BOLA engines need the API to be
authorized and send real (safe) requests.
"""

import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.analyzer import service as analyzer
from app.modules.authtest import service as authtest
from app.modules.bola import service as bola
from app.modules.inventory.models import Api
from app.modules.scans.models import ACTIVE, QUEUED, RUNNING, ScanRun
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


class NotCancellableError(Exception):
    """The scan has already finished."""


def create_run(db: Session, api: Api, modules: list[str], launched_by: int | None) -> ScanRun:
    """Record a scan as queued. Nothing runs yet; see execute_run."""
    run = ScanRun(
        organization_id=api.organization_id,
        api_id=api.id,
        launched_by_user_id=launched_by,
        status=QUEUED,
        modules=[m for m in modules if m in _RUNNERS],
        results=[],
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _finish(db: Session, run: ScanRun, status: str) -> ScanRun:
    ok = [r for r in run.results if r["status"] == "ok" and r.get("summary")]
    run.status = status
    run.findings_created = sum(int(r["summary"].get("created", 0)) for r in ok)
    run.findings_resolved = sum(int(r["summary"].get("resolved", 0)) for r in ok)
    run.finished_at = datetime.now(UTC)
    run.heartbeat_at = run.finished_at
    db.commit()
    db.refresh(run)
    return run


def execute_run(db: Session, run_id: int, client: httpx.Client) -> ScanRun | None:
    """Run a queued scan module by module, saving progress after each one.

    Safe to call twice for the same run (a queue may redeliver): only a `queued` run is executed.
    Checks the cancel flag between modules, never in the middle of one.
    """
    run = db.get(ScanRun, run_id)
    if run is None or run.status != QUEUED:
        return run
    api = db.get(Api, run.api_id)
    if api is None:
        run.results = [{"module": "scan", "status": "failed", "message": "The API no longer exists", "summary": None}]
        return _finish(db, run, "failed")

    run.status = RUNNING
    run.heartbeat_at = datetime.now(UTC)
    db.commit()

    cancelled = False
    for name in run.modules:
        db.refresh(run)
        if run.cancel_requested:
            cancelled = True
            break
        try:
            result = _RUNNERS[name](db, api, client)
        except Exception:
            log.exception("Scan module %s crashed for api %s", name, api.id)
            db.rollback()
            result = ModuleResult(module=name, status="failed", message="The module crashed; see server logs")
        db.refresh(run)
        run.results = [*run.results, result.model_dump()]  # reassign so the JSON change is saved
        run.heartbeat_at = datetime.now(UTC)
        db.commit()

    if cancelled:
        return _finish(db, run, "cancelled")
    ok = [r for r in run.results if r["status"] == "ok"]
    failed = [r for r in run.results if r["status"] == "failed"]
    return _finish(db, run, "failed" if failed and not ok else "partial" if failed else "completed")


def run_scan(db: Session, api: Api, client: httpx.Client, modules: list[str], launched_by: int | None) -> ScanRun:
    """Create and run a scan right now (used by the inline executor and by retest)."""
    run = create_run(db, api, modules, launched_by)
    return execute_run(db, run.id, client) or run


def request_cancel(db: Session, run: ScanRun) -> ScanRun:
    """Cancel a queued scan at once, or ask a running one to stop before its next module."""
    if run.status not in ACTIVE:
        raise NotCancellableError
    if run.status == QUEUED:
        return _finish(db, run, "cancelled")
    run.cancel_requested = True
    db.commit()
    db.refresh(run)
    return run


def reap_stale(db: Session, *, minutes: int | None = None, now: datetime | None = None) -> int:
    """Abandon scans whose worker stopped reporting, so none stays queued/running forever."""
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(minutes=settings.scan_stale_minutes if minutes is None else minutes)
    stale = list(db.scalars(select(ScanRun).where(ScanRun.status.in_(ACTIVE), ScanRun.heartbeat_at < cutoff)))
    for run in stale:
        never_started = run.status == QUEUED
        run.results = [
            *run.results,
            {
                "module": "scan",
                "status": "failed",
                "message": "No worker picked this scan up in time" if never_started else "The worker stopped responding; the scan was abandoned",
                "summary": None,
            },
        ]
        _finish(db, run, "failed")
    return len(stale)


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


def fail_run(db: Session, run_id: int, message: str) -> None:
    """Mark a still-active scan as failed with a reason (queue down, time limit, crash)."""
    run = db.get(ScanRun, run_id)
    if run is None or run.status not in ACTIVE:
        return
    run.results = [*run.results, {"module": "scan", "status": "failed", "message": message, "summary": None}]
    _finish(db, run, "failed")
