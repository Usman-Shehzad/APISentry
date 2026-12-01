from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.inventory.models import Api
from app.modules.inventory.schemas import ApiCreate, ApiUpdate


class DuplicateApiError(Exception):
    """An API with the same name already exists."""


def _commit(db: Session, api: Api) -> Api:
    # The unique constraint on Api.name is the source of truth; catching it avoids
    # a check-then-insert race.
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateApiError(api.name) from exc
    db.refresh(api)
    return api


def create_api(db: Session, data: ApiCreate) -> Api:
    api = Api(**data.model_dump(mode="json"))
    db.add(api)
    return _commit(db, api)


def list_apis(db: Session) -> list[Api]:
    return list(db.scalars(select(Api).order_by(Api.id)))


def get_api(db: Session, api_id: int) -> Api | None:
    return db.get(Api, api_id)


def update_api(db: Session, api: Api, data: ApiUpdate) -> Api:
    changes = data.model_dump(mode="json", exclude_unset=True)
    # name/base_url/environment/auth_type/authorized are NOT NULL: ignore explicit nulls.
    for field, value in changes.items():
        if value is None and field != "notes":
            continue
        setattr(api, field, value)
    return _commit(db, api)


def delete_api(db: Session, api: Api) -> None:
    db.delete(api)
    db.commit()
