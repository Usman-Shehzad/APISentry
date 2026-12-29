"""Scan orchestration: run several engines against one API and record what each did.

Each module runs independently; one module failing or being skipped never stops the others. The
static spec analyzer runs without network access; the auth and BOLA engines need the API to be
authorized and send real (safe) requests.
"""

import logging
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import DecryptionError
from app.modules.analyzer import service as analyzer
from app.modules.authtest import service as authtest
from app.modules.authz import service as authz
from app.modules.bola import service as bola
from app.modules.exposure import service as exposure
from app.modules.findings.models import Finding
from app.modules.fuzz import service as fuzz
from app.modules.inventory.models import Api
from app.modules.notifications import service as notifications
from app.modules.ratelimit import service as ratelimit
from app.modules.ratelimit.schemas import RateLimitRequest
from app.modules.scans.models import ACTIVE, FINISHED, QUEUED, RUNNING, ScanRun
from app.modules.scans.schemas import ModuleResult
from app.modules.zap import service as zap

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
        return ModuleResult(
            module="bola",
            status="skipped",
            message="Needs at least two test identities",
        )
    except bola.NoObjectsError:
        return ModuleResult(
            module="bola",
            status="skipped",
            message="Needs at least one object reference",
        )
    except bola.DecryptionError:
        return ModuleResult(
            module="bola",
            status="failed",
            message="A stored credential could not be decrypted",
        )
    return ModuleResult(module="bola", status="ok", summary=s.model_dump())


def _run_authz(db: Session, api: Api, client: httpx.Client) -> ModuleResult:
    if not api.authorized:
        return ModuleResult(module="authz", status="skipped", message="API is not authorized for testing")
    try:
        s = authz.run_authz_test(db, api, client)
    except authz.NotEnoughIdentitiesError:
        return ModuleResult(module="authz", status="skipped", message="Needs at least two test identities")
    except authz.NoRolesError:
        return ModuleResult(module="authz", status="skipped", message="Set an expected minimum role on an endpoint")
    except DecryptionError:
        return ModuleResult(module="authz", status="failed", message="A stored credential could not be decrypted")
    return ModuleResult(module="authz", status="ok", summary=s.model_dump())


def _run_exposure(db: Session, api: Api, client: httpx.Client) -> ModuleResult:
    if not api.authorized:
        return ModuleResult(module="exposure", status="skipped", message="API is not authorized for testing")
    try:
        s = exposure.run_exposure_test(db, api, client, use_default_identity=True)
    except exposure.NoEndpointsError:
        return ModuleResult(module="exposure", status="skipped", message="Needs at least one GET endpoint")
    except DecryptionError:
        return ModuleResult(module="exposure", status="failed", message="A stored credential could not be decrypted")
    return ModuleResult(module="exposure", status="ok", summary=s.model_dump())


def _run_fuzz(db: Session, api: Api, _client: httpx.Client) -> ModuleResult:
    if not api.authorized:
        return ModuleResult(module="fuzz", status="skipped", message="API is not authorized for testing")
    try:
        s = fuzz.run_fuzz_test(db, api, use_default_identity=True)
    except fuzz.NoSpecError:
        return ModuleResult(module="fuzz", status="skipped", message="Import an OpenAPI specification first")
    except fuzz.ExternalRefError as exc:
        return ModuleResult(module="fuzz", status="skipped", message=str(exc))
    except fuzz.AlreadyRunningError:
        return ModuleResult(module="fuzz", status="skipped", message="A fuzzing run is already in progress")
    except DecryptionError:
        return ModuleResult(module="fuzz", status="failed", message="A stored credential could not be decrypted")
    return ModuleResult(module="fuzz", status="ok", summary=s.model_dump())


def _run_zap(db: Session, api: Api, client: httpx.Client) -> ModuleResult:
    if not api.authorized:
        return ModuleResult(module="zap", status="skipped", message="API is not authorized for testing")
    try:
        s = zap.run_zap_scan(db, api, client)
    except zap.NotConfiguredError:
        return ModuleResult(module="zap", status="skipped", message="OWASP ZAP is not configured (set ZAP_URL)")
    except zap.AlreadyRunningError:
        return ModuleResult(module="zap", status="skipped", message="A ZAP scan is already in progress")
    except zap.ZapError as exc:
        return ModuleResult(module="zap", status="failed", message=f"ZAP failed: {exc}")
    return ModuleResult(module="zap", status="ok", summary=s.model_dump())


