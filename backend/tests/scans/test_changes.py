import httpx
import pytest

from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingDraft
from app.modules.inventory.models import Api
from app.modules.scans import service
from app.modules.scans.schemas import ModuleResult


@pytest.fixture()
def mock_client():
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as c:
        yield c


@pytest.fixture()
def api_id(client):
    return client.post("/apis", json={"name": "Chg", "base_url": "http://chg.test", "authorized": True}).json()["id"]


@pytest.fixture()
def detect(monkeypatch):
    """Replace the auth module with one that 'detects' whichever discriminators the test sets."""
    present: set[str] = set()

    def runner(db, api, _client):
        for d in sorted(present):
            findings.record_finding(
                db, api, FindingDraft(check_id="auth.fake", title=f"Issue {d}", description="x",
                                      severity="high", method="GET", path=f"/{d}", discriminator=d),
            )  # fmt: skip
        db.commit()
        return ModuleResult(module="auth", status="ok")

    monkeypatch.setitem(service._RUNNERS, "auth", runner)
    return present


def scan(db, api_id, client):
    api = db.get(Api, api_id)
    return service.run_scan(db, api, client, ["auth"], None)


def set_status(db, **by_disc):
    for f in db.query(Finding).all():
        if f.path.strip("/") in by_disc:
            f.status = by_disc[f.path.strip("/")]
    db.commit()


def test_first_scan_reports_everything_as_new(db_session, api_id, mock_client, detect):
    detect.update({"a", "b"})
    c = scan(db_session, api_id, mock_client).changes
    assert (c["new"], c["resolved"], c["regressed"], c["still_open"]) == (2, 0, 0, 0)
    assert c["open_total"] == 2 and c["by_severity"] == {"high": 2}
    assert {i["path"] for i in c["new_items"]} == {"/a", "/b"}


def test_second_scan_separates_new_still_open_resolved_and_regressed(db_session, api_id, mock_client, detect):
    detect.update({"keep", "gone", "back"})
    scan(db_session, api_id, mock_client)
    set_status(db_session, gone="fixed", back="fixed")  # analyst marked these fixed
    detect.update({"fresh"})
    detect.discard("gone")  # 'gone' is not detected again, stays fixed
    c = scan(db_session, api_id, mock_client).changes
    assert c["new"] == 1 and c["new_items"][0]["path"] == "/fresh"
    assert c["regressed"] == 1 and c["regressed_items"][0]["path"] == "/back"
    assert c["still_open"] == 1  # 'keep'
    assert c["open_total"] == 3  # keep, back, fresh


def test_resolved_is_open_to_fixed_during_the_run(db_session, api_id, mock_client, monkeypatch, detect):
    detect.add("x")
    scan(db_session, api_id, mock_client)

    def fixing(db, api, _c):
        for f in db.query(Finding).all():
            f.status = "fixed"
        db.commit()
        return ModuleResult(module="auth", status="ok")

    monkeypatch.setitem(service._RUNNERS, "auth", fixing)
    c = scan(db_session, api_id, mock_client).changes
    assert c["resolved"] == 1 and c["resolved_items"][0]["path"] == "/x" and c["open_total"] == 0


def test_regression_is_marked_on_the_finding(db_session, api_id, mock_client, detect):
    detect.add("r")
    scan(db_session, api_id, mock_client)
    f = db_session.query(Finding).one()
    assert f.regressed_at is None and f.regression_count == 0
    set_status(db_session, r="fixed")
    scan(db_session, api_id, mock_client)
    db_session.refresh(f)
    assert f.status == "open" and f.regressed_at is not None and f.regression_count == 1


def test_other_modules_findings_are_not_counted_in_the_diff(db_session, api_id, mock_client, detect):
    api = db_session.get(Api, api_id)
    findings.record_finding(
        db_session,
        api,
        FindingDraft(check_id="spec.other", title="S", description="x", severity="low"),
    )
    db_session.commit()
    detect.add("a")
    c = scan(db_session, api_id, mock_client).changes
    assert c["new"] == 1 and c["still_open"] == 0  # the spec finding belongs to a module that did not run
    assert c["open_total"] == 2  # but it still counts toward the API's open total


def test_launching_while_a_scan_is_active_is_409(client, api_id, db_session):
    api = db_session.get(Api, api_id)
    service.create_run(db_session, api, ["spec"], None)  # left queued
    r = client.post(f"/apis/{api_id}/scans", json={"modules": ["spec"]})
    assert r.status_code == 409


def test_run_changes_and_trigger_are_returned_by_the_api(client, api_id):
    run = client.post(f"/apis/{api_id}/scans", json={"modules": ["spec"]}).json()
    assert run["trigger"] == "manual" and run["changes"]["open_total"] == 0


def test_trend_carries_each_apis_last_snapshot_forward_and_sums_apis(client, db_session, mock_client, detect):
    from datetime import UTC, datetime, timedelta

    from app.modules.scans.models import ScanRun

    a = client.post("/apis", json={"name": "A", "base_url": "http://a.test", "authorized": True}).json()["id"]
    b = client.post("/apis", json={"name": "B", "base_url": "http://b.test", "authorized": True}).json()["id"]
    detect.update({"x", "y"})
    ra = scan(db_session, a, mock_client)
    detect.discard("y")
    rb = scan(db_session, b, mock_client)
    now = datetime.now(UTC)
    db_session.query(ScanRun).filter(ScanRun.id == ra.id).update({"finished_at": now - timedelta(days=3)})
    db_session.query(ScanRun).filter(ScanRun.id == rb.id).update({"finished_at": now - timedelta(days=1)})
    db_session.commit()
    t = client.get("/scans/trend?days=7").json()
    assert len(t) == 7 and t[-1]["date"] == now.date().isoformat()
    totals = [p["open_total"] for p in t]
    # 7 days: today-6..today. A (2 open) from today-3; B (1 open) from today-1.
    assert totals == [0, 0, 0, 2, 2, 3, 3]
    assert t[-1]["by_severity"] == {"high": 3}


def test_trend_is_scoped_to_the_organization(anon_client, client, register_user, db_session, mock_client, detect):
    detect.add("z")
    api = client.post("/apis", json={"name": "Mine", "base_url": "http://m.test", "authorized": True}).json()["id"]
    scan(db_session, api, mock_client)
    assert client.get("/scans/trend?days=7").json()[-1]["open_total"] == 1
    stranger = register_user("x@x.io")
    sh = {"Authorization": f"Bearer {stranger['access_token']}"}
    sh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=sh).json()[0]["id"])
    assert anon_client.get("/scans/trend?days=7", headers=sh).json()[-1]["open_total"] == 0
