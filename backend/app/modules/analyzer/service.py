import logging
from collections import Counter

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.analyzer.checks import analyze_spec
from app.modules.analyzer.schemas import AnalysisSummary
from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingStatus
from app.modules.inventory.models import Api, Endpoint
from app.modules.openapi import service as specs
from app.modules.openapi.parser import SpecError, parse_spec

log = logging.getLogger("apisentry.analyzer")

CHECK_PREFIX = "spec."


class NoSpecError(Exception):
    """The API has no imported specification to analyze."""


def analyze_api(db: Session, api: Api) -> AnalysisSummary:
    """Analyze the API's stored specification and reconcile its `spec.*` findings.

    New problems become findings, known ones are refreshed, and findings for problems that are no
    longer in the spec are marked fixed (analyst decisions such as false_positive are kept).
    """
    spec = specs.get_spec(db, api)
    if spec is None:
        raise NoSpecError
    try:
        parsed = parse_spec(spec.content.encode())
    except SpecError as exc:  # stored content was valid when imported; treat as no usable spec
        raise NoSpecError from exc

    endpoint_ids = {(e.method, e.path): e.id for e in db.scalars(select(Endpoint).where(Endpoint.api_id == api.id))}
    drafts = analyze_spec(parsed)

    created = updated = 0
    fingerprints: set[str] = set()
    for draft in drafts:
        if draft.method and draft.path:
            draft.endpoint_id = endpoint_ids.get((draft.method, draft.path))
        finding, was_created = findings.record_finding(db, api, draft)
        fingerprints.add(finding.fingerprint)
        created += was_created
        updated += not was_created

    stale = select(Finding.id).where(
        Finding.api_id == api.id,
        Finding.check_id.startswith(CHECK_PREFIX),
        Finding.status.in_([FindingStatus.open.value, FindingStatus.confirmed.value]),
        Finding.fingerprint.not_in(fingerprints) if fingerprints else Finding.id.is_not(None),
    )
    stale_ids = list(db.scalars(stale))
    if stale_ids:
        db.execute(update(Finding).where(Finding.id.in_(stale_ids)).values(status=FindingStatus.fixed.value))
    db.commit()

    return AnalysisSummary(
        findings=len(drafts),
        created=created,
        updated=updated,
        resolved=len(stale_ids),
        by_severity=dict(Counter(d.severity.value for d in drafts)),
    )


def analyze_after_import(db: Session, api: Api) -> AnalysisSummary | None:
    """Best-effort analysis right after an import: a failure here must never fail the import."""
    try:
        return analyze_api(db, api)
    except NoSpecError:
        return None
    except Exception:
        db.rollback()
        log.exception("Automatic spec analysis failed for api %s", api.id)
        return None
