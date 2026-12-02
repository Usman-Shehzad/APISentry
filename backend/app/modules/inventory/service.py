from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.inventory.models import Api, Endpoint
from app.modules.inventory.schemas import (
    ApiCreate,
    ApiUpdate,
    EndpointCreate,
    InventorySummary,
)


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


def _stamp_authorization(api: Api, authorized: bool, actor_user_id: int) -> None:
    """Record who granted authorization (and when); clear it when revoked."""
    api.authorized = authorized
    api.authorized_by_user_id = actor_user_id if authorized else None
    api.authorized_at = datetime.now(UTC) if authorized else None


def create_api(db: Session, org_id: int, actor_user_id: int, data: ApiCreate) -> Api:
    api = Api(organization_id=org_id, **data.model_dump(mode="json", exclude={"authorized"}))
    if data.authorized:
        _stamp_authorization(api, True, actor_user_id)
    db.add(api)
    return _commit(db, api)


def list_apis(db: Session, org_id: int) -> list[Api]:
    return list(db.scalars(select(Api).where(Api.organization_id == org_id).order_by(Api.id)))


def get_api(db: Session, org_id: int, api_id: int) -> Api | None:
    """Only returns the API if it belongs to `org_id`: this is the tenant boundary."""
    return db.scalar(select(Api).where(Api.id == api_id, Api.organization_id == org_id))


def update_api(db: Session, api: Api, data: ApiUpdate, actor_user_id: int) -> Api:
    changes = data.model_dump(mode="json", exclude_unset=True)
    # Required columns ignore explicit nulls; `notes` may be cleared.
    for field, value in changes.items():
        if value is None and field != "notes":
            continue
        if field == "authorized":
            if value != api.authorized:
                _stamp_authorization(api, value, actor_user_id)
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


def get_summary(db: Session, org_id: int) -> InventorySummary:
    # COUNT(*) FILTER avoids SUM(boolean), which SQLAlchemy would coerce back to a bool.
    total_apis, authorized_apis = db.execute(
        select(func.count(), func.count().filter(Api.authorized.is_(True)))
        .select_from(Api)
        .where(Api.organization_id == org_id)
    ).one()
    total, no_auth, unknown, undocumented = db.execute(
        select(
            func.count(),
            func.count().filter(Endpoint.auth_required.is_(False)),
            func.count().filter(Endpoint.auth_required.is_(None)),
            func.count().filter(Endpoint.spec_status == "undocumented"),
        )
        .select_from(Endpoint)
        .join(Api, Api.id == Endpoint.api_id)
        .where(Api.organization_id == org_id)
    ).one()
    by_method = dict(
        db.execute(
            select(Endpoint.method, func.count())
            .join(Api, Api.id == Endpoint.api_id)
            .where(Api.organization_id == org_id)
            .group_by(Endpoint.method)
            .order_by(Endpoint.method)
        ).all()
    )
    return InventorySummary(
        total_apis=total_apis,
        authorized_apis=authorized_apis,
        total_endpoints=total,
        unauthenticated_endpoints=no_auth,
        unknown_auth_endpoints=unknown,
        undocumented_endpoints=undocumented,
        endpoints_by_method=by_method,
    )
