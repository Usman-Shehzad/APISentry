from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.findings.models import Finding
from app.modules.inventory.models import Api
from app.modules.reports.builder import OWASP_NAMES
from app.modules.scans.models import ScanRun

# Which scan modules look for each OWASP API Security Top 10 (2023) category. Empty = no automated check yet.
COVERED_BY: dict[str, tuple[str, ...]] = {
    "API1": ("bola",),
    "API2": ("auth",),
    "API3": ("exposure", "spec"),
    "API4": ("ratelimit", "spec"),
    "API5": ("authz",),
    "API6": (),
    "API7": (),
    "API8": ("spec", "fuzz"),
    "API9": ("spec",),
    "API10": (),
}
UNRESOLVED = ("open", "confirmed")
SEVERITIES = ("critical", "high", "medium", "low", "info")


class CategoryCoverage(BaseModel):
    key: str
    name: str
    modules: list[str]  # scan modules that can find this category
    modules_run: list[str]  # of those, the ones that completed OK at least once in scope
    apis_tested: int
    unresolved: dict[str, int]
    unresolved_total: int
    state: str  # findings | clear | untested | not_covered


class Coverage(BaseModel):
    apis_in_scope: int
    categories: list[CategoryCoverage]


def state_of(modules: tuple[str, ...], apis_tested: int, unresolved_total: int) -> str:
    if unresolved_total:
        return "findings"  # findings win even for categories with no module (e.g. found by the JWT lab)
    if not modules:
        return "not_covered"
    return "clear" if apis_tested else "untested"


def get_coverage(db: Session, org_id: int, api_id: int | None = None) -> Coverage:
    """Caller verifies `api_id` belongs to the organization."""
    api_filter = [Api.organization_id == org_id] + ([Api.id == api_id] if api_id else [])
    api_ids = list(db.scalars(select(Api.id).where(*api_filter)))

    ok_modules: dict[int, set[str]] = {i: set() for i in api_ids}  # api -> modules that finished OK
    for run_api, results in db.execute(
        select(ScanRun.api_id, ScanRun.results).where(ScanRun.organization_id == org_id, ScanRun.api_id.in_(api_ids))
    ):
        ok_modules[run_api].update(r["module"] for r in results or [] if r.get("status") == "ok")

    rows = db.execute(
        select(Finding.owasp_category, Finding.severity, func.count())
        .where(Finding.organization_id == org_id, Finding.api_id.in_(api_ids), Finding.status.in_(UNRESOLVED))
        .group_by(Finding.owasp_category, Finding.severity)
    ).all()
    counts: dict[str, dict[str, int]] = {}
    for category, severity, n in rows:
        key = (category or "").split(":")[0]
        counts.setdefault(key, {})[severity] = counts.get(key, {}).get(severity, 0) + n

    out = []
    for key, modules in COVERED_BY.items():
        by_sev = {s: counts.get(key, {}).get(s, 0) for s in SEVERITIES}
        total = sum(by_sev.values())
        tested = sum(1 for mods in ok_modules.values() if mods & set(modules))
        out.append(
            CategoryCoverage(
                key=key, name=OWASP_NAMES[key], modules=list(modules),
                modules_run=sorted({m for mods in ok_modules.values() for m in mods & set(modules)}),
                apis_tested=tested, unresolved=by_sev, unresolved_total=total, state=state_of(modules, tested, total),
            )
        )  # fmt: skip
    return Coverage(apis_in_scope=len(api_ids), categories=out)
