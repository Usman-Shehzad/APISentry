from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.core.db import DbSession
from app.modules.inventory import service
from app.modules.inventory.models import Api
from app.modules.organizations.deps import OrgMember


def get_api_or_404(api_id: int, db: DbSession, member: OrgMember) -> Api:
    """The API in the caller's organization; another organization's API is simply "not found"."""
    api = service.get_api(db, member.organization_id, api_id)
    if api is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API not found")
    return api


ApiDep = Annotated[Api, Depends(get_api_or_404)]


def get_authorized_api(api: ApiDep) -> Api:
    """Use on any route that sends test traffic to an API."""
    try:
        return service.require_authorized(api)
    except service.NotAuthorizedError:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "API is not marked as authorized for security testing",
        ) from None


AuthorizedApiDep = Annotated[Api, Depends(get_authorized_api)]
