import json

import httpx
import pytest

from app.main import app
from app.modules.openapi.fetch import get_http_client

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJlLXBhcnQ"
BODIES = {
    "/me": {"id": 7, "email": "jane.doe@example.com", "phone": "+1 415 555 0132", "plan": "pro"},
    "/billing": {"card": "4111 1111 1111 1111", "owner": "Jane"},
    "/status": {"ok": True, "version": "1.2.3"},
    "/keys": {"api_key": "sk_live_abcdefghijklmnop1234", "session": JWT},
}


@pytest.fixture()
def server(monkeypatch):
    monkeypatch.setattr("app.modules.exposure.engine.PAUSE_SECONDS", 0)
    state = {"bodies": dict(BODIES), "log": []}

    def handler(req: httpx.Request) -> httpx.Response:
        state["log"].append((req.method, req.url.path, req.headers.get("authorization")))
        body = state["bodies"].get(req.url.path)
        return httpx.Response(200, json=body) if body is not None else httpx.Response(404)

    def override():
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    return state


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "E", "base_url": "http://e.test", "authorized": True}).json()["id"]
    for path in BODIES:
        client.post(f"/apis/{api_id}/endpoints", json={"path": path, "method": "GET"})
    client.post(f"/apis/{api_id}/endpoints", json={"path": "/me", "method": "POST"})
    return api_id


def run(client, api, **kw):
    return client.post(f"/apis/{api}/exposure-test", json=kw)


def by_path(client):
    return {f["path"]: f for f in client.get("/findings", params={"limit": 100}).json()["items"]}


def test_findings_per_endpoint_with_types_severity_and_masked_evidence(client, api, server):
    s = run(client, api).json()
    assert s["checked"] == 4 and s["findings"] == 3 and s["sent_as"] == "anonymously"
    f = by_path(client)
    assert set(f) == {"/me", "/billing", "/keys"}  # /status is clean
    assert f["/me"]["severity"] == "medium" and f["/me"]["confidence"] == "low" and f["/me"]["owasp_category"] == "API3:2023"
    assert f["/billing"]["severity"] == "critical" and f["/keys"]["severity"] == "critical"
    assert "email address" in f["/me"]["title"] and "phone number" in f["/me"]["title"]
    detail = client.get(f"/findings/{f['/me']['id']}").json()
    assert "api_key" not in detail["description"] and "email" in detail["description"]  # names fields; values stay out


def test_no_raw_value_is_ever_stored_anywhere(client, api, server, db_session):
    run(client, api)
    from app.modules.findings.models import Evidence, Finding

    stored = " ".join(
        [f"{f.title} {f.description}" for f in db_session.query(Finding)]
        + [f"{e.response_body} {e.request_url} {json.dumps(e.response_headers)}" for e in db_session.query(Evidence)]
    )
    for raw in ["jane.doe@example", "415 555 0132", "4111 1111 1111 1111", "sk_live_abcdefghijklmnop1234", JWT]:
        assert raw not in stored, raw
    assert "j***@example.com" in stored


def test_only_get_endpoints_are_requested(client, api, server):
    run(client, api)
    assert {m for m, _, _ in server["log"]} == {"GET"} and len(server["log"]) == 4


def test_fetches_as_the_chosen_identity(client, api, server):
    ident = client.post(f"/apis/{api}/test-identities", json={"label": "A", "secret": "tok-a"}).json()["id"]
    assert run(client, api, identity_id=ident).json()["sent_as"] == "as A"
    assert {a for _, _, a in server["log"]} == {"Bearer tok-a"}
    assert run(client, api, identity_id=9999).status_code == 404


def test_fixing_the_leak_resolves_only_what_was_rechecked(client, api, server):
    run(client, api)
    server["bodies"]["/me"] = {"id": 7, "plan": "pro"}  # leak removed
    del server["bodies"]["/billing"]  # endpoint now unreachable: proves nothing
    s = run(client, api).json()
    assert s["resolved"] == 1
    f = by_path(client)
    assert f["/me"]["status"] == "fixed" and f["/billing"]["status"] == "open" and f["/keys"]["status"] == "open"


def test_guards(client, api, server):
    other = client.post("/apis", json={"name": "U", "base_url": "http://u.test"}).json()["id"]
    assert run(client, other).status_code == 403
    empty = client.post("/apis", json={"name": "N", "base_url": "http://n.test", "authorized": True}).json()["id"]
    assert run(client, empty).status_code == 422


def test_scan_module_uses_the_first_identity_and_is_in_the_default_set(client, api, server):
    client.post(f"/apis/{api}/test-identities", json={"label": "B-user", "secret": "tok-b"})
    client.post(f"/apis/{api}/test-identities", json={"label": "A-user", "secret": "tok-a"})
    run_ = client.post(f"/apis/{api}/scans", json={}).json()
    assert "exposure" in run_["modules"]
    m = {r["module"]: r for r in run_["results"]}
    assert m["exposure"]["status"] == "ok" and m["exposure"]["summary"]["sent_as"] == "as A-user"
    assert run_["changes"]["new"] >= 3


def test_audited_and_tenant_scoped(anon_client, client, api, server, register_user):
    run(client, api)
    assert "exposure.run" in [e["action"] for e in client.get("/audit-logs").json()["items"]]
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/apis/{api}/exposure-test", json={}, headers=oh).status_code == 404


def test_engine_itself_refuses_unsafe_methods_and_paths():
    from app.modules.exposure import engine

    seen = []
    client = httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(200, json={})))
    targets = [engine.Target(1, "POST", "/x"), engine.Target(2, "DELETE", "/x"), engine.Target(3, "GET", "/a/../b")]
    result = engine.run(client, "http://e.test", targets, pause=0)
    assert seen == [] and result.skipped == 3
