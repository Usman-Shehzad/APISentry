import pytest

from app.modules.findings import service
from app.modules.findings.schemas import EvidenceDraft, FindingDraft, Severity
from app.modules.inventory.models import Api, Endpoint


@pytest.fixture()
def seeded(client, db_session):
    api = Api(organization_id=client.org_id, name="A", base_url="http://a.io")
    other = Api(organization_id=client.org_id, name="B", base_url="http://b.io")
    db_session.add_all([api, other])
    db_session.commit()
    for i, sev in enumerate([Severity.low, Severity.critical, Severity.medium, Severity.high]):
        service.record_finding(
            db_session,
            api,
            FindingDraft(check_id=f"c{i}", title=f"T{i}", description="d", severity=sev, method="GET", path=f"/p{i}"),
        )
    service.record_finding(
        db_session,
        other,
        FindingDraft(
            check_id="c9",
            title="Other",
            description="d",
            severity=Severity.info,
            evidence=[EvidenceDraft(label="e1", response_status=200, response_body='{"a": 1}')],
        ),
    )
    db_session.commit()
    return api, other


def test_list_sorted_by_severity_then_newest(client, seeded):
    body = client.get("/findings").json()
    assert body["total"] == 5
    assert [f["severity"] for f in body["items"]] == ["critical", "high", "medium", "low", "info"]
    assert "evidence" not in body["items"][0]


def test_filters(client, seeded):
    _, other = seeded
    assert client.get("/findings", params={"api_id": other.id}).json()["total"] == 1
    assert client.get("/findings", params={"severity": "high"}).json()["total"] == 1
    assert client.get("/findings", params={"status": "fixed"}).json()["total"] == 0
    assert client.get("/findings", params={"check_id": "c2"}).json()["items"][0]["title"] == "T2"
    assert client.get("/findings", params={"severity": "bogus"}).status_code == 422


def test_pagination(client, seeded):
    page = client.get("/findings", params={"limit": 2, "offset": 1}).json()
    assert page["total"] == 5
    assert [f["severity"] for f in page["items"]] == ["high", "medium"]
    assert client.get("/findings", params={"limit": 0}).status_code == 422
    assert client.get("/findings", params={"limit": 500}).status_code == 422


def test_detail_includes_evidence(client, seeded):
    other_id = client.get("/findings", params={"severity": "info"}).json()["items"][0]["id"]
    body = client.get(f"/findings/{other_id}").json()
    assert body["evidence"][0]["label"] == "e1"
    assert body["evidence"][0]["response_status"] == 200
    assert client.get("/findings/9999").status_code == 404


def test_status_update(client, seeded):
    fid = client.get("/findings").json()["items"][0]["id"]
    r = client.patch(f"/findings/{fid}", json={"status": "false_positive"})
    assert r.status_code == 200 and r.json()["status"] == "false_positive"
    assert client.patch(f"/findings/{fid}", json={"status": "nope"}).status_code == 422
    assert client.patch("/findings/9999", json={"status": "fixed"}).status_code == 404


def test_summary_counts_unresolved_only(client, seeded):
    first = client.get("/findings").json()["items"][0]["id"]  # the critical one
    client.patch(f"/findings/{first}", json={"status": "fixed"})
    s = client.get("/findings/summary").json()
    assert s["unresolved_by_severity"] == {"info": 1, "low": 1, "medium": 1, "high": 1, "critical": 0}
    assert (s["total_unresolved"], s["total"]) == (4, 5)


def test_summary_route_not_shadowed_by_id(client):
    assert client.get("/findings/summary").status_code == 200


def test_deleting_api_cascades_findings_and_evidence(client, seeded, db_session):
    from app.modules.findings.models import Evidence, Finding

    _, other = seeded
    client.delete(f"/apis/{other.id}")
    assert db_session.query(Finding).count() == 4
    assert db_session.query(Evidence).count() == 0


def test_deleting_endpoint_keeps_finding(client, db_session):
    api = Api(organization_id=client.org_id, name="A", base_url="http://a.io")
    db_session.add(api)
    db_session.commit()
    ep = Endpoint(api_id=api.id, path="/x", method="GET")
    db_session.add(ep)
    db_session.commit()
    service.record_finding(
        db_session,
        api,
        FindingDraft(check_id="c", title="t", description="d", severity=Severity.low, endpoint_id=ep.id, method="GET", path="/x"),
    )
    db_session.commit()
    client.delete(f"/apis/{api.id}/endpoints/{ep.id}")
    f = client.get("/findings").json()["items"][0]
    assert f["endpoint_id"] is None and f["path"] == "/x"
