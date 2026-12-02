from fastapi import APIRouter, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.inventory import service as inventory
from app.modules.inventory.deps import ApiDep
from app.modules.inventory.schemas import (
    ApiCreate,
    ApiRead,
    ApiUpdate,
    InventorySummary,
)

router = APIRouter(prefix="/apis", tags=["apis"])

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


# Declared before "/{api_id}" so "summary" is not parsed as an id.
@router.get("/summary", response_model=InventorySummary)
def inventory_summary(db: DbSession):
    return inventory.get_summary(db)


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
