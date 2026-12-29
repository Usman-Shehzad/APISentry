import httpx
import pytest

from app.core.config import settings
from app.main import app
from app.modules.openapi.fetch import get_http_client
from app.modules.zap import engine

ALERTS = [
    {"pluginId": "10020", "alert": "Missing Anti-clickjacking Header", "risk": "Medium", "confidence": "Medium",
     "url": "http://t.test/v1/users", "method": "GET", "param": "x-frame-options", "description": "No header.",
     "solution": "Set X-Frame-Options.", "cweid": "1021", "evidence": ""},
    {"pluginId": "10020", "alert": "Missing Anti-clickjacking Header", "risk": "Medium", "confidence": "Medium",
     "url": "http://t.test/v1/users", "method": "GET", "param": "x-frame-options"},  # duplicate
    {"pluginId": "10096", "alert": "Timestamp Disclosure", "risk": "Low", "confidence": "Low", "url": "http://t.test/v1/orders",
     "method": "GET", "evidence": "1700000000"},
    {"pluginId": "10027", "alert": "Info", "risk": "Informational", "confidence": "Medium", "url": "http://t.test/v1/a"},
    {"pluginId": "1", "alert": "Other host", "risk": "High", "confidence": "High", "url": "http://evil.test/v1/x"},
    {"pluginId": "2", "alert": "Outside prefix", "risk": "High", "confidence": "High", "url": "http://t.test/v10/x"},
    {"pluginId": "3", "alert": "FP", "risk": "High", "confidence": "False Positive", "url": "http://t.test/v1/fp"},
]


class FakeZap:
    def __init__(self, spider_polls=(100,), pscan=(0,), alerts=None, key_ok=True):
        self.log, self.alerts, self.key_ok = [], ALERTS if alerts is None else alerts, key_ok
        self.spider, self.pscan = list(spider_polls), list(pscan)

    def __call__(self, req: httpx.Request) -> httpx.Response:
        p, q = req.url.path, dict(req.url.params)
        self.log.append((p, q))
        if self.key_ok is False or (self.key_ok and q.get("apikey") != "k"):
            return httpx.Response(400, json={"code": "bad_api_key"})
        if p == "/JSON/spider/action/scan/":
            return httpx.Response(200, json={"scan": "7"})
        if p == "/JSON/spider/view/status/":
            return httpx.Response(200, json={"status": str(self.spider.pop(0) if len(self.spider) > 1 else self.spider[0])})
        if p == "/JSON/pscan/view/recordsToScan/":
            return httpx.Response(200, json={"recordsToScan": str(self.pscan.pop(0) if len(self.pscan) > 1 else self.pscan[0])})
        if p == "/JSON/spider/view/results/":
            return httpx.Response(200, json={"results": ["http://t.test/v1/users", "http://t.test/v1/orders"]})
        if p == "/JSON/core/view/alerts/":
            return httpx.Response(200, json={"alerts": self.alerts})
        return httpx.Response(200, json={})


def client_for(fake):
    return httpx.Client(transport=httpx.MockTransport(fake))


def run(fake, **kw):
    kw.setdefault("sleep", lambda s: None)
    return engine.run(client_for(fake), "http://zap:8080", "k", "http://t.test/v1", **kw)


def test_maps_alerts_to_findings_in_scope_only():
    r = run(FakeZap())
    titles = {d.title: d for d in r.drafts}
    assert set(titles) == {"Missing Anti-clickjacking Header (ZAP)", "Timestamp Disclosure (ZAP)", "Info (ZAP)"}
    d = titles["Missing Anti-clickjacking Header (ZAP)"]
    assert (d.severity, d.owasp_category, d.path, d.method) == ("medium", "API8:2023", "/v1/users", "GET")
    assert d.remediation == "Set X-Frame-Options." and "CWE-1021" in d.description
    assert titles["Info (ZAP)"].severity == "info"
    assert r.alerts == len(ALERTS) and r.urls_found == 2 and r.stopped is None


