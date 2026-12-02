import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.inventory.models import Api, Endpoint
from app.modules.openapi.models import ApiSpec
from app.modules.openapi.parser import ParsedSpec
from app.modules.openapi.schemas import ImportResult, SpecRead


def get_spec(db: Session, api: Api) -> ApiSpec | None:
    return db.scalar(select(ApiSpec).where(ApiSpec.api_id == api.id))


def import_spec(db: Session, api: Api, parsed: ParsedSpec, source: str) -> ImportResult:
    """Store the spec and reconcile the API's endpoint inventory with it, in one transaction."""
    existing = {
        (e.method, e.path): e
        for e in db.scalars(select(Endpoint).where(Endpoint.api_id == api.id))
    }

    created = updated = 0
    seen: set[tuple[str, str]] = set()
    for op in parsed.operations:
        key = (op.method, op.path)
        seen.add(key)
        endpoint = existing.get(key)
        if endpoint is None:
            db.add(
                Endpoint(
                    api_id=api.id,
                    path=op.path,
                    method=op.method,
                    auth_required=op.auth_required,
                    source="openapi",
                    spec_status="documented",
                )
            )
            created += 1
        else:
            endpoint.auth_required = op.auth_required
            endpoint.source = "openapi"
            endpoint.spec_status = "documented"
            updated += 1

    # Inventory entries the spec no longer describes stay, but are flagged as undocumented.
    marked_undocumented = 0
    for key, endpoint in existing.items():
        if key not in seen and endpoint.spec_status != "undocumented":
            endpoint.spec_status = "undocumented"
            marked_undocumented += 1

    spec = get_spec(db, api) or ApiSpec(api_id=api.id)
    spec.title = parsed.title[:300]
    spec.version = parsed.version[:100]
    spec.spec_version = parsed.spec_version[:20]
    spec.source = source
    spec.content = json.dumps(parsed.document, separators=(",", ":"), default=str)
    db.add(spec)
    db.commit()
    db.refresh(spec)

    return ImportResult(
        spec=SpecRead.model_validate(spec),
        servers=parsed.servers,
        security_schemes=parsed.security_schemes,
        created=created,
        updated=updated,
        marked_undocumented=marked_undocumented,
        skipped=parsed.skipped,
    )
