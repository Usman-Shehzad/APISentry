from fastapi import APIRouter, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory import service
from app.modules.inventory.deps import ApiDep
from app.modules.inventory.schemas import EndpointCreate, EndpointRead
from app.modules.organizations.deps import AnalystMember

router = APIRouter(prefix="/apis/{api_id}/endpoints", tags=["endpoints"])


@router.post("", response_model=EndpointRead, status_code=status.HTTP_201_CREATED)
def add_endpoint(data: EndpointCreate, api: ApiDep, member: AnalystMember, db: DbSession):
    try:
        endpoint = service.add_endpoint(db, api, data)
    except service.DuplicateEndpointError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Endpoint already exists for this API") from None
    audit.record(db, member.organization_id, member.user_id, Action.ENDPOINT_CREATED, target_type="endpoint",
                 target_id=endpoint.id, target_label=f"{endpoint.method} {endpoint.path}", details={"api": api.name})
    return endpoint


@router.get("", response_model=list[EndpointRead])
def list_endpoints(api: ApiDep, db: DbSession):
    return service.list_endpoints(db, api)


@router.delete("/{endpoint_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_endpoint(endpoint_id: int, api: ApiDep, member: AnalystMember, db: DbSession):
    endpoint = service.get_endpoint(db, api, endpoint_id)
    if endpoint is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Endpoint not found")
    label = f"{endpoint.method} {endpoint.path}"
    service.delete_endpoint(db, endpoint)
    audit.record(db, member.organization_id, member.user_id, Action.ENDPOINT_DELETED, target_type="endpoint",
                 target_id=endpoint_id, target_label=label, details={"api": api.name})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
