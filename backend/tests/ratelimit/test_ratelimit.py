import httpx
import pytest

from app.core.config import settings
from app.main import app
from app.modules.openapi.fetch import get_http_client
from app.modules.ratelimit import engine


@pytest.fixture()
def server(monkeypatch):
    """Mock API. `limit` answers 429 after that many requests; `headers` / `status` shape every response."""
    monkeypatch.setattr(engine, "SPREAD_SECONDS", 0)
    monkeypatch.setattr(settings, "rate_limit_cooldown_seconds", 0)
    state = {"limit": None, "headers": {}, "status": 200, "log": []}

    def handler(req: httpx.Request) -> httpx.Response:
        state["log"].append(req)
        if state["limit"] is not None and len(state["log"]) > state["limit"]:
            return httpx.Response(429)
        return httpx.Response(state["status"], json={"ok": True}, headers=state["headers"])

    def override():
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    return state


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "R", "base_url": "http://r.test", "authorized": True}).json()["id"]
    client.post(f"/apis/{api_id}/endpoints", json={"path": "/items", "method": "GET"})
    client.post(f"/apis/{api_id}/endpoints", json={"path": "/items", "method": "POST"})
    return api_id


def endpoint(client, api, method="GET"):
    return next(e["id"] for e in client.get(f"/apis/{api}/endpoints").json() if e["method"] == method)


def check(client, api, **kw):
    return client.post(f"/apis/{api}/rate-limit/test", json={"endpoint_id": endpoint(client, api), **kw})


def findings(client):
    return client.get("/findings").json()["items"]


def test_unthrottled_endpoint_is_flagged(client, api, server):
    r = check(client, api)
    assert r.status_code == 200, r.text
    assert r.json()["result"]["outcome"] == "not_throttled" and len(server["log"]) == 30
    [f] = findings(client)
    assert f["owasp_category"] == "API4:2023" and f["severity"] == "medium" and f["confidence"] == "low"


def test_429_passes_and_stops_at_once(client, api, server):
    server["limit"] = 7
    result = check(client, api).json()["result"]
    assert result["outcome"] == "throttled" and result["sent"] == 8 == len(server["log"]) and findings(client) == []


@pytest.mark.parametrize("header", ["Retry-After", "X-RateLimit-Limit", "RateLimit-Remaining"])
def test_advertised_limit_passes_after_one_request(client, api, server, header):
    server["headers"] = {header: "5"}
    assert check(client, api).json()["result"]["outcome"] == "throttled" and len(server["log"]) == 1


@pytest.mark.parametrize("code", [401, 404, 500])
def test_non_success_is_inconclusive_stops_and_resolves_nothing(client, api, server, code):
    check(client, api)
    server["log"].clear()
    server["status"] = code
    result = check(client, api).json()["result"]
    assert result["outcome"] == "inconclusive" and len(server["log"]) == 1
    assert findings(client)[0]["status"] == "open"


def test_adding_a_limit_resolves_the_finding(client, api, server):
    check(client, api)
    server["log"].clear()
    server["limit"] = 5
    assert check(client, api).json()["result"]["resolved"] == 1 and findings(client)[0]["status"] == "fixed"


def test_volume_is_capped_and_methods_are_restricted(client, api, server):
    assert check(client, api, requests=51).status_code == 422
    assert check(client, api, requests=1).status_code == 422
    assert engine.run(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200))), "http://r.test",
                      "GET", "/items", requests=10_000, spread=0).sent == engine.MAX_REQUESTS  # fmt: skip
    post = client.post(f"/apis/{api}/rate-limit/test", json={"endpoint_id": endpoint(client, api, "POST")})
    assert post.status_code == 422 and server["log"] == []


def test_identity_is_used_and_its_secret_redacted(client, api, server):
    ident = client.post(f"/apis/{api}/test-identities", json={"label": "A", "secret": "tok-secret-1"}).json()["id"]
    check(client, api, identity_id=ident)
    assert server["log"][0].headers["authorization"] == "Bearer tok-secret-1"
    f = findings(client)[0]
    assert "tok-secret-1" not in client.get(f"/findings/{f['id']}").text


def test_cooldown_stops_repeated_bursts(client, api, server, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_cooldown_seconds", 60)
    assert check(client, api).status_code == 200
    server["log"].clear()
    assert check(client, api).status_code == 429 and server["log"] == []


def test_unauthorized_api_and_foreign_ids_send_nothing(client, api, server):
    other = client.post("/apis", json={"name": "U", "base_url": "http://u.test"}).json()["id"]
    client.post(f"/apis/{other}/endpoints", json={"path": "/x", "method": "GET"})
    assert client.post(f"/apis/{other}/rate-limit/test", json={"endpoint_id": endpoint(client, other)}).status_code == 403
    assert client.post(f"/apis/{api}/rate-limit/test", json={"endpoint_id": endpoint(client, other)}).status_code == 404
    assert check(client, api, identity_id=999).status_code == 404
    assert server["log"] == []


def test_scan_module_is_off_by_default_and_reuses_the_saved_target(client, api, server):
    run = client.post(f"/apis/{api}/scans", json={}).json()
    assert "ratelimit" not in run["modules"]
    skipped = client.post(f"/apis/{api}/scans", json={"modules": ["ratelimit"]}).json()
    assert skipped["results"][0]["status"] == "skipped"
    check(client, api, requests=12)
    server["log"].clear()
    run = client.post(f"/apis/{api}/scans", json={"modules": ["ratelimit"]}).json()
    assert run["results"][0]["status"] == "ok" and len(server["log"]) == 12


def test_tenant_scoped_and_audited(anon_client, client, api, server, register_user):
    check(client, api)
    assert "ratelimit.run" in [e["action"] for e in client.get("/audit-logs").json()["items"]]
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.get(f"/apis/{api}/rate-limit", headers=oh).status_code == 404