def test_only_spider_and_passive_endpoints_are_used_never_active_scan():
    fake = FakeZap()
    run(fake)
    paths = {p for p, _ in fake.log}
    assert not any("ascan" in p or "attack" in p for p in paths)
    scan = next(q for p, q in fake.log if p == "/JSON/spider/action/scan/")
    assert scan["url"] == "http://t.test/v1" and scan["subtreeOnly"] == "true" and scan["maxChildren"] == "50"


def test_waits_for_spider_and_passive_scan():
    fake = FakeZap(spider_polls=(10, 50, 100), pscan=(5, 2, 0))
    run(fake)
    assert sum(p == "/JSON/spider/view/status/" for p, _ in fake.log) == 3
    assert sum(p == "/JSON/pscan/view/recordsToScan/" for p, _ in fake.log) == 3


def test_budget_stops_the_spider():
    t = [0.0]
    fake = FakeZap(spider_polls=(10,))
    r = run(fake, budget=30, sleep=lambda s: t.__setitem__(0, t[0] + 20), clock=lambda: t[0])
    assert r.stopped == "time budget" and any(p == "/JSON/spider/action/stop/" for p, _ in fake.log)


def test_zap_errors_are_reported():
    with pytest.raises(engine.ZapError, match="bad_api_key"):
        run(FakeZap(key_ok=False))
    boom = httpx.Client(transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("x"))))
    with pytest.raises(engine.ZapError):
        engine.run(boom, "http://zap:8080", "k", "http://t.test/v1")


# --- API / scan module -----------------------------------------------------------------------


@pytest.fixture()
def zap(monkeypatch):
    monkeypatch.setattr(settings, "zap_url", "http://zap:8080")
    monkeypatch.setattr(settings, "zap_api_key", "k")
    monkeypatch.setattr(engine, "POLL_SECONDS", 0)
    fake = FakeZap()

    def override():
        with client_for(fake) as c:
            yield c

    app.dependency_overrides[get_http_client] = override
    return fake


@pytest.fixture()
def api(client):
    return client.post("/apis", json={"name": "Z", "base_url": "http://t.test/v1", "authorized": True}).json()["id"]


def go(client, api, **kw):
    return client.post(f"/apis/{api}/zap-scan", json=kw)


def test_scan_creates_findings_and_is_idempotent(client, api, zap):
    r = go(client, api)
    assert r.status_code == 200, r.text
    assert r.json()["findings"] == 3 and r.json()["created"] == 3
    assert go(client, api).json()["created"] == 0
    items = client.get("/findings", params={"limit": 100}).json()["items"]
    assert {f["check_id"] for f in items} == {"zap.10020", "zap.10096", "zap.10027"}


def test_guards(client, api, zap, monkeypatch):
    other = client.post("/apis", json={"name": "U", "base_url": "http://u.test"}).json()["id"]
    assert go(client, other).status_code == 403
    assert go(client, api, budget_seconds=1).status_code == 422
    from app.modules.zap import service

    service._running.add(api)
    assert go(client, api).status_code == 409
    service._running.discard(api)
    monkeypatch.setattr(zap, "key_ok", False)
    assert go(client, api).status_code == 502
    monkeypatch.setattr(settings, "zap_url", "")
    assert go(client, api).status_code == 422


def test_scan_module_off_by_default_skips_when_unconfigured(client, api, zap, monkeypatch):
    from app.modules.scans.schemas import DEFAULT_MODULES

    assert "zap" not in DEFAULT_MODULES
    ran = client.post(f"/apis/{api}/scans", json={"modules": ["zap"]}).json()
    assert ran["results"][0]["status"] == "ok" and ran["results"][0]["summary"]["findings"] == 3
    monkeypatch.setattr(settings, "zap_url", "")
    ran = client.post(f"/apis/{api}/scans", json={"modules": ["zap"]}).json()
    assert ran["results"][0]["status"] == "skipped"


def test_audited_and_tenant_scoped(anon_client, client, api, zap, register_user):
    go(client, api)
    assert "zap.run" in [e["action"] for e in client.get("/audit-logs").json()["items"]]
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/apis/{api}/zap-scan", json={}, headers=oh).status_code == 404
