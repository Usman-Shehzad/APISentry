from typing import Annotated

from fastapi import APIRouter, Query

from app.core.db import DbSession
from app.modules.audit import service
from app.modules.audit.actions import CATEGORIES
from app.modules.audit.schemas import ActivitySummary, AuditPage
from app.modules.organizations.deps import AdminMember, OrgMember

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=AuditPage)
def list_audit_log(
    member: AdminMember,
    db: DbSession,
    category: Annotated[str | None, Query(pattern=f"^({'|'.join(CATEGORIES)})$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Who did what in this organization, newest first. Admins and owners only."""
    items, total = service.list_entries(
        db, member.organization_id, category=category, limit=limit, offset=offset
    )
    return AuditPage(items=items, total=total)


# "mine" is the signed-in user's own trail: any member may read it (it only ever contains their own actions).
@router.get("/mine", response_model=AuditPage)
def my_activity(
    member: OrgMember,
    db: DbSession,
    category: Annotated[str | None, Query(pattern=f"^({'|'.join(CATEGORIES)})$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = service.list_user_entries(
        db, member.organization_id, member.user_id, category=category, limit=limit, offset=offset
    )
    return AuditPage(items=items, total=total)


@router.get("/mine/summary", response_model=ActivitySummary)
def my_activity_summary(
    member: OrgMember, db: DbSession, days: Annotated[int, Query(ge=7, le=90)] = 30
):
    return service.user_activity_summary(db, member.organization_id, member.user_id, days)
