"""Startup bootstrap: make sure the configured platform administrator exists."""

import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.accounts import service
from app.modules.accounts.models import User

log = logging.getLogger("apisentry.bootstrap")


def ensure_superadmin(db: Session) -> User | None:
    """Create the superadmin from settings if missing. Idempotent; never touches an existing password."""
    email = service.normalize_email(settings.superadmin_email)
    if not email or not settings.superadmin_password:
        return None

    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = service.register(db, email, settings.superadmin_password, settings.superadmin_name)
        log.info("Created superadmin %s", email)
    if not user.is_superadmin or not user.is_active:
        user.is_superadmin = True
        user.is_active = True
        db.commit()
    return user


def run_on_startup() -> None:
    from app.core.db import SessionLocal

    try:
        with SessionLocal() as db:
            ensure_superadmin(db)
    except SQLAlchemyError as exc:  # e.g. migrations not applied yet, or the database is down
        reason = str(getattr(exc, "orig", exc)).splitlines()[0]
        log.warning("Skipped superadmin bootstrap: %s. Is the database running and migrated (alembic upgrade head)?", reason)
