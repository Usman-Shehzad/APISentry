import httpx
import pytest

from app.main import app
from app.modules.findings.models import Finding
from app.modules.openapi.fetch import get_http_client

# Two identities' tokens; the mock server maps each token to the one object its owner may read.
OWNED = {"tokA": "/v1/vehicle/AAA/location", "tokB": "/v1/vehicle/BBB/location"}


@pytest.fixture()
def target(monkeypatch):
    """Mock API. mode 'secure' enforces ownership; 'bola' returns the owner's data to anyone;
    'generic' returns a different 200 body to non-owners. Returns the request log."""
    monkeypatch.setattr("app.modules.bola.service.engine.PAUSE_SECONDS", 0)
    state = {"mode": "secure"}
    seen: list[httpx.Request] = []

    def who(req):
        auth = req.headers.get("authorization", "")
        return auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else None

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        token = who(req)
        path = req.url.path
        owner_data = {"vehicle": path, "lat": 37.7, "lng": -84.3, "owner_token": "the-owner"}
        if token is None:
            return httpx.Response(401)
        if OWNED.get(token) == path:  # the caller owns this exact object
            return httpx.Response(200, json=owner_data)
        if state["mode"] == "secure":
            return httpx.Response(403)
        if state["mode"] == "bola":
            return httpx.Response(200, json=owner_data)  # leaks the owner's data
        return httpx.Response(200, json={"message": "nothing here for you"})  # generic 200

    def override():
        with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    state["seen"] = seen
    return state


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "Fleet", "base_url": "http://fleet.test/v1", "authorized": True}).json()["id"]
    a = client.post(f"/apis/{api_id}/test-identities", json={"label": "User A", "secret": "tokA"}).json()
    b = client.post(f"/apis/{api_id}/test-identities", json={"label": "User B", "secret": "tokB"}).json()
    ref_a = client.post(f"/apis/{api_id}/object-refs", json={"owner_identity_id": a["id"], "label": "A's car", "path": "/vehicle/AAA/location"}).json()
    return {"id": api_id, "a": a["id"], "b": b["id"], "ref_a": ref_a["id"]}


def run(client, api):
    return client.post(f"/apis/{api['id']}/bola-test")


def test_secure_api_has_no_findings(client, api, target):
    r = run(client, api)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s == {"tested_objects": 1, "comparisons": 1, "no_baseline": 0, "unreachable": 0, "findings": 0, "created": 0, "resolved": 0}
    assert client.get("/findings").json()["total"] == 0


def test_bola_is_detected_as_confirmed_likely_with_evidence(client, api, target):
    target["mode"] = "bola"
    s = run(client, api).json()
    assert s["findings"] == 1 and s["created"] == 1
    (item,) = client.get("/findings", params={"check_id": "bola.cross_user_access"}).json()["items"]
    assert item["severity"] == "high" and item["owasp_category"] == "API1:2023" and "confirmed-likely" in item["title"]
    detail = client.get(f"/findings/{item['id']}").json()
    labels = [e["account_context"] for e in detail["evidence"]]
    assert "User A" in labels and "User B" in labels
    assert detail["evidence"][0]["response_status"] == 200 and detail["evidence"][1]["response_status"] == 200


def test_generic_200_is_needs_review_not_confirmed(client, api, target):
    target["mode"] = "generic"
    s = run(client, api).json()
    assert s["findings"] == 1
    (item,) = client.get("/findings").json()["items"]
    assert item["severity"] == "medium" and "needs-review" in item["title"]


def test_only_safe_methods_and_identity_headers_are_sent(client, api, target):
    target["mode"] = "bola"
    run(client, api)
    assert {r.method for r in target["seen"]} == {"GET"}
    assert all(r.url.path == "/v1/vehicle/AAA/location" for r in target["seen"])
    # One baseline (A) + one attack (B).
    tokens = sorted(r.headers["authorization"] for r in target["seen"])
    assert tokens == ["Bearer tokA", "Bearer tokB"]


def test_fixing_the_server_resolves_the_finding(client, api, target, db_session):
    target["mode"] = "bola"
    run(client, api)
    assert db_session.query(Finding).filter_by(check_id="bola.cross_user_access").count() == 1
    target["mode"] = "secure"
    s = run(client, api).json()
    assert s["findings"] == 0 and s["resolved"] == 1
    assert {f.status for f in db_session.query(Finding)} == {"fixed"}


def test_rerun_is_idempotent(client, api, target):
    target["mode"] = "bola"
    run(client, api)
    again = run(client, api).json()
    assert again["created"] == 0 and again["findings"] == 1


def test_object_only_owner_can_baseline_is_skipped(client, api, target):
    # An object nobody owns: the owner (A) also gets 403, so there is no baseline and nothing is compared.
    client.post(f"/apis/{api['id']}/object-refs", json={"owner_identity_id": api["a"], "label": "ghost", "path": "/vehicle/ZZZ/location"})
    s = run(client, api).json()
    assert s["no_baseline"] == 1 and s["tested_objects"] == 1  # only A's real object established a baseline


def test_requires_two_identities_and_an_object(client, target):
    api_id = client.post("/apis", json={"name": "N", "base_url": "http://n.test", "authorized": True}).json()["id"]
    assert client.post(f"/apis/{api_id}/bola-test").status_code == 422  # no identities
    a = client.post(f"/apis/{api_id}/test-identities", json={"label": "A", "secret": "s"}).json()
    assert client.post(f"/apis/{api_id}/bola-test").status_code == 422  # only one identity
    client.post(f"/apis/{api_id}/test-identities", json={"label": "B", "secret": "s2"})
    assert client.post(f"/apis/{api_id}/bola-test").status_code == 422  # no objects
    client.post(f"/apis/{api_id}/object-refs", json={"owner_identity_id": a["id"], "label": "x", "path": "/x"})
    assert client.post(f"/apis/{api_id}/bola-test").status_code == 200


def test_refuses_unauthorized_api_and_sends_no_traffic(client, target):
    api_id = client.post("/apis", json={"name": "U", "base_url": "http://u.test"}).json()["id"]
    a = client.post(f"/apis/{api_id}/test-identities", json={"label": "A", "secret": "s"}).json()
    client.post(f"/apis/{api_id}/test-identities", json={"label": "B", "secret": "s2"})
    client.post(f"/apis/{api_id}/object-refs", json={"owner_identity_id": a["id"], "label": "x", "path": "/x"})
    assert client.post(f"/apis/{api_id}/bola-test").status_code == 403
    assert target["seen"] == []


def test_object_ref_owner_must_belong_to_the_api(client, api):
    other = client.post("/apis", json={"name": "Other", "base_url": "http://o.test"}).json()["id"]
    other_a = client.post(f"/apis/{other}/test-identities", json={"label": "A", "secret": "s"}).json()
    r = client.post(f"/apis/{api['id']}/object-refs", json={"owner_identity_id": other_a["id"], "label": "x", "path": "/x"})
    assert r.status_code == 422


def test_roles_tenancy_and_audit(anon_client, client, api, target, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    target["mode"] = "bola"
    run(client, api)
    top = client.get("/audit-logs", params={"category": "bola"}).json()["items"][0]
    assert top["action"] == "bola.run" and top["details"]["findings"] == 1

    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    vh = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.post(f"/apis/{api['id']}/bola-test", headers=vh).status_code == 403  # viewer
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/apis/{api['id']}/bola-test", headers=oh).status_code == 404  # other tenant
