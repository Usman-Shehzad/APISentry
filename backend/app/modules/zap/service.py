import threading

import httpx
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.findings import service as findings
from app.modules.inventory.models import Api
from app.modules.zap import engine

ZapError = engine.ZapError


class ZapSummary(BaseModel):
    urls_found: int
    alerts: int
    findings: int
    created: int
    stopped: str | None


class NotConfiguredError(Exception):
    pass


class AlreadyRunningError(Exception):
    pass


_running: set[int] = set()
_lock = threading.Lock()


def run_zap_scan(db: Session, api: Api, client: httpx.Client, budget: int = engine.DEFAULT_BUDGET) -> ZapSummary:
    """Caller must have verified the API is authorized. Raises NotConfiguredError, AlreadyRunningError, ZapError.
    Findings are never auto-resolved: ZAP's session still holds old alerts, so absence proves nothing."""
    if not settings.zap_url:
        raise NotConfiguredError
    with _lock:
        if api.id in _running:
            raise AlreadyRunningError
        _running.add(api.id)
    try:
        result = engine.run(client, settings.zap_url, settings.zap_api_key, api.base_url, budget=budget)
    finally:
        with _lock:
            _running.discard(api.id)
    created = 0
    for draft in result.drafts:
        _, was_created = findings.record_finding(db, api, draft)
        created += was_created
    db.commit()
    return ZapSummary(
        urls_found=result.urls_found, alerts=result.alerts, findings=len(result.drafts), created=created, stopped=result.stopped
    )
