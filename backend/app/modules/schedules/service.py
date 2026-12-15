"""Recurring scans: validation, upsert, and the tick that launches whatever is due."""

import itertools
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory.models import Api
from app.modules.scans import service as scans
from app.modules.schedules.models import ScanSchedule
from app.modules.schedules.schemas import ScheduleWrite

log = logging.getLogger("apisentry.schedules")


class InvalidCronError(ValueError):
    pass


def validate_cron(expr: str) -> None:
    """Valid 5-field cron, and never more often than `schedule_min_interval_minutes`."""
    if len(expr.split()) != 5 or not croniter.is_valid(expr):
        raise InvalidCronError("Not a valid 5-field cron expression")
    it = croniter(expr, datetime(2030, 1, 1, tzinfo=UTC))
    fires = [it.get_next(datetime) for _ in range(6)]
    gap = min((b - a).total_seconds() for a, b in itertools.pairwise(fires)) / 60
    if gap < settings.schedule_min_interval_minutes:
        raise InvalidCronError(f"Scans may run at most every {settings.schedule_min_interval_minutes} minutes")


def next_fire(expr: str, after: datetime) -> datetime:
    return croniter(expr, after).get_next(datetime)


def get_schedule(db: Session, api: Api) -> ScanSchedule | None:
    return db.scalar(select(ScanSchedule).where(ScanSchedule.api_id == api.id))


def upsert(db: Session, api: Api, data: ScheduleWrite, user_id: int | None) -> tuple[ScanSchedule, bool]:
    validate_cron(data.cron)
    sched = get_schedule(db, api)
    created = sched is None
    if sched is None:
        sched = ScanSchedule(organization_id=api.organization_id, api_id=api.id, created_by_user_id=user_id)
        db.add(sched)
    sched.enabled, sched.cron, sched.modules = data.enabled, data.cron, list(data.modules)
    sched.next_run_at = next_fire(data.cron, datetime.now(UTC)) if data.enabled else None
    db.commit()
    db.refresh(sched)
    return sched, created


def delete(db: Session, sched: ScanSchedule) -> None:
    db.delete(sched)
    db.commit()


def run_due(db: Session, now: datetime, dispatch: Callable[[int], None]) -> int:
    """Launch every enabled schedule that is due; returns how many scans were started.

    A schedule whose API still has an active scan is left alone and retried next tick. After launching,
    the next fire is computed from `now`, so downtime yields one catch-up run, never a burst.
    """
    scans.reap_stale(db)
    due = db.scalars(
        select(ScanSchedule).where(ScanSchedule.enabled.is_(True), ScanSchedule.next_run_at <= now)
    ).all()
    started = 0
    for sched in due:
        api = db.get(Api, sched.api_id)
        if api is None or scans.has_active_run(db, api):
            continue
        run = scans.create_run(db, api, sched.modules, None, "schedule")
        try:
            dispatch(run.id)
        except Exception:
            log.exception("Could not queue scheduled scan for api %s", api.id)
            scans.fail_run(db, run.id, "Could not reach the job queue")
        else:
            started += 1
        sched.last_run_at, sched.last_run_id = now, run.id
        sched.next_run_at = next_fire(sched.cron, now)
        db.commit()
        audit.record(
            db, sched.organization_id, None, Action.SCHEDULE_RUN, target_type="api", target_id=api.id,
            target_label=api.name, details={"run_id": run.id, "modules": sched.modules},
        )  # fmt: skip
    return started
