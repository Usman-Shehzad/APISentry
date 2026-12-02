import logging

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.accounts.models import User
from app.modules.audit.models import AuditLog

log = logging.getLogger("apisentry.audit")

# Details are shown to admins in the UI. Never put secrets, tokens or request bodies in them.
_MAX_LABEL = 300


def record(
    db: Session,
    org_id: int,
    actor_user_id: int | None,
    action: str,
    *,
    target_type: str | None = None,
    target_id: int | None = None,
    target_label: str | None = None,
    details: dict | None = None,
) -> None:
    """Append an audit entry. Call after the action succeeded.

    An audit failure is logged but never breaks the user's action (the entry is written in its own
    commit right after the action's commit).
    """
    try:
        actor = db.get(User, actor_user_id) if actor_user_id else None
        db.add(
            AuditLog(
                organization_id=org_id,
                actor_user_id=actor_user_id,
                actor_email=actor.email if actor else None,
                action=action,
                target_type=target_type,
                target_id=target_id,
                target_label=target_label[:_MAX_LABEL] if target_label else None,
                details=details or None,
            )
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        log.exception("Could not write audit entry %s", action)


def list_entries(
    db: Session, org_id: int, *, category: str | None, limit: int, offset: int
) -> tuple[list[AuditLog], int]:
    stmt = select(AuditLog).where(AuditLog.organization_id == org_id)
    if category:
        stmt = stmt.where(AuditLog.action.startswith(f"{category}."))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return list(rows), total
