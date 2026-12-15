import re

from fastapi import APIRouter, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.organizations.deps import AnalystMember, OrgMember
from app.modules.reports import service
from app.modules.reports.schemas import ReportCreate, ReportRead

router = APIRouter(prefix="/reports", tags=["reports"])

# The report embeds captured responses; it is served as a download-only document that cannot run script.
_HEADERS = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}


def _filename(title: str, ext: str) -> str:
    return (re.sub(r"[^A-Za-z0-9._-]+", "-", title).strip("-") or "report") + f".{ext}"


def _get(db, member, report_id: int):
    report = service.get_report(db, member.organization_id, report_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    return report


@router.post("", response_model=ReportRead, status_code=status.HTTP_201_CREATED)
def create_report(data: ReportCreate, member: AnalystMember, db: DbSession):
    try:
        report = service.generate(db, member.organization_id, member.user_id, data)
    except service.ScopeError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    audit.record(db, member.organization_id, member.user_id, Action.REPORT_GENERATED, target_type="report",
                 target_id=report.id, target_label=report.title, details={"scope": report.scope_label})  # fmt: skip
    return report


@router.get("", response_model=list[ReportRead])
def list_reports(member: OrgMember, db: DbSession):
    return service.list_reports(db, member.organization_id)


@router.get("/{report_id}", response_model=ReportRead)
def get_report(report_id: int, member: OrgMember, db: DbSession):
    return _get(db, member, report_id)


@router.get("/{report_id}/html")
def download_html(report_id: int, member: OrgMember, db: DbSession):
    report = _get(db, member, report_id)
    return Response(
        report.html, media_type="text/html; charset=utf-8",
        headers={**_HEADERS, "Content-Disposition": f'attachment; filename="{_filename(report.title, "html")}"'},
    )  # fmt: skip


@router.get("/{report_id}/pdf")
def download_pdf(report_id: int, member: OrgMember, db: DbSession):
    report = _get(db, member, report_id)
    try:
        pdf = service.to_pdf(report.html)
    except service.PdfUnavailableError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "PDF export is not available on this server; download the HTML instead"
        ) from None
    return Response(
        pdf, media_type="application/pdf",
        headers={**_HEADERS, "Content-Disposition": f'attachment; filename="{_filename(report.title, "pdf")}"'},
    )  # fmt: skip


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(report_id: int, member: AnalystMember, db: DbSession):
    report = _get(db, member, report_id)
    title = report.title
    db.delete(report)
    db.commit()
    audit.record(db, member.organization_id, member.user_id, Action.REPORT_DELETED, target_type="report",
                 target_id=report_id, target_label=title)  # fmt: skip
    return Response(status_code=status.HTTP_204_NO_CONTENT)
