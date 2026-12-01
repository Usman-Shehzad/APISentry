from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.inventory.models import Api, Endpoint
from app.modules.inventory.schemas import ApiCreate, ApiUpdate, EndpointCreate


class DuplicateApiError(Exception):
    """An API with the same name already exists."""


class DuplicateEndpointError(Exception):
    """The API already has this method + path."""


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


def add_endpoint(db: Session, api: Api, data: EndpointCreate) -> Endpoint:
    endpoint = Endpoint(api_id=api.id, **data.model_dump(mode="json"))
    db.add(endpoint)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateEndpointError(f"{data.method} {data.path}") from exc
    db.refresh(endpoint)
    return endpoint


def list_endpoints(db: Session, api: Api) -> list[Endpoint]:
    return list(
        db.scalars(
            select(Endpoint).where(Endpoint.api_id == api.id).order_by(Endpoint.path, Endpoint.method)
        )
    )


def get_endpoint(db: Session, api: Api, endpoint_id: int) -> Endpoint | None:
    return db.scalar(select(Endpoint).where(Endpoint.id == endpoint_id, Endpoint.api_id == api.id))


def delete_endpoint(db: Session, endpoint: Endpoint) -> None:
    db.delete(endpoint)
    db.commit()


class NotAuthorizedError(Exception):
    """The API has not been flagged as authorized for security testing."""


def require_authorized(api: Api) -> Api:
    """Guard every scan/test entry point must call before sending traffic to an API."""
    if not api.authorized:
        raise NotAuthorizedError(api.name)
    return api
