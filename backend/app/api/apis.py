from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.schemas.api import ApiCreate, ApiRead
from app.services import inventory

router = APIRouter(prefix="/apis", tags=["apis"])


@router.post("", response_model=ApiRead, status_code=status.HTTP_201_CREATED)
def register_api(data: ApiCreate, db: Session = Depends(get_db)):
    try:
        return inventory.create_api(db, data)
    except inventory.DuplicateApiError:
        raise HTTPException(status.HTTP_409_CONFLICT, "An API with this name already exists")


@router.get("", response_model=list[ApiRead])
def list_apis(db: Session = Depends(get_db)):
    return inventory.list_apis(db)


@router.get("/{api_id}", response_model=ApiRead)
def get_api(api_id: int, db: Session = Depends(get_db)):
    api = inventory.get_api(db, api_id)
    if api is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API not found")
    return api
