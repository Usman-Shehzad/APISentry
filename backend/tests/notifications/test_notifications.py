import json

import httpx
import pytest

from app.core.config import settings
from app.modules.findings import service as findings
from app.modules.findings.schemas import FindingDraft
from app.modules.inventory.models import Api
from app.modules.notifications import guard, senders, service
from app.modules.notifications.models import NotificationChannel, NotificationDelivery
from app.modules.scans import service as scans
from app.modules.scans.schemas import ModuleResult

SLACK = "https://hooks.slack.com/services/T00/B00/s3cr3t-path"
HOOK = "https://hooks.example.com/in/abc123"


@pytest.fixture(autouse=True)
def network(monkeypatch):
    """No real network: fixed DNS, a recording HTTP transport and a fake SMTP server."""
    state = {"requests": [], "mail": [], "status": 200}
    hosts = {"hooks.slack.com": "93.184.216.34", "hooks.example.com": "93.184.216.34", "evil.internal": "10.0.0.5"}
    monkeypatch.setattr(guard, "_resolve", lambda host, port: [hosts.get(host, host)])

    def handler(req):
        state["requests"].append(req)
        return httpx.Response(state["status"])

    monkeypatch.setattr(service, "make_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))

    class FakeSMTP:
        def __init__(self, *a, **k): ...
        def __enter__(self):
            return self

        def __exit__(self, *a): ...
        def starttls(self): ...
        def login(self, *a): ...
        def send_message(self, mail):
            state["mail"].append(mail)

    monkeypatch.setattr(senders.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "smtp_host", "smtp.test")
    return state


@pytest.fixture()
def api(client):
    return client.post("/apis", json={"name": "Shop", "base_url": "http://shop.test", "authorized": True}).json()["id"]


@pytest.fixture()
def found(monkeypatch):
    """The auth module 'finds' one issue per (name, severity) the test adds."""
    present: dict[str, str] = {}

    def runner(db, api, _client):
        for name, sev in present.items():
            findings.record_finding(db, api, FindingDraft(check_id="auth.fake", title=name, description="d",
                                                          severity=sev, discriminator=name))  # fmt: skip
        db.commit()
        return ModuleResult(module="auth", status="ok")

    monkeypatch.setitem(scans._RUNNERS, "auth", runner)
    return present


def channel(client, kind="slack", target=SLACK, **kw):
    r = client.post("/notifications/channels", json={"name": kind, "kind": kind, "target": target, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def scan(db, api_id):
    return scans.run_scan(db, db.get(Api, api_id), httpx.Client(), ["auth"], None)


def deliveries(client):
    return client.get("/notifications/deliveries").json()


def test_new_critical_finding_posts_one_slack_message_and_one_email(client, api, db_session, found, network):
    channel(client)
    channel(client, "email", "sec@example.com, ops@example.com")
    found["Token leak"] = "critical"
    scan(db_session, api)
    assert len(network["requests"]) == 1 and len(network["mail"]) == 1
    assert "Token leak" in json.loads(network["requests"][0].content)["text"]
    mail = network["mail"][0]
    assert mail["To"] == "sec@example.com, ops@example.com" and "1 new finding(s) on Shop" in mail["Subject"]
    assert {d["status"] for d in deliveries(client)} == {"sent"}


def test_nothing_is_sent_below_threshold_or_when_nothing_changed(client, api, db_session, found, network):
    channel(client, min_severity="high")
    found["Minor"] = "low"
    scan(db_session, api)
    assert network["requests"] == [] and deliveries(client) == []
    found["Major"] = "high"
    scan(db_session, api)
    scan(db_session, api)  # still open, not new
    assert len(network["requests"]) == 1


def test_regression_event(client, api, db_session, found, network):
    channel(client, events=["regression"])
    found["Back"] = "high"
    scan(db_session, api)
    assert network["requests"] == []  # new, but this channel only wants regressions
    f = client.get("/findings").json()["items"][0]
    client.patch(f"/findings/{f['id']}", json={"status": "fixed"})
    scan(db_session, api)
    assert len(network["requests"]) == 1 and "Regressed" in json.loads(network["requests"][0].content)["text"]


def test_scan_failed_event(client, api, db_session, monkeypatch, network):
    channel(client, events=["scan_failed"])

    def broken(db, a, c):
        return ModuleResult(module="auth", status="failed", message="Could not reach http://shop.test")

    monkeypatch.setitem(scans._RUNNERS, "auth", broken)
    scan(db_session, api)
    assert "Scan failed on Shop" in json.loads(network["requests"][0].content)["text"]


def test_api_filter_and_disabled_channels(client, api, db_session, found, network):
    other = client.post("/apis", json={"name": "Other", "base_url": "http://o.test"}).json()["id"]
    channel(client, api_ids=[other])
    channel(client, enabled=False)
    found["X"] = "critical"
    scan(db_session, api)
    assert network["requests"] == []


def test_webhook_is_signed_and_pinned_to_the_checked_address(client, api, db_session, found, network):
    created = channel(client, "webhook", HOOK)
    secret = created["signing_secret"]
    assert secret
    found["X"] = "critical"
    scan(db_session, api)
    req = network["requests"][0]
    assert req.url.host == "93.184.216.34" and req.headers["host"] == "hooks.example.com"
    assert req.headers["x-apisentry-signature"] == senders.signature(secret, req.headers["x-apisentry-timestamp"], req.content)
    assert json.loads(req.content)["new"][0]["title"] == "X"


def test_secrets_and_urls_are_encrypted_and_never_returned(client, db_session):
    created = channel(client, "webhook", HOOK, secret="my-own-signing-secret-123")
    assert created["signing_secret"] is None and created["target_hint"] == "hooks.example.com"
    listed = client.get("/notifications/channels").text
    assert "abc123" not in listed and "my-own-signing" not in listed
    row = db_session.query(NotificationChannel).one()
    assert "abc123" not in row.target_encrypted and "my-own" not in row.secret_encrypted
    assert channel(client, "email", "person@example.com")["target_hint"] == "p***@example.com"


@pytest.mark.parametrize(
    "kind,target",
    [
        ("webhook", "http://hooks.example.com/x"),
        ("webhook", "https://evil.internal/x"),
        ("webhook", "https://127.0.0.1/x"),
        ("webhook", "https://169.254.169.254/latest/meta-data"),
        ("webhook", "https://[::1]/x"),
        ("webhook", "https://user:pw@hooks.example.com/x"),
        ("webhook", "ftp://hooks.example.com/x"),
        ("slack", "https://hooks.example.com/services/x"),
        ("email", "not-an-address"),
    ],
)
def test_unsafe_or_invalid_targets_are_rejected(client, kind, target):
    r = client.post("/notifications/channels", json={"name": "n", "kind": kind, "target": target})
    assert r.status_code == 422, (target, r.text)


def test_address_is_rechecked_when_sending(client, api, db_session, found, network, monkeypatch):
    channel(client, "webhook", HOOK)
    monkeypatch.setattr(guard, "_resolve", lambda host, port: ["10.1.1.1"])  # DNS now points inward
    found["X"] = "critical"
    scan(db_session, api)
    assert network["requests"] == [] and deliveries(client)[0]["status"] == "failed"
    assert "private" in deliveries(client)[0]["error"]


def test_a_failing_destination_is_recorded_and_does_not_break_the_scan(client, api, db_session, found, network):
    channel(client)
    network["status"] = 500
    found["X"] = "critical"
    run = scan(db_session, api)
    assert run.status == "completed"
    d = deliveries(client)[0]
    assert d["status"] == "failed" and d["error"] == "The destination answered HTTP 500" and "s3cr3t" not in str(d)


def test_redelivery_does_not_alert_twice(client, api, db_session, found, network):
    channel(client)
    found["X"] = "critical"
    run = scan(db_session, api)
    service.after_scan(db_session, run)
    assert len(network["requests"]) == 1 and len(deliveries(client)) == 1


def test_queued_mode_retries_then_gives_up(client, api, db_session, found, network, monkeypatch):
    from app import worker

    queued: list[int] = []
    monkeypatch.setattr(settings, "scan_executor", "celery")
    monkeypatch.setattr(worker.send_notification, "apply_async", lambda args, **kw: queued.append(args[0]))
    channel(client)
    found["X"] = "critical"
    scan(db_session, api)
    assert len(queued) == 1 and network["requests"] == []
    network["status"] = 503
    for attempt in (1, 2, 3):
        d = service.deliver(db_session, queued[0], service.make_client())
        assert d.attempts == attempt and d.status == ("failed" if attempt == 3 else "pending")
    service.deliver(db_session, queued[0], service.make_client())
    assert len(network["requests"]) == 3  # a finished delivery is never resent


def test_send_test_button_and_missing_smtp(client, network, monkeypatch):
    ch = channel(client, "email", "a@example.com")
    assert client.post(f"/notifications/channels/{ch['id']}/test").json()["status"] == "sent"
    monkeypatch.setattr(settings, "smtp_host", "")
    d = client.post(f"/notifications/channels/{ch['id']}/test").json()
    assert d["status"] == "failed" and "SMTP_HOST" in d["error"]


def test_slack_text_cannot_inject_mentions(client, api, db_session, found, network):
    channel(client)
    found["<!channel> pwned"] = "critical"
    scan(db_session, api)
    text = json.loads(network["requests"][0].content)["text"]
    assert "<!channel>" not in text and "&lt;!channel&gt;" in text


def test_update_delete_audit_and_roles(anon_client, client, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    ch = channel(client)
    updated = client.patch(f"/notifications/channels/{ch['id']}", json={"enabled": False, "min_severity": "low"}).json()
    assert updated["enabled"] is False and updated["min_severity"] == "low"
    body = register_user("an@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.analyst)
    ah = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.get("/notifications/channels", headers=ah).status_code == 403
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.delete(f"/notifications/channels/{ch['id']}", headers=oh).status_code == 404
    assert client.delete(f"/notifications/channels/{ch['id']}").status_code == 204
    assert db_session.query(NotificationDelivery).count() == 0
    actions = [e["action"] for e in client.get("/audit-logs").json()["items"]]
    assert "notification.channel_created" in actions and "notification.channel_deleted" in actions
