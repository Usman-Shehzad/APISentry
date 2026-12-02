import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.accounts.models import User
from app.modules.accounts.security import hash_token
from app.modules.invitations.models import Invitation
from app.modules.invitations.schemas import InvitationRead
from app.modules.organizations import service as orgs
from app.modules.organizations.models import Membership, Organization
from app.modules.organizations.schemas import Role

INVITATION_TTL = timedelta(days=7)


class InvalidInvitationError(Exception):
    """Unknown, expired, revoked or already-used token. Deliberately one error for all of them."""


class WrongAccountError(Exception):
    """The signed-in user's email does not match the invited address."""


class AlreadyMemberError(Exception):
    pass


class NotFoundError(Exception):
    pass


class ForbiddenError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


def _pending_filter(now: datetime):
    return (Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None), Invitation.expires_at > now)


def create_invitation(
    db: Session, actor: Membership, email: str, role: Role
) -> tuple[Invitation, str]:
    """Create an invitation; any earlier pending one for the same email is revoked (re-invite)."""
    if role == Role.owner and Role(actor.role) != Role.owner:
        raise ForbiddenError  # only owners can mint owners
    already = db.scalar(
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == actor.organization_id, User.email == email)
    )
    if already:
        raise AlreadyMemberError

    now = _now()
    for old in db.scalars(
        select(Invitation).where(
            Invitation.organization_id == actor.organization_id, Invitation.email == email, *_pending_filter(now)
        )
    ):
        old.revoked_at = now

    token = secrets.token_urlsafe(32)
    inv = Invitation(
        organization_id=actor.organization_id,
        email=email,
        role=role.value,
        token_hash=hash_token(token),
        invited_by_user_id=actor.user_id,
        expires_at=now + INVITATION_TTL,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return inv, token


def to_read(db: Session, inv: Invitation) -> InvitationRead:
    inviter = db.get(User, inv.invited_by_user_id) if inv.invited_by_user_id else None
    return InvitationRead(
        id=inv.id,
        email=inv.email,
        role=Role(inv.role),
        invited_by=inviter.email if inviter else None,
        expires_at=inv.expires_at,
        created_at=inv.created_at,
    )


def list_pending(db: Session, org_id: int) -> list[InvitationRead]:
    rows = db.scalars(
        select(Invitation)
        .where(Invitation.organization_id == org_id, *_pending_filter(_now()))
        .order_by(Invitation.id.desc())
    )
    return [to_read(db, i) for i in rows]


def revoke(db: Session, actor: Membership, invitation_id: int) -> Invitation:
    inv = db.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.organization_id == actor.organization_id,
            *_pending_filter(_now()),
        )
    )
    if inv is None:
        raise NotFoundError
    if Role(inv.role) == Role.owner and Role(actor.role) != Role.owner:
        raise ForbiddenError
    inv.revoked_at = _now()
    db.commit()
    return inv


def _lookup(db: Session, token: str) -> Invitation:
    inv = db.scalar(
        select(Invitation).where(Invitation.token_hash == hash_token(token), *_pending_filter(_now()))
    )
    if inv is None:
        raise InvalidInvitationError
    return inv


def preview(db: Session, user: User, token: str) -> tuple[Invitation, Organization]:
    inv = _lookup(db, token)
    # Only the invited person may see which organization it is.
    if inv.email != user.email:
        raise WrongAccountError
    return inv, db.get(Organization, inv.organization_id)


def accept(db: Session, user: User, token: str) -> Organization:
    inv, org = preview(db, user, token)
    if orgs.get_membership(db, inv.organization_id, user.id) is None:
        db.add(Membership(organization_id=inv.organization_id, user_id=user.id, role=inv.role))
    inv.accepted_at = _now()
    db.commit()
    return org
