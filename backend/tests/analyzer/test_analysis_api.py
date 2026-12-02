import pytest

from app.modules.findings.models import Finding
from tests.analyzer import specs


@pytest.fixture()
def api(client):
    return client.post("/apis", json={"name": "Weak", "base_url": "http://api.example.com"}).json()["id"]


def upload(client, api_id, doc):
    return client.post(f"/apis/{api_id}/spec/upload", files={"file": ("s.json", specs.raw(doc))})


def findings(client, **params):
    return client.get("/findings", params={"limit": 200, **params}).json()


def test_import_runs_the_analysis_and_creates_findings(client, api):
    r = upload(client, api, specs.VULNERABLE)
    assert r.status_code == 200
    summary = r.json()["analysis"]
    assert summary["findings"] > 0 and summary["created"] == summary["findings"] and summary["resolved"] == 0
    assert summary["by_severity"]["high"] >= 2

    page = findings(client, check_id="spec.sensitive_response")
    (item,) = page["items"]
    assert item["method"] == "GET" and item["path"] == "/users/{userId}" and item["owasp_category"] == "API3:2023"
    detail = client.get(f"/findings/{item['id']}").json()
    assert detail["evidence"] and detail["evidence"][0]["note"].startswith("paths.")
    assert detail["endpoint_id"] is not None  # linked to the inventory endpoint created by the same import


def test_reimport_is_idempotent_and_does_not_duplicate(client, api):
    upload(client, api, specs.VULNERABLE)
    total = findings(client)["total"]
    again = upload(client, api, specs.VULNERABLE).json()["analysis"]
    assert again["created"] == 0 and again["updated"] == again["findings"]
    assert findings(client)["total"] == total


def test_fixing_the_spec_resolves_findings_but_keeps_analyst_decisions(client, api):
    upload(client, api, specs.VULNERABLE)
    keep = findings(client, check_id="spec.no_auth", severity="medium")["items"][0]
    client.patch(f"/findings/{keep['id']}", json={"status": "false_positive"})
    confirmed = findings(client, check_id="spec.no_auth", severity="high")["items"][0]
    client.patch(f"/findings/{confirmed['id']}", json={"status": "confirmed"})

    summary = upload(client, api, specs.CLEAN).json()["analysis"]
    assert summary["findings"] == 0 and summary["resolved"] > 0
    states = {f["id"]: f["status"] for f in findings(client)["items"]}
    assert states[keep["id"]] == "false_positive"  # analyst's call survives
    assert states[confirmed["id"]] == "fixed"
    assert all(s in {"fixed", "false_positive"} for s in states.values())

    # The problem comes back: a fixed finding reopens.
    upload(client, api, specs.VULNERABLE)
    assert client.get(f"/findings/{confirmed['id']}").json()["status"] == "open"


def test_manual_analysis_endpoint(client, api):
    assert client.post(f"/apis/{api}/analysis").status_code == 404  # nothing imported yet
    upload(client, api, specs.VULNERABLE)
    r = client.post(f"/apis/{api}/analysis")
    assert r.status_code == 200 and r.json()["created"] == 0 and r.json()["updated"] == r.json()["findings"]


def test_analysis_sends_no_network_traffic_and_needs_no_authorization(client, api):
    # The API is not marked authorized for testing; static analysis is allowed regardless.
    assert client.get(f"/apis/{api}").json()["authorized"] is False
    assert upload(client, api, specs.VULNERABLE).json()["analysis"]["findings"] > 0


def test_viewers_cannot_trigger_analysis_and_other_tenants_cannot_see_it(anon_client, client, api, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    upload(client, api, specs.VULNERABLE)
    body = register_user("viewer@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    viewer = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.post(f"/apis/{api}/analysis", headers=viewer).status_code == 403
    assert anon_client.get("/findings", headers=viewer).json()["total"] > 0  # viewers may read

    other = register_user("other@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oorg = anon_client.get("/orgs", headers=oh).json()[0]["id"]
    oh["X-Organization-Id"] = str(oorg)
    assert anon_client.post(f"/apis/{api}/analysis", headers=oh).status_code == 404
    assert anon_client.get("/findings", headers=oh).json()["total"] == 0


def test_analysis_is_audited(client, api):
    upload(client, api, specs.VULNERABLE)
    client.post(f"/apis/{api}/analysis")
    actions = [e["action"] for e in client.get("/audit-logs", params={"category": "spec"}).json()["items"]]
    assert actions[:2] == ["spec.analyzed", "spec.imported"]


def test_a_failing_analysis_never_fails_the_import(client, api, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("analyzer exploded")

    monkeypatch.setattr("app.modules.analyzer.service.analyze_spec", boom)
    r = upload(client, api, specs.VULNERABLE)
    assert r.status_code == 200 and r.json()["analysis"] is None
    assert client.get(f"/apis/{api}/spec").status_code == 200  # the spec was still stored


def test_findings_belong_to_the_organization(client, api, db_session):
    upload(client, api, specs.VULNERABLE)
    rows = db_session.query(Finding).all()
    assert rows and {f.organization_id for f in rows} == {client.org_id}
