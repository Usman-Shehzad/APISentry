import httpx
import pytest

from app.main import app
from app.modules.authtest import service
from app.modules.authtest.engine import fill_path
from app.modules.findings.models import Finding
from app.modules.openapi.fetch import get_http_client

TOKEN_SEEN = "eyJ"  # forged probe JWTs start like this


@pytest.fixture()
def target_api(monkeypatch):
    """Install a mock target. `behaviour(request) -> status` decides each response; returns the request log."""
    monkeypatch.setattr("app.modules.authtest.service.engine.PAUSE_SECONDS", 0)
    seen: list[httpx.Request] = []

    def install(behaviour):
        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            code = behaviour(request)
            if code == "down":
                raise httpx.ConnectError("refused")
            return httpx.Response(code, json={"data": "x", "token": "secret-abc"})

        def override():
            with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False) as c:
                yield c

        app.dependency_overrides[get_http_client] = override
        return seen

    return install


@pytest.fixture()
def api(client):
    r = client.post("/apis", json={"name": "T", "base_url": "http://target.test/v1", "authorized": True})
    api_id = r.json()["id"]
    eps = [("GET", "/users/{id}", True), ("GET", "/me", True), ("POST", "/orders", True),
           ("GET", "/public", False), ("GET", "/unknown", None)]  # fmt: skip
    for method, path, auth in eps:
        body = {"path": path, "method": method}
        if auth is not None:
            body["auth_required"] = auth
        client.post(f"/apis/{api_id}/endpoints", json=body)
    return api_id


def run(client, api_id):
    return client.post(f"/apis/{api_id}/auth-test")


def test_properly_protected_api_has_no_findings(client, api, target_api):
    target_api(lambda r: 401)
    r = run(client, api)
    assert r.status_code == 200, r.text
    assert r.json() == {"tested": 2, "skipped_mutating": 1, "skipped_unsecured": 2, "unreachable": 0,
                        "findings": 0, "created": 0, "resolved": 0}  # fmt: skip
    assert client.get("/findings").json()["total"] == 0


def test_only_safe_secured_endpoints_are_probed_with_three_probes_each(client, api, target_api):
    seen = target_api(lambda r: 401)
    run(client, api)
    assert len(seen) == 6
    assert {r.method for r in seen} == {"GET"}  # never POST
    assert {r.url.path for r in seen} == {"/v1/users/1", "/v1/me"}  # placeholders, base path kept, no public ones
    assert all(r.url.host == "target.test" for r in seen)
    auth = [r.headers.get("authorization") for r in seen if r.url.path == "/v1/me"]
    assert auth[0] is None and auth[1] == "Bearer not-a-valid-token" and auth[2].startswith("Bearer eyJ")


def test_unprotected_endpoint_is_reported_with_redacted_evidence(client, api, target_api):
    target_api(lambda r: 200 if r.url.path == "/v1/me" else 401)
    assert run(client, api).json()["findings"] == 3
    items = client.get("/findings", params={"check_id": "auth.no_token_accepted"}).json()["items"]
    (item,) = items
    assert (item["method"], item["path"], item["severity"]) == ("GET", "/me", "high")
    assert item["owasp_category"] == "API2:2023"
    detail = client.get(f"/findings/{item['id']}").json()
    ev = detail["evidence"][0]
    assert ev["response_status"] == 200 and ev["account_context"] == "unauthenticated"
    assert "secret-abc" not in str(detail)  # tokens in the response body are redacted
    expired = client.get("/findings", params={"check_id": "auth.expired_token_accepted"}).json()["items"][0]
    assert expired["severity"] == "critical"
    assert TOKEN_SEEN not in str(client.get(f"/findings/{expired['id']}").json())  # forged JWT redacted


def test_only_invalid_token_accepted_is_its_own_finding(client, api, target_api):
    target_api(lambda r: 200 if r.headers.get("authorization", "").startswith("Bearer not-") else 401)
    client_findings = run(client, api).json()
    assert client_findings["findings"] == 2  # /me and /users/1, malformed probe only
    checks = {i["title"] for i in client.get("/findings").json()["items"]}
    assert all("malformed token" in t for t in checks)


def test_rerun_is_idempotent_and_fixed_endpoints_resolve(client, api, target_api, db_session):
    state = {"open": True}
    target_api(lambda r: 200 if state["open"] and r.url.path == "/v1/me" else 401)
    assert run(client, api).json()["created"] == 3
    again = run(client, api).json()
    assert again["created"] == 0 and again["resolved"] == 0
    assert db_session.query(Finding).count() == 3

    state["open"] = False
    fixed = run(client, api).json()
    assert fixed["findings"] == 0 and fixed["resolved"] == 3
    assert {f.status for f in db_session.query(Finding)} == {"fixed"}


def test_unreachable_target_is_a_502_and_creates_nothing(client, api, target_api):
    target_api(lambda r: "down")
    assert run(client, api).status_code == 502
    assert client.get("/findings").json()["total"] == 0


def test_server_errors_and_redirects_are_not_findings(client, api, target_api):
    target_api(lambda r: 500 if r.url.path == "/v1/me" else 302)
    assert run(client, api).json()["findings"] == 0


def test_refuses_unauthorized_api_and_sends_no_traffic(client, target_api):
    seen = target_api(lambda r: 200)
    api_id = client.post("/apis", json={"name": "N", "base_url": "http://target.test"}).json()["id"]
    assert client.post(f"/apis/{api_id}/auth-test").status_code == 403
    assert seen == []


def test_roles_and_tenancy(anon_client, client, api, target_api, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    target_api(lambda r: 401)
    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    h = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.post(f"/apis/{api}/auth-test", headers=h).status_code == 403

    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/apis/{api}/auth-test", headers=oh).status_code == 404


def test_run_is_audited(client, api, target_api):
    target_api(lambda r: 401)
    run(client, api)
    top = client.get("/audit-logs", params={"category": "authtest"}).json()["items"][0]
    assert top["action"] == "authtest.run" and top["details"]["tested"] == 2


@pytest.mark.parametrize(
    ("path", "expected"),
    [("/users/{id}/orders", "/users/1/orders"), ("/a/../b", None), ("/a?x=1", None), ("//evil.com", "//evil.com"),
     ("/a b", None), ("users", None)],
)  # fmt: skip
def test_fill_path(path, expected):
    assert fill_path(path) == expected


def test_endpoint_cap(db_session, client, target_api, monkeypatch):
    monkeypatch.setattr("app.modules.authtest.engine.MAX_ENDPOINTS", 3)
    seen = target_api(lambda r: 401)
    api_id = client.post("/apis", json={"name": "Big", "base_url": "http://target.test", "authorized": True}).json()["id"]
    for n in range(8):
        client.post(f"/apis/{api_id}/endpoints", json={"path": f"/e{n}", "method": "GET", "auth_required": True})
    assert run(client, api_id).json()["tested"] == 3
    assert len(seen) == 9
    assert service  # imported for clarity
