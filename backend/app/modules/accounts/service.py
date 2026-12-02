from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.accounts import security
from app.modules.accounts.models import RefreshToken, User
from app.modules.organizations import service as organizations


class EmailTakenError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class AccountLockedError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def register(db: Session, email: str, password: str, full_name: str | None) -> User:
    user = User(
        email=normalize_email(email),
        password_hash=security.hash_password(password),
        full_name=full_name.strip() if full_name else None,
    )
    db.add(user)
    try:
        db.flush()  # surfaces a duplicate email before anything else is created
        # Every account starts with its own workspace, created in the same transaction.
        name = user.full_name or user.email.split("@")[0]
        organizations.create_org(db, user, f"{name}'s workspace", commit=False)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise EmailTakenError(email) from exc
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    now = _now()

    if user is not None and user.locked_until and user.locked_until > now:
        raise AccountLockedError

    ok = security.verify_password(password, user.password_hash if user else None)
    if user is None or not ok or not user.is_active:
        if user is not None and not ok:
            user.failed_logins += 1
            if user.failed_logins >= settings.max_failed_logins:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
                user.failed_logins = 0
            db.commit()
        raise InvalidCredentialsError

    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    db.commit()
    return user


def issue_refresh_token(db: Session, user: User) -> str:
    token, token_hash = security.new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=_now() + timedelta(days=settings.refresh_token_days),
        )
    )
    db.commit()
    return token


def _revoke_all(db: Session, user_id: int) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def rotate_refresh_token(db: Session, token: str) -> tuple[User, str]:
    """Exchange a valid refresh token for a new one. Reuse of a revoked token revokes the session."""
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(token)))
    if row is None:
        raise InvalidRefreshTokenError

    if row.revoked_at is not None:
        # Someone is replaying an old token: assume theft and end every session for this user.
        _revoke_all(db, row.user_id)
        db.commit()
        raise InvalidRefreshTokenError

    user = db.get(User, row.user_id)
    if row.expires_at <= _now() or user is None or not user.is_active:
        raise InvalidRefreshTokenError

    row.revoked_at = _now()
    new_token = issue_refresh_token(db, user)  # commits both changes together
    return user, new_token


def revoke_refresh_token(db: Session, token: str) -> None:
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(token)))
    if row is not None and row.revoked_at is None:
        row.revoked_at = _now()
        db.commit()


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not security.verify_password(current, user.password_hash):
        raise InvalidCredentialsError
    user.password_hash = security.hash_password(new)
    _revoke_all(db, user.id)  # sign out everywhere else
    db.commit()