def _run_ratelimit(db: Session, api: Api, client: httpx.Client) -> ModuleResult:
    if not api.authorized:
        return ModuleResult(module="ratelimit", status="skipped", message="API is not authorized for testing")
    saved = ratelimit.get_check(db, api)
    if saved is None:
        return ModuleResult(module="ratelimit", status="skipped", message="Run the rate-limit check once to choose an endpoint")
    request = RateLimitRequest(endpoint_id=saved.endpoint_id, identity_id=saved.identity_id, requests=saved.requests)
    try:
        check = ratelimit.run_check(db, api, request, client)
    except ratelimit.CooldownError:
        return ModuleResult(module="ratelimit", status="skipped", message="Tested moments ago")
    except (ratelimit.UnknownTargetError, ratelimit.UnsafeTargetError):
        return ModuleResult(module="ratelimit", status="skipped", message="The chosen endpoint is no longer testable")
    except DecryptionError:
        return ModuleResult(module="ratelimit", status="failed", message="A stored credential could not be decrypted")
    result = check.result
    status = "skipped" if result["outcome"] == "inconclusive" else "ok"
    summary = {"sent": result["sent"], "created": result["created"], "resolved": result["resolved"]}
    return ModuleResult(module="ratelimit", status=status, message=result["detail"], summary=summary)


_RUNNERS = {"spec": _run_spec, "auth": _run_auth, "bola": _run_bola, "authz": _run_authz, "exposure": _run_exposure, "ratelimit": _run_ratelimit, "fuzz": _run_fuzz, "zap": _run_zap}


class NotCancellableError(Exception):
    """The scan has already finished."""


def has_active_run(db: Session, api: Api) -> bool:
    return (
        db.scalar(select(ScanRun.id).where(ScanRun.api_id == api.id, ScanRun.status.in_(ACTIVE)).limit(1)) is not None
    )


def create_run(
    db: Session,
    api: Api,
    modules: list[str],
    launched_by: int | None,
    trigger: str = "manual",
) -> ScanRun:
    """Record a scan as queued. Nothing runs yet; see execute_run."""
    run = ScanRun(
        trigger=trigger,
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


# --- Run-to-run diff -------------------------------------------------------------------------------

_UNRESOLVED = ("open", "confirmed")
_LIST_CAP = 50


def _snapshot(db: Session, api: Api, modules: list[str]) -> dict[int, str]:
    """{finding id: status} for the findings the selected modules can produce."""
    rows = db.execute(select(Finding.id, Finding.status, Finding.check_id).where(Finding.api_id == api.id)).all()
    return {fid: st for fid, st, check in rows if check.split(".", 1)[0] in modules}


def _brief(f: Finding) -> dict:
    return {
        "id": f.id,
        "title": f.title,
        "severity": f.severity,
        "method": f.method,
        "path": f.path,
    }


def _diff(db: Session, api: Api, before: dict[int, str], after: dict[int, str]) -> dict:
    """Classify what changed between two snapshots: new, resolved, regressed, still_open."""
    groups: dict[str, list[int]] = {
        "new": [],
        "resolved": [],
        "regressed": [],
        "still_open": [],
    }
    for fid, now in after.items():
        was = before.get(fid)
        if was is None:
            if now in _UNRESOLVED:
                groups["new"].append(fid)
        elif was == "fixed" and now in _UNRESOLVED:
            groups["regressed"].append(fid)
        elif was in _UNRESOLVED and now == "fixed":
            groups["resolved"].append(fid)
        elif was in _UNRESOLVED and now in _UNRESOLVED:
            groups["still_open"].append(fid)
    needed = {i for ids in groups.values() for i in ids}
    by_id = {f.id: f for f in db.scalars(select(Finding).where(Finding.id.in_(needed)))} if needed else {}
    changes: dict = {k: len(v) for k, v in groups.items()}
    for key in ("new", "resolved", "regressed"):
        changes[f"{key}_items"] = [_brief(by_id[i]) for i in sorted(groups[key])[:_LIST_CAP]]
    open_now = db.scalars(select(Finding).where(Finding.api_id == api.id, Finding.status.in_(_UNRESOLVED))).all()
    by_sev: dict[str, int] = {}
    for f in open_now:
        by_sev[f.severity] = by_sev.get(f.severity, 0) + 1
    changes["open_total"] = len(open_now)
    changes["by_severity"] = by_sev
    return changes


def _finish(db: Session, run: ScanRun, status: str) -> ScanRun:
    ok = [r for r in run.results if r["status"] == "ok" and r.get("summary")]
    run.status = status
    run.findings_created = sum(int(r["summary"].get("created", 0)) for r in ok)
    run.findings_resolved = sum(int(r["summary"].get("resolved", 0)) for r in ok)
    run.finished_at = datetime.now(UTC)
    run.heartbeat_at = run.finished_at
    db.commit()
    db.refresh(run)
    notifications.after_scan(db, run)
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
        run.results = [
            {
                "module": "scan",
                "status": "failed",
                "message": "The API no longer exists",
                "summary": None,
            }
        ]
        return _finish(db, run, "failed")

    run.status = RUNNING
    run.heartbeat_at = datetime.now(UTC)
    db.commit()
    before = _snapshot(db, api, run.modules)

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
            result = ModuleResult(
                module=name,
                status="failed",
                message="The module crashed; see server logs",
            )
        db.refresh(run)
        run.results = [
            *run.results,
            result.model_dump(),
        ]  # reassign so the JSON change is saved
        run.heartbeat_at = datetime.now(UTC)
        db.commit()

    run.changes = _diff(db, api, before, _snapshot(db, api, run.modules))
    if cancelled:
        return _finish(db, run, "cancelled")
    ok = [r for r in run.results if r["status"] == "ok"]
    failed = [r for r in run.results if r["status"] == "failed"]
    return _finish(db, run, "failed" if failed and not ok else "partial" if failed else "completed")


def run_scan(
    db: Session,
    api: Api,
    client: httpx.Client,
    modules: list[str],
    launched_by: int | None,
    trigger: str = "manual",
) -> ScanRun:
    """Create and run a scan right now (used by the inline executor and by retest)."""
    run = create_run(db, api, modules, launched_by, trigger)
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
                "message": "No worker picked this scan up in time"
                if never_started
                else "The worker stopped responding; the scan was abandoned",
                "summary": None,
            },
        ]
        _finish(db, run, "failed")
    return len(stale)


