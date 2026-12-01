from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.inventory import service
from app.modules.inventory.models import Api

DbSession = Annotated[Session, Depends(get_db)]


def get_api_or_404(api_id: int, db: DbSession) -> Api:
    api = service.get_api(db, api_id)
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
