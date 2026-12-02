from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.core.db import DbSession
from app.modules.analyzer import service as analyzer
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory.deps import ApiDep, AuthorizedApiDep
from app.modules.openapi import service
from app.modules.openapi.fetch import (
    MAX_SPEC_BYTES,
    SpecFetchError,
    fetch_spec,
    get_http_client,
)
from app.modules.openapi.parser import SpecError, parse_spec
from app.modules.openapi.schemas import ImportResult, SpecRead, UrlImportRequest
from app.modules.organizations.deps import AnalystMember

HttpClient = Annotated[httpx.Client, Depends(get_http_client)]
_FETCH_STATUS = {
    "forbidden": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "upstream": status.HTTP_502_BAD_GATEWAY,
}

router = APIRouter(prefix="/apis/{api_id}/spec", tags=["openapi"])


def _audit_import(db, member, api, source: str, result: ImportResult) -> None:
    audit.record(db, member.organization_id, member.user_id, Action.SPEC_IMPORTED, target_type="api", target_id=api.id,
                 target_label=api.name, details={
            "source": source, "created": result.created, "updated": result.updated,
            "findings": result.analysis.findings if result.analysis else None,
        })


@router.post("/upload", response_model=ImportResult)
def import_spec_file(api: ApiDep, member: AnalystMember, db: DbSession, file: UploadFile):
    # Sync route: parsing + DB work run in the threadpool, not on the event loop.
    raw = file.file.read(MAX_SPEC_BYTES + 1)
    if len(raw) > MAX_SPEC_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Specification exceeds 5 MB")
    try:
        parsed = parse_spec(raw)
    except SpecError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    result = service.import_spec(db, api, parsed, source="upload")
    result.analysis = analyzer.analyze_after_import(db, api)
    _audit_import(db, member, api, "upload", result)
    return result


@router.post("/url", response_model=ImportResult)
def import_spec_url(
    data: UrlImportRequest, api: AuthorizedApiDep, member: AnalystMember, db: DbSession, client: HttpClient
):
    """Fetch the spec from the API itself. Requires authorization and a same-origin URL."""
    try:
        raw = fetch_spec(client, data.url.strip(), api.base_url)
        parsed = parse_spec(raw)
    except SpecFetchError as exc:
        raise HTTPException(_FETCH_STATUS[exc.kind], str(exc)) from exc
    except SpecError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    result = service.import_spec(db, api, parsed, source="url")
    result.analysis = analyzer.analyze_after_import(db, api)
    _audit_import(db, member, api, "url", result)
    return result


@router.get("", response_model=SpecRead)
def get_spec(api: ApiDep, db: DbSession):
    spec = service.get_spec(db, api)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No specification imported for this API")
    return spec
