import pytest

from app.modules.findings import service
from app.modules.findings.models import Evidence, Finding
from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    FindingStatus,
    Severity,
)
from app.modules.inventory.models import Api


@pytest.fixture()
def api(db_session, org):
    a = Api(organization_id=org.id, name="A", base_url="http://a.io")
    db_session.add(a)
    db_session.commit()
    return a


def draft(**over) -> FindingDraft:
    base = {
        "check_id": "spec.missing_security",
        "title": "No security",
        "description": "d",
        "severity": Severity.high,
        "method": "get",
        "path": "/x",
    }
    return FindingDraft(**{**base, **over})


def test_record_creates_finding_with_redacted_evidence(db_session, api):
    ev = EvidenceDraft(
        label="req",
        request_headers={"Authorization": "Bearer abcdefghijkl"},
        response_body='{"password": "p"}',
        request_url="http://a.io/x?token=T",
    )
    finding, created = service.record_finding(db_session, api, draft(evidence=[ev]))
    db_session.commit()
    assert created and finding.status == "open" and finding.method == "GET"
    stored = db_session.query(Evidence).one()
    assert stored.request_headers == {"Authorization": "[REDACTED]"}
    assert "p" not in stored.response_body.replace("[REDACTED]", "").replace("password", "")
    assert "T" not in stored.request_url.split("token=")[1].replace("[REDACTED]", "")


def test_same_finding_is_deduplicated_and_refreshed(db_session, api):
    f1, c1 = service.record_finding(db_session, api, draft(evidence=[EvidenceDraft(label="one")]))
    db_session.commit()
    first_seen = f1.first_seen_at
    f2, c2 = service.record_finding(
        db_session, api, draft(title="Renamed", severity=Severity.low, evidence=[EvidenceDraft(label="two")])
    )
    db_session.commit()
    assert (c1, c2) == (True, False) and f1.id == f2.id
    assert db_session.query(Finding).count() == 1
    assert f2.title == "Renamed" and f2.severity == "low"
    assert f2.first_seen_at == first_seen and f2.last_seen_at >= first_seen
    assert [e.label for e in db_session.query(Evidence)] == ["two"]  # evidence replaced, not piled up


def test_discriminator_and_endpoint_make_distinct_findings(db_session, api):
    service.record_finding(db_session, api, draft(discriminator="id"))
    service.record_finding(db_session, api, draft(discriminator="user_id"))
    service.record_finding(db_session, api, draft(path="/y"))
    service.record_finding(db_session, api, draft(method="POST"))
    db_session.commit()
    assert db_session.query(Finding).count() == 4


def test_redetect_without_evidence_keeps_existing_evidence(db_session, api):
    service.record_finding(db_session, api, draft(evidence=[EvidenceDraft(label="keep")]))
    db_session.commit()
    service.record_finding(db_session, api, draft())
    db_session.commit()
    assert db_session.query(Evidence).count() == 1


@pytest.mark.parametrize(
    ("before", "after"),
    [("fixed", "open"), ("false_positive", "false_positive"), ("confirmed", "confirmed")],
)
def test_analyst_status_survives_redetection_except_fixed(db_session, api, before, after):
    f, _ = service.record_finding(db_session, api, draft())
    f.status = before
    db_session.commit()
    f2, _ = service.record_finding(db_session, api, draft())
    assert f2.status == after


def test_fingerprint_is_stable_and_method_case_insensitive():
    assert service.make_fingerprint(draft(method="get")) == service.make_fingerprint(draft(method="GET"))
    assert service.make_fingerprint(draft()) != service.make_fingerprint(draft(check_id="other"))


def test_confidence_default():
    assert draft().confidence == Confidence.medium


def test_status_enum_values():
    assert {s.value for s in FindingStatus} == {"open", "confirmed", "false_positive", "fixed"}
