import httpx
import pytest

from app.main import app
from app.modules.openapi.fetch import get_http_client
from tests.analyzer import specs


@pytest.fixture()
def target(monkeypatch):
    """Mock server: every secured endpoint is wide open (no token needed) -> auth findings; vehicle
    objects leak across users -> BOLA findings. Returns the request log."""
    monkeypatch.setattr("app.modules.authtest.service.engine.PAUSE_SECONDS", 0)
    monkeypatch.setattr("app.modules.bola.service.engine.PAUSE_SECONDS", 0)
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"data": "owner-data", "id": 1})

    def override():
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    return seen


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "Scan me", "base_url": "http://s.test/v1", "authorized": True}).json()["id"]
    client.post(f"/apis/{api_id}/endpoints", json={"path": "/me", "method": "GET", "auth_required": True})
    a = client.post(f"/apis/{api_id}/test-identities", json={"label": "A", "secret": "tokA"}).json()
    client.post(f"/apis/{api_id}/test-identities", json={"label": "B", "secret": "tokB"})
    client.post(f"/apis/{api_id}/object-refs", json={"owner_identity_id": a["id"], "label": "obj", "path": "/me"})
    return api_id


def modmap(run):
    return {r["module"]: r for r in run["results"]}


def test_full_scan_runs_all_modules_and_aggregates(client, api, target):
    client.post(f"/apis/{api}/spec/upload", files={"file": ("s.json", specs.raw(specs.VULNERABLE))})
    r = client.post(f"/apis/{api}/scans", json={})
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["status"] == "completed"
    m = modmap(run)
    assert set(m) == {"spec", "auth", "bola", "authz", "exposure"}
    assert all(m[k]["status"] == "ok" for k in ("spec", "auth", "bola", "exposure"))
    assert m["authz"]["status"] == "skipped"  # no endpoint has an expected role yet
    assert run["findings_created"] > 0
    # All three engines contributed findings into the shared store.
    checks = {f["check_id"].split(".")[0] for f in client.get("/findings", params={"limit": 200}).json()["items"]}
    assert {"spec", "auth", "bola"} <= checks


def test_selected_modules_only(client, api, target):
    run = client.post(f"/apis/{api}/scans", json={"modules": ["auth"]}).json()
    assert [r["module"] for r in run["results"]] == ["auth"] and run["results"][0]["status"] == "ok"


def test_unknown_module_rejected_and_empty_rejected(client, api, target):
    assert client.post(f"/apis/{api}/scans", json={"modules": ["nope"]}).status_code == 422
    assert client.post(f"/apis/{api}/scans", json={"modules": []}).status_code == 422


def test_spec_runs_without_authorization_but_network_modules_are_skipped(anon_client, client, target):
    api_id = client.post("/apis", json={"name": "Unauth", "base_url": "http://u.test"}).json()["id"]
    client.post(f"/apis/{api_id}/spec/upload", files={"file": ("s.json", specs.raw(specs.VULNERABLE))})
    run = client.post(f"/apis/{api_id}/scans", json={}).json()
    m = modmap(run)
    assert m["spec"]["status"] == "ok"
    assert m["auth"]["status"] == "skipped" and "authorized" in m["auth"]["message"]
    assert m["bola"]["status"] == "skipped"
    assert target == []  # nothing authorized -> no network traffic at all


def test_missing_preconditions_are_skipped_with_reasons(client, target):
    api_id = client.post("/apis", json={"name": "Bare", "base_url": "http://b.test", "authorized": True}).json()["id"]
    run = client.post(f"/apis/{api_id}/scans", json={}).json()
    m = modmap(run)
    assert m["spec"]["status"] == "skipped" and "specification" in m["spec"]["message"].lower()
    assert m["bola"]["status"] == "skipped" and "identit" in m["bola"]["message"].lower()
    assert m["auth"]["status"] == "ok"  # authorized, just nothing to probe
    assert run["status"] == "completed"


def test_a_crashing_module_is_isolated_and_marks_partial(client, api, target, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("engine exploded")

    monkeypatch.setattr("app.modules.scans.service.authtest.run_auth_test", boom)
    run = client.post(f"/apis/{api}/scans", json={"modules": ["auth", "bola"]}).json()
    m = modmap(run)
    assert m["auth"]["status"] == "failed" and m["bola"]["status"] == "ok"
    assert run["status"] == "partial"


def test_history_and_detail(client, api, target):
    first = client.post(f"/apis/{api}/scans", json={"modules": ["auth"]}).json()
    client.post(f"/apis/{api}/scans", json={"modules": ["auth"]})
    history = client.get(f"/apis/{api}/scans").json()
    assert len(history) == 2 and history[0]["id"] > history[1]["id"]  # newest first
    assert client.get(f"/apis/{api}/scans/{first['id']}").json()["id"] == first["id"]
    assert client.get(f"/apis/{api}/scans/999999").status_code == 404


def test_launch_is_audited(client, api, target):
    client.post(f"/apis/{api}/scans", json={"modules": ["auth"]})
    top = client.get("/audit-logs", params={"category": "scan"}).json()["items"][0]
    assert top["action"] == "scan.launched" and top["details"]["modules"] == ["auth"]


def test_roles_and_tenancy(anon_client, client, api, target, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    client.post(f"/apis/{api}/scans", json={"modules": ["auth"]})
    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    vh = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.post(f"/apis/{api}/scans", json={}, headers=vh).status_code == 403  # viewer can't launch
    assert anon_client.get(f"/apis/{api}/scans", headers=vh).status_code == 200  # but can read history
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.get(f"/apis/{api}/scans", headers=oh).status_code == 404  # other tenant
