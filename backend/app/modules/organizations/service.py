import re
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.accounts.models import User
from app.modules.organizations.models import Membership, Organization
from app.modules.organizations.schemas import MemberRead, Role


class NotFoundError(Exception):
    pass


class ForbiddenError(Exception):
    pass


class LastOwnerError(Exception):
    """The organization would be left without an owner."""


class LastOrganizationError(Exception):
    """The user would be left without any organization."""


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "workspace"
    return f"{base}-{secrets.token_hex(4)}"


def create_org(db: Session, owner: User, name: str, *, commit: bool = True) -> Organization:
    """Create an organization with `owner` as its first owner."""
    org = Organization(name=name.strip(), slug=_slugify(name))
    db.add(org)
    db.flush()
    db.add(Membership(organization_id=org.id, user_id=owner.id, role=Role.owner.value))
    if commit:
        db.commit()
        db.refresh(org)
    else:
        db.flush()
    return org


def add_member(db: Session, org_id: int, user_id: int, role: Role) -> Membership:
    membership = Membership(organization_id=org_id, user_id=user_id, role=role.value)
    db.add(membership)
    db.commit()
    return membership


def get_org(db: Session, org_id: int) -> Organization | None:
    return db.get(Organization, org_id)


def get_membership(db: Session, org_id: int, user_id: int) -> Membership | None:
    return db.scalar(
        select(Membership).where(Membership.organization_id == org_id, Membership.user_id == user_id)
    )


def list_user_orgs(db: Session, user: User) -> list[tuple[Organization, Role]]:
    rows = db.execute(
        select(Organization, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
        .order_by(Organization.id)
    ).all()
    return [(org, Role(role)) for org, role in rows]


def rename_org(db: Session, org: Organization, name: str) -> Organization:
    org.name = name.strip()
    db.commit()
    db.refresh(org)
    return org


def delete_org(db: Session, org: Organization, actor: User) -> None:
    others = db.scalar(
        select(func.count()).select_from(Membership).where(
            Membership.user_id == actor.id, Membership.organization_id != org.id
        )
    )
    if not others:
        raise LastOrganizationError
    db.delete(org)
    db.commit()


def list_members(db: Session, org_id: int) -> list[MemberRead]:
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == org_id)
        .order_by(Membership.id)
    ).all()
    return [
        MemberRead(
            user_id=u.id, email=u.email, full_name=u.full_name, role=Role(m.role), joined_at=m.created_at
        )
        for m, u in rows
    ]


def _owner_count(db: Session, org_id: int) -> int:
    return (
        db.scalar(
            select(func.count()).select_from(Membership).where(
                Membership.organization_id == org_id, Membership.role == Role.owner.value
            )
        )
        or 0
    )


def set_member_role(db: Session, actor: Membership, target_user_id: int, new_role: Role) -> Membership:
    """Caller must already have verified the actor is at least an admin."""
    target = get_membership(db, actor.organization_id, target_user_id)
    if target is None:
        raise NotFoundError
    actor_role, target_role = Role(actor.role), Role(target.role)

    # Only owners may create, modify or demote owners.
    if (new_role == Role.owner or target_role == Role.owner) and actor_role != Role.owner:
        raise ForbiddenError
    if target_role == Role.owner and new_role != Role.owner and _owner_count(db, actor.organization_id) <= 1:
        raise LastOwnerError

    target.role = new_role.value
    db.commit()
    return target


def remove_member(db: Session, actor: Membership, target_user_id: int) -> None:
    """Remove a member, or let a member leave (target == actor)."""
    target = get_membership(db, actor.organization_id, target_user_id)
    if target is None:
        raise NotFoundError
    actor_role, target_role = Role(actor.role), Role(target.role)

    if target_user_id != actor.user_id:
        if not actor_role.at_least(Role.admin):
            raise ForbiddenError
        if target_role == Role.owner and actor_role != Role.owner:
            raise ForbiddenError
    else:
        has_other_org = db.scalar(
            select(func.count()).select_from(Membership).where(
                Membership.user_id == actor.user_id, Membership.organization_id != actor.organization_id
            )
        )
        if not has_other_org:
            raise LastOrganizationError

    if target_role == Role.owner and _owner_count(db, actor.organization_id) <= 1:
        raise LastOwnerError

    db.delete(target)
    db.commit()
