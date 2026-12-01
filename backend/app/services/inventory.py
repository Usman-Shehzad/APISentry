from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.api import Api
from app.schemas.api import ApiCreate


class DuplicateApiError(Exception):
    pass


def create_api(db: Session, data: ApiCreate) -> Api:
    if db.scalar(select(Api).where(Api.name == data.name)):
        raise DuplicateApiError(data.name)
    api = Api(**data.model_dump(mode="json"))
    db.add(api)
    db.commit()
    db.refresh(api)
    return api


def list_apis(db: Session) -> list[Api]:
    return list(db.scalars(select(Api).order_by(Api.id)))


def get_api(db: Session, api_id: int) -> Api | None:
    return db.get(Api, api_id)
