import httpx
import jwt
import pytest

from app.main import app
from app.modules.findings.models import Finding
from app.modules.openapi.fetch import get_http_client

KEY = "k" * 40


def good_token(**extra):
    import time

    return jwt.encode({"sub": "42", "exp": int(time.time()) + 900, **extra}, KEY, "HS256")


@pytest.fixture()
def server(monkeypatch):
    """Mock target for GET /me. mode: 'strict' validates tokens properly, 'lax' accepts any bearer, 'public' needs none."""
    state = {"mode": "strict"}
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        header = request.headers.get("authorization", "")
        if state["mode"] == "public":
            return httpx.Response(200, json={"ok": True})
        if not header.startswith("Bearer "):
            return httpx.Response(401)
        if state["mode"] == "lax":
            return httpx.Response(200, json={"me": "anyone"})
        try:
            jwt.decode(header[7:], KEY, algorithms=["HS256"])
        except jwt.PyJWTError:
            return httpx.Response(401)
        return httpx.Response(200, json={"me": "42"})

    def override():
        with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    state["seen"] = seen
    return state


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "T", "base_url": "http://target.test", "authorized": True}).json()["id"]
    ep = client.post(f"/apis/{api_id}/endpoints", json={"path": "/me", "method": "GET", "auth_required": True}).json()
    post = client.post(f"/apis/{api_id}/endpoints", json={"path": "/orders", "method": "POST"}).json()
    return {"id": api_id, "get": ep["id"], "post": post["id"]}


def analyze(client, api, token, endpoint=None):
    body = {"token": token}
    if endpoint:
        body["endpoint_id"] = endpoint
    return client.post(f"/apis/{api['id']}/jwt-analysis", json=body)


def test_static_analysis_needs_no_traffic_and_works_on_unauthorized_apis(client, server):
    api_id = client.post("/apis", json={"name": "U", "base_url": "http://target.test"}).json()["id"]
    r = client.post(f"/apis/{api_id}/jwt-analysis", json={"token": good_token(password="hunter2", email="a@b.io")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tamper_status"] == "not_run" and server["seen"] == []
    assert body["claims"]["password"] == "[redacted]" and body["claims"]["sub"] == "42"
    assert {i["check_id"] for i in body["issues"]} >= {"jwt.sensitive_claims", "jwt.pii_claims"}


def test_token_is_never_stored(client, server, api, db_session):
    token = good_token(password="hunter2")
    analyze(client, api, token)
    from app.modules.findings.models import Evidence

    dump = " ".join(
        str(v) for row in [*db_session.query(Finding), *db_session.query(Evidence)] for v in vars(row).values()
    )
    assert token not in dump and token.split(".")[1] not in dump and "hunter2" not in dump


def test_strict_server_rejects_every_tampered_token(client, server, api):
    r = analyze(client, api, good_token(), api["get"])
    body = r.json()
    assert body["tamper_status"] == "done"
    assert [t["name"] for t in body["tamper"]] == ["alg=none", "tampered payload", "wrong signature"]
    assert not any(t["accepted"] for t in body["tamper"])
    assert not [i for i in body["issues"] if i["severity"] == "critical"]


def test_lax_server_is_flagged_with_evidence(client, server, api):
    server["mode"] = "lax"
    body = analyze(client, api, good_token(), api["get"]).json()
    assert body["tamper_status"] == "done" and all(t["accepted"] for t in body["tamper"])
    items = client.get("/findings", params={"check_id": "jwt.signature_not_verified"}).json()["items"]
    (item,) = items
    assert (item["severity"], item["method"], item["path"]) == ("critical", "GET", "/me")
    detail = client.get(f"/findings/{item['id']}").json()
    assert detail["evidence"][0]["response_status"] == 200 and detail["evidence"][0]["account_context"] == "tampered token"
    assert "eyJ" not in str(detail)  # tokens in evidence are redacted


def test_fixing_the_server_resolves_tamper_findings_on_rerun(client, server, api, db_session):
    server["mode"] = "lax"
    analyze(client, api, good_token(), api["get"])
    server["mode"] = "strict"
    again = analyze(client, api, good_token(), api["get"]).json()
    assert again["resolved"] == 3
    assert {f.status for f in db_session.query(Finding).filter(Finding.check_id.like("jwt.%accepted") | (Finding.check_id == "jwt.signature_not_verified"))} == {"fixed"}


def test_public_endpoint_is_inconclusive_not_a_false_positive(client, server, api):
    server["mode"] = "public"
    body = analyze(client, api, good_token(), api["get"]).json()
    assert body["tamper_status"] == "inconclusive_public" and body["tamper"] == []
    assert client.get("/findings", params={"check_id": "jwt.signature_not_verified"}).json()["total"] == 0


def test_rejected_genuine_token_is_inconclusive(client, server, api):
    other = jwt.encode({"sub": "1", "exp": 9999999999}, "someone-elses-key" * 3, "HS256")
    assert analyze(client, api, other, api["get"]).json()["tamper_status"] == "inconclusive_baseline"


def test_unreachable_target(client, api):
    def boom(_r):
        raise httpx.ConnectError("down")

    def override():
        with httpx.Client(transport=httpx.MockTransport(boom)) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    assert analyze(client, api, good_token(), api["get"]).json()["tamper_status"] == "unreachable"


def test_tamper_tests_require_authorization_and_safe_endpoints(client, server, api):
    api_id = client.post("/apis", json={"name": "N", "base_url": "http://target.test"}).json()["id"]
    ep = client.post(f"/apis/{api_id}/endpoints", json={"path": "/me", "method": "GET"}).json()["id"]
    r = client.post(f"/apis/{api_id}/jwt-analysis", json={"token": good_token(), "endpoint_id": ep})
    assert r.status_code == 403 and server["seen"] == []
    assert analyze(client, api, good_token(), api["post"]).status_code == 422  # never POST
    assert analyze(client, api, good_token(), 99999).status_code == 422


def test_endpoint_of_another_api_is_refused(client, server, api):
    other = client.post("/apis", json={"name": "O", "base_url": "http://other.test", "authorized": True}).json()["id"]
    foreign = client.post(f"/apis/{other}/endpoints", json={"path": "/x", "method": "GET"}).json()["id"]
    assert analyze(client, api, good_token(), foreign).status_code == 422


def test_bad_tokens_are_422_and_never_500(client, server, api):
    for bad in ["not-a-jwt-at-all", "a.b.c", "e30.bm90anNvbg.sigxxxxx"]:
        assert analyze(client, api, bad).status_code == 422
    assert client.post(f"/apis/{api['id']}/jwt-analysis", json={"token": "x" * 9000}).status_code == 422


def test_roles_tenancy_and_audit(anon_client, client, api, server, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    assert analyze(client, api, good_token()).status_code == 200
    top = client.get("/audit-logs", params={"category": "jwt"}).json()["items"][0]
    assert top["action"] == "jwt.analyzed" and "eyJ" not in str(top)

    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    h = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.post(f"/apis/{api['id']}/jwt-analysis", json={"token": good_token()}, headers=h).status_code == 403

    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/apis/{api['id']}/jwt-analysis", json={"token": good_token()}, headers=oh).status_code == 404
