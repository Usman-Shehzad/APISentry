from fastapi import APIRouter

from app.core.db import DbSession
from app.modules.inventory.deps import ApiDep
from app.modules.organizations.deps import OrgMember
from app.modules.surface import service

router = APIRouter(prefix="/apis/{api_id}/surface", tags=["surface"])


@router.get("", response_model=service.Surface)
def get_surface(api: ApiDep, _member: OrgMember, db: DbSession):
    """Attack-surface map: endpoints grouped by resource with auth, role, documentation and open findings."""
    return service.get_surface(db, api)
