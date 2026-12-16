"""Celery worker: runs queued scans outside the web process.

Start with:  celery -A app.worker worker --loglevel=info
"""

import logging
from datetime import UTC, datetime

import httpx
from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded
from celery.signals import worker_ready

from app.core.config import settings
from app.core.db import SessionLocal
from app.modules import models  # noqa: F401  registers every model on Base.metadata
from app.modules.scans import service

log = logging.getLogger("apisentry.worker")

celery_app = Celery("apisentry", broker=settings.celery_broker_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,  # a crashed worker's scan is redelivered; execute_run ignores non-queued runs
    worker_prefetch_multiplier=1,  # one long scan per worker slot, never hoard a backlog
    broker_connection_retry_on_startup=True,
    task_soft_time_limit=settings.scan_time_limit_seconds,
    task_time_limit=settings.scan_time_limit_seconds + 60,
)


celery_app.conf.beat_schedule = {
    "tick-schedules": {"task": "apisentry.tick_schedules", "schedule": 60.0},
}


def make_client() -> httpx.Client:
    return httpx.Client(timeout=15.0, follow_redirects=False)


@celery_app.task(name="apisentry.execute_scan")
def execute_scan(run_id: int) -> None:
    with SessionLocal() as db, make_client() as client:
        try:
            service.execute_run(db, run_id, client)
        except SoftTimeLimitExceeded:
            db.rollback()
            service.fail_run(db, run_id, "The scan exceeded its time limit and was stopped")
        except Exception:
            log.exception("Scan %s crashed in the worker", run_id)
            db.rollback()
            service.fail_run(db, run_id, "The scan crashed in the worker; see its logs")


@celery_app.task(name="apisentry.send_notification", bind=True, max_retries=None)
def send_notification(self, delivery_id: int) -> None:
    from app.modules.notifications import service as notifications

    with SessionLocal() as db, notifications.make_client() as client:
        delivery = notifications.deliver(db, delivery_id, client)
        pending = delivery is not None and delivery.status == "pending"
        attempts = delivery.attempts if delivery is not None else 0
    if pending:  # deliver() marks it failed after MAX_ATTEMPTS, which ends the retries
        raise self.retry(countdown=30 * 4 ** (attempts - 1))


@celery_app.task(name="apisentry.tick_schedules")
def tick_schedules() -> int:
    """Run by celery beat every minute: launch the scans that are due."""
    from app.modules.scans import jobs
    from app.modules.schedules import service as schedules

    with SessionLocal() as db:
        return schedules.run_due(db, datetime.now(UTC), jobs.enqueue)


@worker_ready.connect
def _abandon_stale_scans(**_kwargs) -> None:
    """On worker start, fail scans whose previous worker died mid-run."""
    with SessionLocal() as db:
        n = service.reap_stale(db)
        if n:
            log.warning("Abandoned %d stale scan(s) left over from a previous worker", n)
