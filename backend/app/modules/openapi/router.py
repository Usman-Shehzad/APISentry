from fastapi import APIRouter, HTTPException, UploadFile, status

from app.modules.inventory.deps import ApiDep, DbSession
from app.modules.openapi import service
from app.modules.openapi.parser import SpecError, parse_spec
from app.modules.openapi.schemas import ImportResult, SpecRead

MAX_SPEC_BYTES = 5 * 1024 * 1024

router = APIRouter(prefix="/apis/{api_id}/spec", tags=["openapi"])


@router.post("/upload", response_model=ImportResult)
def import_spec_file(api: ApiDep, db: DbSession, file: UploadFile):
    # Sync route: parsing + DB work run in the threadpool, not on the event loop.
    raw = file.file.read(MAX_SPEC_BYTES + 1)
    if len(raw) > MAX_SPEC_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Specification exceeds 5 MB")
    try:
        parsed = parse_spec(raw)
    except SpecError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return service.import_spec(db, api, parsed, source="upload")


@router.get("", response_model=SpecRead)
def get_spec(api: ApiDep, db: DbSession):
    spec = service.get_spec(db, api)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No specification imported for this API")
    return spec
