from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.findings.models import Finding
from app.modules.inventory import service as inventory
from app.modules.inventory.models import Api
from app.modules.reports import builder
from app.modules.reports.models import Report
from app.modules.reports.schemas import ReportCreate
from app.modules.scans import service as scans

MAX_FINDINGS = 500  # keeps a report a readable size


class ScopeError(Exception):
    """The API or scan run is not in this organization."""


def generate(db: Session, org_id: int, user_id: int | None, data: ReportCreate) -> Report:
    api: Api | None = None
    if data.api_id is not None:
        api = inventory.get_api(db, org_id, data.api_id)
        if api is None:
            raise ScopeError("API not found")
    changes = None
    if data.scan_run_id is not None:
        if api is None:
            raise ScopeError("Choose an API to report on a specific scan")
        run = scans.get_run(db, api, data.scan_run_id)
        if run is None:
            raise ScopeError("Scan run not found")
        changes = run.changes

    query = select(Finding).where(Finding.organization_id == org_id).options(selectinload(Finding.evidence))
    if api is not None:
        query = query.where(Finding.api_id == api.id)
    if data.since is not None:
        query = query.where(Finding.last_seen_at >= data.since)
    rows = db.scalars(query.order_by(Finding.id).limit(MAX_FINDINGS)).all()

    names = {a.id: a.name for a in db.scalars(select(Api).where(Api.organization_id == org_id))}
    views = [builder.finding_view(f, names.get(f.api_id, "")) for f in rows]
    unresolved = [v for v in views if v["status"] in ("open", "confirmed")]
    resolved = [v for v in views if v["status"] == "fixed"] if data.include_resolved else []

    scope_label = api.name if api else "All APIs"
    title = data.title or f"Security report: {scope_label}"
    html, summary = builder.render(
        title=title, scope_label=scope_label, findings=unresolved, resolved=resolved, changes=changes, since=data.since,
    )  # fmt: skip
    report = Report(
        organization_id=org_id,
        api_id=api.id if api else None,
        scan_run_id=data.scan_run_id,
        title=title,
        scope_label=scope_label,
        summary=summary,
        html=html,
        generated_by_user_id=user_id,
        created_at=datetime.now(UTC),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def list_reports(db: Session, org_id: int) -> list[Report]:
    return list(db.scalars(select(Report).where(Report.organization_id == org_id).order_by(Report.id.desc()).limit(100)))


def get_report(db: Session, org_id: int, report_id: int) -> Report | None:
    return db.scalar(select(Report).where(Report.id == report_id, Report.organization_id == org_id))


class PdfUnavailableError(Exception):
    pass


def to_pdf(html: str) -> bytes:
    try:
        from weasyprint import (
            HTML,  # heavy import and needs system libraries: only when a PDF is asked for
        )

        return HTML(string=html).write_pdf()
    except (ImportError, OSError) as exc:
        raise PdfUnavailableError(str(exc)) from exc