def list_runs(db: Session, api: Api, limit: int) -> list[ScanRun]:
    return list(db.scalars(select(ScanRun).where(ScanRun.api_id == api.id).order_by(ScanRun.id.desc()).limit(limit)))


def get_run(db: Session, api: Api, run_id: int) -> ScanRun | None:
    return db.scalar(select(ScanRun).where(ScanRun.id == run_id, ScanRun.api_id == api.id))


# --- Retest one finding / recent runs across the organization -------------------------------------


# Which scan module produced a finding, from its check_id prefix. JWT findings need a fresh token
# from the user, so they cannot be retested automatically.
_MODULE_FOR_PREFIX = {"spec": "spec", "auth": "auth", "bola": "bola", "authz": "authz", "exposure": "exposure", "ratelimit": "ratelimit", "fuzz": "fuzz", "zap": "zap"}


class NotRetestableError(Exception):
    pass


def module_for(finding: Finding) -> str | None:
    return _MODULE_FOR_PREFIX.get(finding.check_id.split(".", 1)[0])


def retest_finding(
    db: Session,
    api: Api,
    finding: Finding,
    client: httpx.Client,
    launched_by: int | None,
) -> tuple[str, ScanRun]:
    """Re-run the engine that produced the finding. Returns (status before, scan run)."""
    module = module_for(finding)
    if module is None:
        raise NotRetestableError
    before = finding.status
    run = run_scan(db, api, client, [module], launched_by, "retest")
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
    run.results = [
        *run.results,
        {"module": "scan", "status": "failed", "message": message, "summary": None},
    ]
    _finish(db, run, "failed")


def trend(db: Session, org_id: int, days: int, today: date | None = None) -> list[dict]:
    """Open findings per day across the organization, from each finished scan's snapshot.

    For each day, every API contributes the snapshot of its latest finished run up to that day (an API
    with no run yet contributes nothing). Days before the first run are zero.
    """
    today = today or datetime.now(UTC).date()
    first = today - timedelta(days=days - 1)
    runs = db.scalars(
        select(ScanRun)
        .where(ScanRun.organization_id == org_id, ScanRun.status.in_(FINISHED), ScanRun.changes.is_not(None))
        .order_by(ScanRun.finished_at, ScanRun.id)
    ).all()
    latest: dict[int, dict] = {}  # api id -> its latest snapshot as of the day being built
    pending = list(runs)
    points: list[dict] = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        while pending and (pending[0].finished_at or pending[0].started_at).date() <= day:
            r = pending.pop(0)
            latest[r.api_id] = r.changes
        by_sev: dict[str, int] = {}
        for snap in latest.values():
            for sev, n in (snap.get("by_severity") or {}).items():
                by_sev[sev] = by_sev.get(sev, 0) + n
        points.append({"date": day.isoformat(), "open_total": sum(by_sev.values()), "by_severity": by_sev})
    return points
