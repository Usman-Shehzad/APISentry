"""Channels, deciding what a finished scan should announce, and delivering it."""

import logging
import re
import secrets
from datetime import UTC, datetime

import httpx
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import DecryptionError, decrypt, encrypt
from app.modules.inventory.models import Api
from app.modules.notifications import guard, senders
from app.modules.notifications.models import NotificationChannel, NotificationDelivery
from app.modules.notifications.schemas import ChannelCreate, ChannelUpdate
from app.modules.scans.models import ScanRun

log = logging.getLogger("apisentry.notifications")

MAX_ATTEMPTS = 3
MAX_RECIPIENTS = 10
MAX_ITEMS = 10  # findings listed per section of a message
_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


class InvalidChannelError(ValueError):
    pass


def _mask_email(address: str) -> str:
    local, _, domain = address.partition("@")
    return f"{local[:1]}***@{domain}"


def _clean_target(kind: str, target: str) -> tuple[str, str]:
    """Validate a destination; returns (value to store, hint that is safe to show)."""
    if kind == "email":
        addresses = [a for a in re.split(r"[,;\s]+", target.strip()) if a]
        if not addresses or len(addresses) > MAX_RECIPIENTS:
            raise InvalidChannelError(f"Give between 1 and {MAX_RECIPIENTS} email addresses")
        try:
            addresses = [validate_email(a, check_deliverability=False).normalized for a in addresses]
        except EmailNotValidError as exc:
            raise InvalidChannelError(str(exc)) from None
        hint = _mask_email(addresses[0]) + (f" +{len(addresses) - 1}" if len(addresses) > 1 else "")
        return ",".join(addresses), hint[:200]
    url = target.strip()
    try:
        guard.check_url(url, kind=kind)
    except guard.UnsafeUrlError as exc:
        raise InvalidChannelError(str(exc)) from None
    return url, url.split("/")[2][:200]  # host only: the path of a webhook URL is a credential


def _own_api_ids(db: Session, org_id: int, ids: list[int]) -> list[int]:
    if not ids:
        return []
    found = set(db.scalars(select(Api.id).where(Api.organization_id == org_id, Api.id.in_(ids))))
    if set(ids) - found:
        raise InvalidChannelError("Unknown API in api_ids")
    return sorted(found)


def create_channel(db: Session, org_id: int, data: ChannelCreate) -> tuple[NotificationChannel, str | None]:
    """Returns (channel, generated signing secret or None)."""
    target, hint = _clean_target(data.kind, data.target)
    secret, generated = data.secret, None
    if data.kind == "webhook" and not secret:
        secret = generated = secrets.token_urlsafe(32)
    channel = NotificationChannel(
        organization_id=org_id, name=data.name.strip(), kind=data.kind, target_encrypted=encrypt(target),
        secret_encrypted=encrypt(secret) if data.kind == "webhook" else None, target_hint=hint,
        enabled=data.enabled, min_severity=data.min_severity, events=list(dict.fromkeys(data.events)),
        api_ids=_own_api_ids(db, org_id, data.api_ids),
    )  # fmt: skip
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return channel, generated


def update_channel(db: Session, channel: NotificationChannel, data: ChannelUpdate) -> NotificationChannel:
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "target" in changes:
        target, channel.target_hint = _clean_target(channel.kind, changes.pop("target"))
        channel.target_encrypted = encrypt(target)
    if "secret" in changes and channel.kind == "webhook":
        channel.secret_encrypted = encrypt(changes.pop("secret"))
    changes.pop("secret", None)
    if "api_ids" in changes:
        changes["api_ids"] = _own_api_ids(db, channel.organization_id, changes["api_ids"])
    for field, value in changes.items():
        setattr(channel, field, value)
    db.commit()
    db.refresh(channel)
    return channel


def list_channels(db: Session, org_id: int) -> list[NotificationChannel]:
    query = select(NotificationChannel).where(NotificationChannel.organization_id == org_id)
    return list(db.scalars(query.order_by(NotificationChannel.id)))


def get_channel(db: Session, org_id: int, channel_id: int) -> NotificationChannel | None:
    return db.scalar(
        select(NotificationChannel).where(
            NotificationChannel.id == channel_id, NotificationChannel.organization_id == org_id
        )
    )


def list_deliveries(db: Session, org_id: int, limit: int) -> list[NotificationDelivery]:
    query = select(NotificationDelivery).where(NotificationDelivery.organization_id == org_id)
    return list(db.scalars(query.order_by(NotificationDelivery.id.desc()).limit(limit)))


