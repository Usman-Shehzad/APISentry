from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.findings.models import Finding
from app.modules.inventory.models import Api, Endpoint

SEVERITY_ORDER = ("critical", "high", "medium", "low", "info")
UNRESOLVED = ("open", "confirmed")


class SurfaceEndpoint(BaseModel):
    id: int
    method: str
    path: str
    auth_required: bool | None
    min_role: str | None
    documented: bool
    open_findings: int
    worst_severity: str | None


class SurfaceGroup(BaseModel):
    name: str  # first path segment, "/" for root-level paths
    endpoints: list[SurfaceEndpoint]
    open_findings: int
    worst_severity: str | None


class Surface(BaseModel):
    total_endpoints: int
    unauthenticated: int  # auth_required is False
    auth_unknown: int
    undocumented: int
    with_findings: int
    groups: list[SurfaceGroup]


def group_name(path: str) -> str:
    first = next((p for p in path.split("/") if p), "")
    return first if first and not first.startswith("{") else "/"


def worst(severities: list[str]) -> str | None:
    return min(severities, key=SEVERITY_ORDER.index, default=None)


def get_surface(db: Session, api: Api) -> Surface:
    by_endpoint: dict[int, list[str]] = {}
    for endpoint_id, severity in db.execute(
        select(Finding.endpoint_id, Finding.severity).where(
            Finding.api_id == api.id, Finding.endpoint_id.is_not(None), Finding.status.in_(UNRESOLVED)
        )
    ):
        by_endpoint.setdefault(endpoint_id, []).append(severity)

    endpoints = db.scalars(select(Endpoint).where(Endpoint.api_id == api.id).order_by(Endpoint.path, Endpoint.method)).all()
    groups: dict[str, list[SurfaceEndpoint]] = {}
    for e in endpoints:
        sevs = by_endpoint.get(e.id, [])
        groups.setdefault(group_name(e.path), []).append(
            SurfaceEndpoint(
                id=e.id, method=e.method, path=e.path, auth_required=e.auth_required, min_role=e.min_role,
                documented=e.spec_status == "documented", open_findings=len(sevs), worst_severity=worst(sevs),
            )
        )
    out = [
        SurfaceGroup(
            name=name, endpoints=eps, open_findings=sum(e.open_findings for e in eps),
            worst_severity=worst([e.worst_severity for e in eps if e.worst_severity]),
        )
        for name, eps in sorted(groups.items(), key=lambda kv: (kv[0] == "/", kv[0]))
    ]
    flat = [e for g in out for e in g.endpoints]
    return Surface(
        total_endpoints=len(flat),
        unauthenticated=sum(e.auth_required is False for e in flat),
        auth_unknown=sum(e.auth_required is None for e in flat),
        undocumented=sum(not e.documented for e in flat),
        with_findings=sum(e.open_findings > 0 for e in flat),
        groups=out,
    )
