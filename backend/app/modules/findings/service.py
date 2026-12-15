import hashlib
from datetime import UTC, datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from app.modules.findings.models import Evidence, Finding
from app.modules.findings.redaction import redact_body, redact_headers, redact_url
from app.modules.findings.schemas import (
    EvidenceDraft,
    FindingDraft,
    FindingsSummary,
    FindingStatus,
    Severity,
)
from app.modules.inventory.models import Api

_SEVERITY_RANK = case({s.value: i for i, s in enumerate(Severity)}, value=Finding.severity, else_=-1)


def make_fingerprint(draft: FindingDraft) -> str:
    key = "|".join(
        [
            draft.check_id,
            (draft.method or "").upper(),
            draft.path or "",
            draft.discriminator,
        ]
    )
    return hashlib.sha256(key.encode()).hexdigest()


def _to_evidence(finding_id: int, d: EvidenceDraft) -> Evidence:
    return Evidence(
        finding_id=finding_id,
        label=d.label,
        account_context=d.account_context,
        request_method=d.request_method,
        request_url=redact_url(d.request_url),
        request_headers=redact_headers(d.request_headers),
        request_body=redact_body(d.request_body),
        response_status=d.response_status,
        response_headers=redact_headers(d.response_headers),
        response_body=redact_body(d.response_body),
        note=d.note,
    )


def record_finding(db: Session, api: Api, draft: FindingDraft) -> tuple[Finding, bool]:
    """Insert or refresh a finding. Returns (finding, created). Does not commit.

    Re-detecting a known finding refreshes it and replaces its evidence. Analyst decisions are
    kept (`confirmed`, `false_positive`), except `fixed` which is reopened: the issue is back.
    """
    fingerprint = make_fingerprint(draft)
    finding = db.scalar(select(Finding).where(Finding.api_id == api.id, Finding.fingerprint == fingerprint))
    created = finding is None
    if finding is None:
        finding = Finding(
            organization_id=api.organization_id,
            api_id=api.id,
            fingerprint=fingerprint,
            status=FindingStatus.open.value,
        )
        db.add(finding)
    elif finding.status == FindingStatus.fixed:
        finding.status = FindingStatus.open.value
        finding.regressed_at = datetime.now(UTC)  # it was fixed and is back
        finding.regression_count += 1

    finding.endpoint_id = draft.endpoint_id
    finding.method = draft.method.upper() if draft.method else None
    finding.path = draft.path
    finding.check_id = draft.check_id
    finding.title = draft.title
    finding.description = draft.description
    finding.remediation = draft.remediation
    finding.severity = draft.severity.value
    finding.confidence = draft.confidence.value
    finding.owasp_category = draft.owasp_category
    finding.last_seen_at = datetime.now(UTC)
    db.flush()

    if draft.evidence:
        finding.evidence.clear()
        db.flush()
        finding.evidence.extend(_to_evidence(finding.id, e) for e in draft.evidence)
    return finding, created


def list_findings(
    db: Session,
    org_id: int,
    *,
    api_id: int | None = None,
    severity: Severity | None = None,
    status: FindingStatus | None = None,
    check_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Finding], int]:
    conditions = [Finding.organization_id == org_id]
    if api_id is not None:
        conditions.append(Finding.api_id == api_id)
    if severity is not None:
        conditions.append(Finding.severity == severity.value)
    if status is not None:
        conditions.append(Finding.status == status.value)
    if check_id is not None:
        conditions.append(Finding.check_id == check_id)

    total = db.scalar(select(func.count()).select_from(Finding).where(*conditions)) or 0
    items = db.scalars(
        select(Finding)
        .where(*conditions)
        .order_by(_SEVERITY_RANK.desc(), Finding.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def get_finding(db: Session, org_id: int, finding_id: int) -> Finding | None:
    """Only returns the finding if it belongs to `org_id`: this is the tenant boundary."""
    return db.scalar(
        select(Finding)
        .where(Finding.id == finding_id, Finding.organization_id == org_id)
        .options(selectinload(Finding.evidence))
    )


def set_status(db: Session, finding: Finding, status: FindingStatus) -> Finding:
    finding.status = status.value
    db.commit()
    db.refresh(finding)
    return finding


def get_summary(db: Session, org_id: int) -> FindingsSummary:
    """Unresolved = open or confirmed (not false_positive / fixed)."""
    rows = db.execute(
        select(Finding.severity, func.count())
        .where(
            Finding.organization_id == org_id,
            Finding.status.in_([FindingStatus.open.value, FindingStatus.confirmed.value]),
        )
        .group_by(Finding.severity)
    ).all()
    total = db.scalar(select(func.count()).select_from(Finding).where(Finding.organization_id == org_id)) or 0
    by_sev = {s.value: 0 for s in Severity}
    by_sev.update(dict(rows))
    return FindingsSummary(
        unresolved_by_severity=by_sev,
        total_unresolved=sum(by_sev.values()),
        total=total,
    )
