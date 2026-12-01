from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.inventory import service as inventory
from app.modules.inventory.models import Api
from app.modules.inventory.schemas import ApiCreate, ApiRead, ApiUpdate

router = APIRouter(prefix="/apis", tags=["apis"])

DbSession = Annotated[Session, Depends(get_db)]


def get_api_or_404(api_id: int, db: DbSession) -> Api:
    api = inventory.get_api(db, api_id)
    if api is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API not found")
    return api


ApiDep = Annotated[Api, Depends(get_api_or_404)]

_DUPLICATE = HTTPException(status.HTTP_409_CONFLICT, "An API with this name already exists")


@router.post("", response_model=ApiRead, status_code=status.HTTP_201_CREATED)
def register_api(data: ApiCreate, db: DbSession):
    try:
        return inventory.create_api(db, data)
    except inventory.DuplicateApiError:
        raise _DUPLICATE from None


@router.get("", response_model=list[ApiRead])
def list_apis(db: DbSession):
    return inventory.list_apis(db)


@router.get("/{api_id}", response_model=ApiRead)
def get_api(api: ApiDep):
    return api


@router.patch("/{api_id}", response_model=ApiRead)
def update_api(data: ApiUpdate, api: ApiDep, db: DbSession):
    try:
        return inventory.update_api(db, api, data)
    except inventory.DuplicateApiError:
        raise _DUPLICATE from None


@router.delete("/{api_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_api(api: ApiDep, db: DbSession):
    inventory.delete_api(db, api)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
