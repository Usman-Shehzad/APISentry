import httpx
import pytest

from app.main import app
from app.modules.findings import service as findings
from app.modules.findings.schemas import FindingDraft, Severity
from app.modules.inventory.models import Api
from app.modules.openapi.fetch import get_http_client


@pytest.fixture()
def target(monkeypatch):
    """Mock API whose /me is unprotected while state['open'] is True."""
    monkeypatch.setattr("app.modules.authtest.service.engine.PAUSE_SECONDS", 0)
    state = {"open": True}

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200 if state["open"] else 401, json={"me": "x"})

    def override():
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    return state


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "Retest me", "base_url": "http://r.test", "authorized": True}).json()["id"]
    client.post(f"/apis/{api_id}/endpoints", json={"path": "/me", "method": "GET", "auth_required": True})
    return api_id


def auth_finding(client, api):
    client.post(f"/apis/{api}/auth-test")
    return client.get("/findings", params={"check_id": "auth.no_token_accepted"}).json()["items"][0]


def test_retest_marks_fixed_when_the_issue_is_gone(client, api, target):
    f = auth_finding(client, api)
    target["open"] = False
    r = client.post(f"/findings/{f['id']}/retest")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["module"] == "auth" and body["status_before"] == "open" and body["status_after"] == "fixed"
    assert body["scan_run"]["results"][0]["module"] == "auth"


def test_retest_keeps_it_open_when_it_still_reproduces(client, api, target):
    f = auth_finding(client, api)
    assert client.post(f"/findings/{f['id']}/retest").json()["status_after"] == "open"


def test_jwt_findings_are_not_retestable(client, api, db_session):
    finding, _ = findings.record_finding(
        db_session, db_session.get(Api, api),
        FindingDraft(check_id="jwt.alg_none", title="t", description="d", severity=Severity.critical),
    )
    db_session.commit()
    assert client.post(f"/findings/{finding.id}/retest").status_code == 422


def test_retest_is_audited_and_scoped(anon_client, client, api, target, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    f = auth_finding(client, api)
    client.post(f"/findings/{f['id']}/retest")
    top = client.get("/audit-logs", params={"category": "finding"}).json()["items"][0]
    assert top["action"] == "finding.retested"

    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    vh = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.post(f"/findings/{f['id']}/retest", headers=vh).status_code == 403
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/findings/{f['id']}/retest", headers=oh).status_code == 404


def test_recent_scans_across_apis_newest_first_and_org_scoped(anon_client, client, api, target, register_user):
    other_api = client.post("/apis", json={"name": "Second", "base_url": "http://s.test"}).json()["id"]
    client.post(f"/apis/{api}/scans", json={"modules": ["auth"]})
    client.post(f"/apis/{other_api}/scans", json={"modules": ["spec"]})
    recent = client.get("/scans/recent").json()
    assert [r["api_name"] for r in recent] == ["Second", "Retest me"]
    assert client.get("/scans/recent", params={"limit": 1}).json()[0]["api_name"] == "Second"

    stranger = register_user("x@x.io")
    sh = {"Authorization": f"Bearer {stranger['access_token']}"}
    sh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=sh).json()[0]["id"])
    assert anon_client.get("/scans/recent", headers=sh).json() == []
