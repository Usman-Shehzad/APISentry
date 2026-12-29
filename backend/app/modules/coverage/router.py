from fastapi import APIRouter, HTTPException, status

from app.core.db import DbSession
from app.modules.coverage import service
from app.modules.inventory.models import Api
from app.modules.organizations.deps import OrgMember

router = APIRouter(prefix="/coverage", tags=["coverage"])


@router.get("", response_model=service.Coverage)
def get_coverage(member: OrgMember, db: DbSession, api_id: int | None = None):
    """OWASP API Security Top 10 (2023): what is checked, what was run, and what is still open."""
    if api_id is not None:
        api = db.get(Api, api_id)
        if api is None or api.organization_id != member.organization_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "API not found")
    return service.get_coverage(db, member.organization_id, api_id)
