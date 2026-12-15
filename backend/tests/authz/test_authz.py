import httpx
import pytest

from app.main import app
from app.modules.authz.roles import suggest_min_role
from app.modules.openapi.fetch import get_http_client

ADMIN_BODY = {"users": ["a", "b"], "secret": "admin-only-data"}


@pytest.fixture()
def server(monkeypatch):
    """Mock API. `leaky` makes /admin/users answer 2xx for everyone; otherwise only the admin token passes."""
    monkeypatch.setattr("app.modules.authz.engine.PAUSE_SECONDS", 0)
    state = {"leaky": False, "log": []}

    def handler(req: httpx.Request) -> httpx.Response:
        auth = req.headers.get("authorization", "")
        state["log"].append((req.method, req.url.path, auth))
        if req.url.path == "/admin/users":
            if auth == "Bearer tok-admin" or state["leaky"]:
                return httpx.Response(200, json=ADMIN_BODY)
            return httpx.Response(403, json={"error": "forbidden"})
        return httpx.Response(200, json={"hello": auth})

    def override():
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    return state


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "Z", "base_url": "http://z.test", "authorized": True}).json()["id"]
    for path, method in [("/admin/users", "GET"), ("/profile", "GET"), ("/admin/purge", "POST")]:
        client.post(f"/apis/{api_id}/endpoints", json={"path": path, "method": method})
    client.post(f"/apis/{api_id}/test-identities", json={"label": "Alice", "secret": "tok-user", "role": "user"})
    client.post(f"/apis/{api_id}/test-identities", json={"label": "Root", "secret": "tok-admin", "role": "admin"})
    return api_id


def eps(client, api):
    return {(e["method"], e["path"]): e for e in client.get(f"/apis/{api}/endpoints").json()}


def set_role(client, api, method, path, role="admin"):
    r = client.put(f"/apis/{api}/authz/roles", json={"assignments": [{"endpoint_id": eps(client, api)[(method, path)]["id"], "min_role": role}]})
    assert r.status_code == 200, r.text
    return r.json()


def test_identity_role_defaults_to_user_and_is_validated(client, api):
    ids = client.get(f"/apis/{api}/test-identities").json()
    assert {i["label"]: i["role"] for i in ids} == {"Alice": "user", "Root": "admin"}
    assert client.post(f"/apis/{api}/test-identities", json={"label": "X", "secret": "s", "role": "god"}).status_code == 422
    a = next(i for i in ids if i["label"] == "Alice")
    assert client.patch(f"/apis/{api}/test-identities/{a['id']}", json={"role": "manager"}).json()["role"] == "manager"


def test_suggest_marks_admin_looking_paths_without_overwriting(client, api):
    set_role(client, api, "GET", "/profile", "user")
    r = client.post(f"/apis/{api}/authz/suggest")
    assert r.json() == {"suggested": 2}  # /admin/users and /admin/purge
    e = eps(client, api)
    assert e[("GET", "/admin/users")]["min_role"] == "admin" and e[("GET", "/profile")]["min_role"] == "user"
    assert client.post(f"/apis/{api}/authz/suggest").json() == {"suggested": 0}
    assert suggest_min_role("/api/v1/Admin/users") == "admin" and suggest_min_role("/administrators") is None


def test_secure_server_builds_a_clean_matrix_without_findings(client, api, server):
    set_role(client, api, "GET", "/admin/users")
    s = client.post(f"/apis/{api}/authz/test").json()
    assert (s["tested_endpoints"], s["requests"], s["findings"]) == (1, 2, 0)
    m = client.get(f"/apis/{api}/authz/matrix").json()
    row = m["rows"][0]
    status_by_label = {i["label"]: row["cells"][str(i["id"])] for i in m["identities"]}
    assert status_by_label == {"Alice": 403, "Root": 200} and row["flagged"] == [] and m["ran_at"]
    assert client.get("/findings").json()["total"] == 0


def test_low_role_reaching_admin_function_is_flagged_with_both_identities_evidence(client, api, server):
    server["leaky"] = True
    set_role(client, api, "GET", "/admin/users")
    s = client.post(f"/apis/{api}/authz/test").json()
    assert s["findings"] == 1 and s["created"] == 1
    f = client.get("/findings").json()["items"][0]
    assert f["owasp_category"] == "API5:2023" and f["severity"] == "high" and "confirmed-likely" in f["title"]
    detail = client.get(f"/findings/{f['id']}").json()
    assert [e["account_context"] for e in detail["evidence"]] == ["Root (admin)", "Alice (user)"]
    row = client.get(f"/apis/{api}/authz/matrix").json()["rows"][0]
    alice = next(i["id"] for i in client.get(f"/apis/{api}/test-identities").json() if i["label"] == "Alice")
    assert row["flagged"] == [alice]
    assert "tok-user" not in str(detail)  # credentials are redacted in evidence


