import json
import threading

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt
from app.modules.bola.models import TestIdentity
from app.modules.findings import service as findings
from app.modules.fuzz import engine
from app.modules.inventory.models import Api
from app.modules.openapi.models import ApiSpec

ExternalRefError = engine.ExternalRefError


class FuzzSummary(BaseModel):
    operations: int  # GET/HEAD operations fuzzed (capped)
    requests: int
    findings: int
    created: int
    errors: int
    stopped: str | None  # "request cap" or "time budget" when the run was cut short
    sent_as: str


class NoSpecError(Exception):
    pass


class UnknownIdentityError(Exception):
    pass


class AlreadyRunningError(Exception):
    pass


_running: set[int] = set()
_lock = threading.Lock()


def run_fuzz_test(
    db: Session, api: Api, identity_id: int | None = None, *, use_default_identity: bool = False,
    examples: int = engine.DEFAULT_EXAMPLES, budget: int = engine.DEFAULT_BUDGET,
) -> FuzzSummary:  # fmt: skip
    """Caller must have verified the API is authorized. Raises NoSpecError, ExternalRefError,
    UnknownIdentityError, AlreadyRunningError and DecryptionError. Findings are never auto-resolved: random
    inputs finding nothing this time does not prove a bug is gone, so analysts close them (and retest)."""
    stored = db.scalar(select(ApiSpec).where(ApiSpec.api_id == api.id))
    if stored is None:
        raise NoSpecError
    identity = None
    if identity_id is not None:
        identity = db.scalar(select(TestIdentity).where(TestIdentity.id == identity_id, TestIdentity.api_id == api.id))
        if identity is None:
            raise UnknownIdentityError
    elif use_default_identity:
        identity = db.scalar(select(TestIdentity).where(TestIdentity.api_id == api.id).order_by(TestIdentity.label))
    header = None
    if identity is not None:
        header = (identity.header_name, f"{identity.token_prefix}{decrypt(identity.secret_encrypted)}")
    who = f"as {identity.label}" if identity else "anonymously"

    with _lock:
        if api.id in _running:
            raise AlreadyRunningError
        _running.add(api.id)
    try:
        result = engine.run(json.loads(stored.content), api.base_url, header=header, who=who, examples=examples, budget=budget)
    finally:
        with _lock:
            _running.discard(api.id)

    created = 0
    for draft in result.drafts:
        _, was_created = findings.record_finding(db, api, draft)
        created += was_created
    db.commit()
    return FuzzSummary(
        operations=result.operations, requests=result.requests, findings=len(result.drafts), created=created,
        errors=result.errors, stopped=result.stopped, sent_as=who,
    )  # fmt: skip