def build_message(channel: NotificationChannel, run: ScanRun, api_name: str) -> dict | None:
    """What this channel should be told about this run, or None if nothing matches its rules."""
    changes = run.changes or {}
    floor = _RANK[channel.min_severity]

    def matching(key: str, event: str) -> list[dict]:
        if event not in channel.events:
            return []
        return [i for i in changes.get(f"{key}_items", []) if _RANK.get(i["severity"], 0) >= floor]

    new, regressed = matching("new", "new_finding"), matching("regressed", "regression")
    failed = run.status == "failed" and "scan_failed" in channel.events
    if not (new or regressed or failed):
        return None
    parts = [f"{len(new)} new" if new else "", f"{len(regressed)} regressed" if regressed else ""]
    counts = " and ".join(p for p in parts if p)
    headline = f"{counts} finding(s) on {api_name}" if counts else f"Scan failed on {api_name}"
    reason = next((r.get("message") for r in reversed(run.results) if r["status"] == "failed"), None)
    return {
        "event": "scan.completed" if not failed else "scan.failed",
        "headline": headline,
        "api_id": run.api_id,
        "api_name": api_name,
        "scan_run_id": run.id,
        "new": new[:MAX_ITEMS],
        "regressed": regressed[:MAX_ITEMS],
        "error": reason if failed else None,
    }


def queue_for_run(db: Session, run: ScanRun) -> list[int]:
    """Record a pending delivery for each channel that cares about this finished run."""
    api = db.get(Api, run.api_id)
    if api is None:
        return []
    ids: list[int] = []
    for channel in list_channels(db, run.organization_id):
        if not channel.enabled or (channel.api_ids and api.id not in channel.api_ids):
            continue
        message = build_message(channel, run, api.name)
        if message is None:
            continue
        delivery = NotificationDelivery(
            organization_id=run.organization_id, channel_id=channel.id, scan_run_id=run.id, message=message
        )
        db.add(delivery)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()  # already queued for this run
            continue
        ids.append(delivery.id)
    return ids


def deliver(db: Session, delivery_id: int, client: httpx.Client) -> NotificationDelivery | None:
    """Attempt one pending delivery. Stays `pending` after a failure until the attempts run out."""
    delivery = db.get(NotificationDelivery, delivery_id)
    if delivery is None or delivery.status != "pending":
        return delivery
    channel = db.get(NotificationChannel, delivery.channel_id)
    delivery.attempts += 1
    try:
        target = decrypt(channel.target_encrypted)
        if channel.kind == "email":
            senders.send_email(target.split(","), delivery.message)
        elif channel.kind == "slack":
            senders.send_slack(client, target, delivery.message)
        else:
            senders.send_webhook(client, target, decrypt(channel.secret_encrypted), delivery.message)
    except (senders.SendError, DecryptionError) as exc:
        delivery.error = str(exc)[:300]
        if delivery.attempts >= MAX_ATTEMPTS:
            delivery.status = "failed"
    else:
        delivery.status, delivery.error, delivery.sent_at = "sent", None, datetime.now(UTC)
    db.commit()
    return delivery


def make_client() -> httpx.Client:
    return httpx.Client(timeout=10.0, follow_redirects=False)


def dispatch(db: Session, delivery_ids: list[int]) -> None:
    """Hand deliveries to the worker, or (without one) try each once right now."""
    if not delivery_ids:
        return
    if settings.scan_executor == "celery":
        from app.worker import (
            send_notification,  # imported here so inline mode never needs the queue
        )

        for delivery_id in delivery_ids:
            send_notification.apply_async(args=[delivery_id], retry=False)
        return
    with make_client() as client:
        for delivery_id in delivery_ids:
            delivery = deliver(db, delivery_id, client)
            if delivery is not None and delivery.status == "pending":
                delivery.status = "failed"  # nothing will retry it
                db.commit()


def after_scan(db: Session, run: ScanRun) -> None:
    """Called when a scan reaches a final state. A notification problem never affects the scan."""
    try:
        dispatch(db, queue_for_run(db, run))
    except Exception:
        log.exception("Could not send notifications for scan %s", run.id)
        db.rollback()


def send_test(db: Session, channel: NotificationChannel) -> NotificationDelivery:
    message = {
        "event": "test",
        "headline": f"Test notification from channel '{channel.name}'",
        "api_name": "(test)",
        "new": [],
        "regressed": [],
        "error": None,
    }
    delivery = NotificationDelivery(organization_id=channel.organization_id, channel_id=channel.id, message=message)
    db.add(delivery)
    db.commit()
    # Sent right away (not queued) so the person clicking the button sees the outcome.
    with make_client() as client:
        result = deliver(db, delivery.id, client)
    if result.status == "pending":
        result.status = "failed"
        db.commit()
    db.refresh(result)
    return result