def test_fixing_the_server_resolves_the_finding_on_the_next_run(client, api, server):
    server["leaky"] = True
    set_role(client, api, "GET", "/admin/users")
    client.post(f"/apis/{api}/authz/test")
    server["leaky"] = False
    assert client.post(f"/apis/{api}/authz/test").json()["resolved"] == 1
    assert client.get("/findings").json()["items"][0]["status"] == "fixed"


def test_no_privileged_baseline_is_needs_review(client, api, server):
    server["leaky"] = True
    set_role(client, api, "GET", "/admin/users", "manager")
    ids = {i["label"]: i["id"] for i in client.get(f"/apis/{api}/test-identities").json()}
    client.patch(f"/apis/{api}/test-identities/{ids['Root']}", json={"role": "user"})  # nobody is privileged now
    client.post(f"/apis/{api}/authz/test")
    items = client.get("/findings").json()["items"]
    assert len(items) == 2 and all("needs-review" in f["title"] and f["severity"] == "medium" for f in items)


def test_user_level_endpoints_never_flag_and_equal_role_is_allowed(client, api, server):
    set_role(client, api, "GET", "/profile", "user")
    assert client.post(f"/apis/{api}/authz/test").json()["findings"] == 0


def test_only_safe_methods_are_sent(client, api, server):
    set_role(client, api, "POST", "/admin/purge")
    set_role(client, api, "GET", "/admin/users")
    s = client.post(f"/apis/{api}/authz/test").json()
    assert s["skipped"] == 1 and s["tested_endpoints"] == 1
    assert {m for m, _, _ in server["log"]} == {"GET"} and all(p != "/admin/purge" for _, p, _ in server["log"])


def test_guards(client, api, server):
    assert client.post(f"/apis/{api}/authz/test").status_code == 422  # no roles yet
    set_role(client, api, "GET", "/admin/users")
    other = client.post("/apis", json={"name": "Un", "base_url": "http://u.test", "authorized": False}).json()["id"]
    assert client.post(f"/apis/{other}/authz/test").status_code == 403
    solo = client.post("/apis", json={"name": "Solo", "base_url": "http://s.test", "authorized": True}).json()["id"]
    client.post(f"/apis/{solo}/endpoints", json={"path": "/admin/x", "method": "GET"})
    client.post(f"/apis/{solo}/authz/suggest")
    client.post(f"/apis/{solo}/test-identities", json={"label": "Only", "secret": "t"})
    assert client.post(f"/apis/{solo}/authz/test").status_code == 422  # one identity
    assert client.put(f"/apis/{api}/authz/roles", json={"assignments": [{"endpoint_id": 1, "min_role": "root"}]}).status_code == 422


def test_roles_cannot_be_set_on_another_apis_endpoint(client, api):
    other = client.post("/apis", json={"name": "O", "base_url": "http://o.test"}).json()["id"]
    foreign = client.post(f"/apis/{other}/endpoints", json={"path": "/x", "method": "GET"}).json()["id"]
    client.put(f"/apis/{api}/authz/roles", json={"assignments": [{"endpoint_id": foreign, "min_role": "admin"}]})
    assert client.get(f"/apis/{other}/endpoints").json()[0]["min_role"] is None


def test_scan_module_runs_authz(client, api, server):
    server["leaky"] = True
    set_role(client, api, "GET", "/admin/users")
    run = client.post(f"/apis/{api}/scans", json={"modules": ["authz"]}).json()
    assert run["results"][0]["module"] == "authz" and run["results"][0]["status"] == "ok"
    assert run["changes"]["new"] == 1


def test_matrix_and_test_are_audited_and_tenant_scoped(anon_client, client, api, server, register_user):
    set_role(client, api, "GET", "/admin/users")
    client.post(f"/apis/{api}/authz/test")
    actions = [e["action"] for e in client.get("/audit-logs").json()["items"]]
    assert "authz.run" in actions and "authz.roles_updated" in actions
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.get(f"/apis/{api}/authz/matrix", headers=oh).status_code == 404
    assert anon_client.post(f"/apis/{api}/authz/test", headers=oh).status_code == 404
