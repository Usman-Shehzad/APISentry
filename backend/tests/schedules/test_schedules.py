from datetime import UTC, datetime, timedelta

import pytest

from app.modules.inventory.models import Api
from app.modules.scans.models import ScanRun
from app.modules.schedules import service
from app.modules.schedules.models import ScanSchedule


@pytest.fixture()
def api(client):
    return client.post("/apis", json={"name": "S", "base_url": "http://s.test", "authorized": True}).json()["id"]


def put(client, api, **kw):
    return client.put(f"/apis/{api}/schedule", json={"cron": "0 6 * * *", **kw})


def make_due(db, api_id, minutes=5):
    s = db.query(ScanSchedule).filter_by(api_id=api_id).one()
    s.next_run_at = datetime.now(UTC) - timedelta(minutes=minutes)
    db.commit()
    return s


def test_get_is_null_before_any_schedule(client, api):
    r = client.get(f"/apis/{api}/schedule")
    assert r.status_code == 200 and r.json() is None


def test_create_update_delete_and_next_run(client, api):
    r = put(client, api, modules=["spec"])
    assert r.status_code == 200
    body = r.json()
    nxt = datetime.fromisoformat(body["next_run_at"])
    assert nxt > datetime.now(UTC) and (nxt.hour, nxt.minute) == (6, 0) and body["modules"] == ["spec"]
    body2 = put(client, api, cron="30 2 * * 1", enabled=False).json()
    assert body2["id"] == body["id"] and body2["next_run_at"] is None and body2["enabled"] is False
    assert client.delete(f"/apis/{api}/schedule").status_code == 204
    assert client.delete(f"/apis/{api}/schedule").status_code == 404


@pytest.mark.parametrize("cron", ["nope nope nope nope nope", "* * * *", "61 * * * *", "* * * * *", "*/5 * * * *"])
def test_bad_or_too_frequent_cron_rejected(client, api, cron):
    assert put(client, api, cron=cron).status_code == 422


def test_empty_modules_rejected(client, api):
    assert put(client, api, modules=[]).status_code == 422


def test_viewer_cannot_write_and_other_org_gets_404(anon_client, client, api, register_user):
    stranger = register_user("x@x.io")
    sh = {"Authorization": f"Bearer {stranger['access_token']}"}
    sh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=sh).json()[0]["id"])
    assert anon_client.put(f"/apis/{api}/schedule", json={"cron": "0 6 * * *"}, headers=sh).status_code == 404
    assert anon_client.get(f"/apis/{api}/schedule", headers=sh).status_code == 404


def test_due_schedule_launches_a_scheduled_run_and_advances(client, api, db_session):
    put(client, api, modules=["spec"])
    make_due(db_session, api)
    sent: list[int] = []
    now = datetime.now(UTC)
    assert service.run_due(db_session, now, sent.append) == 1
    run = db_session.get(ScanRun, sent[0])
    assert run.trigger == "schedule" and run.launched_by_user_id is None and run.modules == ["spec"]
    s = db_session.query(ScanSchedule).one()
    assert s.last_run_id == run.id and s.next_run_at > now
    assert service.run_due(db_session, now, sent.append) == 0  # not due any more
    log = client.get("/audit-logs").json()
    assert any(e["action"] == "schedule.run" for e in (log["items"] if isinstance(log, dict) else log))


def test_missed_ticks_give_one_catch_up_run_not_a_burst(client, api, db_session):
    put(client, api, cron="0 * * * *")
    make_due(db_session, api, minutes=60 * 30)  # 30 hours behind
    sent: list[int] = []
    service.run_due(db_session, datetime.now(UTC), sent.append)
    service.run_due(db_session, datetime.now(UTC), sent.append)
    assert len(sent) == 1


def test_disabled_schedule_never_runs(client, api, db_session):
    put(client, api, enabled=False)
    s = db_session.query(ScanSchedule).one()
    s.next_run_at = datetime.now(UTC) - timedelta(hours=1)
    db_session.commit()
    sent: list[int] = []
    assert service.run_due(db_session, datetime.now(UTC), sent.append) == 0 and sent == []


def test_active_scan_defers_the_schedule_without_advancing(client, api, db_session):
    put(client, api)
    s = make_due(db_session, api)
    service.scans.create_run(db_session, db_session.get(Api, api), ["spec"], None)  # queued, still active
    before = s.next_run_at
    sent: list[int] = []
    assert service.run_due(db_session, datetime.now(UTC), sent.append) == 0 and sent == []
    db_session.refresh(s)
    assert s.next_run_at == before  # retried next tick


def test_queue_failure_marks_run_failed_and_still_advances(client, api, db_session):
    put(client, api)
    s = make_due(db_session, api)

    def boom(_id):
        raise RuntimeError("redis down")

    assert service.run_due(db_session, datetime.now(UTC), boom) == 0
    run = db_session.query(ScanRun).one()
    assert run.status == "failed"
    db_session.refresh(s)
    assert s.next_run_at > datetime.now(UTC)


def test_deleting_the_api_removes_its_schedule(client, api, db_session):
    put(client, api)
    client.delete(f"/apis/{api}")
    assert db_session.query(ScanSchedule).count() == 0


def test_beat_tick_task_is_registered_and_uses_the_queue(db_session, monkeypatch):
    from app import worker

    assert worker.celery_app.conf.beat_schedule["tick-schedules"]["task"] == "apisentry.tick_schedules"
    called = {}
    monkeypatch.setattr("app.modules.schedules.service.run_due", lambda db, now, d: called.update(d=d) or 0)
    worker.tick_schedules()
    from app.modules.scans import jobs

    assert called["d"] is jobs.enqueue
