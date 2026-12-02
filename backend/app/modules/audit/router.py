from typing import Annotated

from fastapi import APIRouter, Query

from app.core.db import DbSession
from app.modules.audit import service
from app.modules.audit.actions import CATEGORIES
from app.modules.audit.schemas import AuditPage
from app.modules.organizations.deps import AdminMember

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
