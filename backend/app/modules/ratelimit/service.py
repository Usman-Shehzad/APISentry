from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt
from app.modules.bola.models import TestIdentity
from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingStatus
from app.modules.inventory.models import Api, Endpoint
from app.modules.ratelimit import engine
from app.modules.ratelimit.models import RateLimitCheck
from app.modules.ratelimit.schemas import RateLimitRequest


class UnknownTargetError(Exception):
    """The endpoint or identity does not belong to this API."""


class UnsafeTargetError(Exception):
    """Only GET/HEAD endpoints may be burst-tested."""


class CooldownError(Exception):
    """A burst was sent to this API moments ago."""


def get_check(db: Session, api: Api) -> RateLimitCheck | None:
    return db.scalar(select(RateLimitCheck).where(RateLimitCheck.api_id == api.id))


def _target(db: Session, api: Api, endpoint_id: int, identity_id: int | None) -> tuple[Endpoint, TestIdentity | None]:
    endpoint = db.scalar(select(Endpoint).where(Endpoint.id == endpoint_id, Endpoint.api_id == api.id))
    if endpoint is None:
        raise UnknownTargetError("Endpoint not found on this API")
    if endpoint.method not in engine.SAFE_METHODS:
        raise UnsafeTargetError
    identity = None
    if identity_id is not None:
        identity = db.scalar(select(TestIdentity).where(TestIdentity.id == identity_id, TestIdentity.api_id == api.id))
        if identity is None:
            raise UnknownTargetError("Test identity not found on this API")
    return endpoint, identity


def run_check(
    db: Session, api: Api, data: RateLimitRequest, client, *, spread: float | None = None
) -> RateLimitCheck:  # fmt: skip
    """Caller must have verified the API is authorized. Saves the choice and the outcome."""
    endpoint, identity = _target(db, api, data.endpoint_id, data.identity_id)
    check = get_check(db, api)
    now = datetime.now(UTC)
    cooldown = timedelta(seconds=settings.rate_limit_cooldown_seconds)
    if check is not None and check.ran_at is not None and now - check.ran_at < cooldown:
        raise CooldownError
    auth = None
    if identity is not None:
        auth = (identity.header_name, f"{identity.token_prefix}{decrypt(identity.secret_encrypted)}")

    if check is None:
        check = RateLimitCheck(organization_id=api.organization_id, api_id=api.id)
        db.add(check)
    check.endpoint_id, check.identity_id, check.requests = endpoint.id, data.identity_id, data.requests
    check.ran_at = now  # saved before sending, so a repeat click during the burst hits the cooldown
    db.commit()

    result = engine.run(
        client, api.base_url, endpoint.method, endpoint.path, endpoint_id=endpoint.id, auth_header=auth,
        requests=data.requests, spread=engine.SPREAD_SECONDS if spread is None else spread,
    )  # fmt: skip

    created = resolved = 0
    if result.draft is not None:
        _, was_created = findings.record_finding(db, api, result.draft)
        created = int(was_created)
    elif result.outcome == "throttled":  # inconclusive runs prove nothing, so they resolve nothing
        resolved = db.execute(
            update(Finding)
            .where(
                Finding.api_id == api.id,
                Finding.check_id == engine.CHECK_ID,
                Finding.method == endpoint.method,
                Finding.path == endpoint.path,
                Finding.status.in_([FindingStatus.open.value, FindingStatus.confirmed.value]),
            )
            .values(status=FindingStatus.fixed.value)
        ).rowcount
    check.result = {
        "outcome": result.outcome, "detail": result.detail, "sent": result.sent, "statuses": result.statuses,
        "created": created, "resolved": resolved,
    }  # fmt: skip
    db.commit()
    db.refresh(check)
    return check
