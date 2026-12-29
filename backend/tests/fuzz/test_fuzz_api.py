import json

import pytest


@pytest.fixture()
def api(client, target, spec):
    api_id = client.post("/apis", json={"name": "F", "base_url": target.url, "authorized": True}).json()["id"]
    up = client.post(f"/apis/{api_id}/spec/upload", files={"file": ("s.json", json.dumps(spec), "application/json")})
    assert up.status_code == 200, up.text
    return api_id


def run(client, api, **kw):
    kw.setdefault("examples", 5)
    kw.setdefault("budget_seconds", 10)
    return client.post(f"/apis/{api}/fuzz-test", json=kw)


def fuzz_findings(client):
    items = client.get("/findings", params={"limit": 100}).json()["items"]
    return [f for f in items if f["check_id"].startswith("fuzz.")]


def test_reports_a_500_with_a_reproducible_request(client, api, target):
    r = run(client, api)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["findings"] >= 1 and body["created"] >= 1 and body["sent_as"] == "anonymously"
    crash = [f for f in fuzz_findings(client) if f["check_id"] == "fuzz.server_error"]
    assert crash and crash[0]["path"] == "/crash"
    detail = client.get(f"/findings/{crash[0]['id']}").json()
    assert "curl" in json.dumps(detail["evidence"])


def test_rerun_does_not_duplicate_and_never_auto_resolves(client, api, target):
    run(client, api)
    before = {f["id"] for f in fuzz_findings(client)}
    target.crash = False
    second = run(client, api).json()
    assert {f["id"] for f in fuzz_findings(client)} >= before
    assert all(f["status"] == "open" for f in fuzz_findings(client) if f["id"] in before)
    assert second["created"] <= 1  # nothing re-created for the same operation + kind


def test_only_read_only_methods_are_sent(client, api, target):
    run(client, api)
    assert {m for m, _, _ in target.log} <= {"GET", "HEAD"}


def test_sends_the_chosen_identity(client, api, target):
    ident = client.post(f"/apis/{api}/test-identities", json={"label": "A", "secret": "tok-a"}).json()["id"]
    assert run(client, api, identity_id=ident).json()["sent_as"] == "as A"
    assert any(auth and "tok-a" in auth for _, _, auth in target.log)
    assert run(client, api, identity_id=9999).status_code == 404


def test_guards(client, target):
    other = client.post("/apis", json={"name": "U", "base_url": target.url}).json()["id"]
    assert run(client, other).status_code == 403
    nospec = client.post("/apis", json={"name": "N", "base_url": target.url, "authorized": True}).json()["id"]
    assert run(client, nospec).status_code == 422
    assert client.post(f"/apis/{nospec}/fuzz-test", json={"examples": 1000}).status_code == 422
    assert client.post(f"/apis/{nospec}/fuzz-test", json={"budget_seconds": 1}).status_code == 422
    assert target.log == []  # nothing was sent for any refused request


def test_external_refs_are_refused(client, target, spec):
    spec["paths"]["/shape"]["get"]["responses"]["200"]["content"]["application/json"]["schema"] = {
        "$ref": "http://169.254.169.254/schema.json"
    }
    api_id = client.post("/apis", json={"name": "R", "base_url": target.url, "authorized": True}).json()["id"]
    client.post(f"/apis/{api_id}/spec/upload", files={"file": ("s.json", json.dumps(spec), "application/json")})
    assert run(client, api_id).status_code == 422
    assert target.log == []


def test_concurrent_run_is_rejected(client, api, target):
    from app.modules.fuzz import service

    service._running.add(api)
    try:
        assert run(client, api).status_code == 409
    finally:
        service._running.discard(api)
    assert run(client, api).status_code == 200  # lock released after a normal run


def test_scan_module_is_off_by_default_and_runs_when_asked(client, api, target):
    default = client.post(f"/apis/{api}/scans", json={"modules": ["spec"]}).json()
    assert "fuzz" not in default["modules"]
    from app.modules.scans.schemas import DEFAULT_MODULES

    assert "fuzz" not in DEFAULT_MODULES
    assert target.log == []
    ran = client.post(f"/apis/{api}/scans", json={"modules": ["fuzz"]}).json()
    res = {r["module"]: r for r in ran["results"]}
    assert res["fuzz"]["status"] == "ok" and res["fuzz"]["summary"]["findings"] >= 1


def test_scan_module_skips_without_a_spec(client, target):
    api_id = client.post("/apis", json={"name": "N", "base_url": target.url, "authorized": True}).json()["id"]
    ran = client.post(f"/apis/{api_id}/scans", json={"modules": ["fuzz"]}).json()
    assert {r["module"]: r["status"] for r in ran["results"]}["fuzz"] == "skipped"


def test_audited_and_tenant_scoped(anon_client, client, api, target, register_user):
    run(client, api)
    assert "fuzz.run" in [e["action"] for e in client.get("/audit-logs").json()["items"]]
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/apis/{api}/fuzz-test", json={}, headers=oh).status_code == 404
