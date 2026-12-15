import contextlib
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core.config import settings
from app.modules.inventory.models import Api
from app.modules.scans import jobs, service
from app.modules.scans.models import ScanRun


@pytest.fixture()
def mock_client():
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        c.seen = seen  # type: ignore[attr-defined]
        yield c


@pytest.fixture()
def api(client):
    api_id = client.post("/apis", json={"name": "Bg", "base_url": "http://bg.test", "authorized": True}).json()["id"]
    client.post(
        f"/apis/{api_id}/endpoints",
        json={"path": "/me", "method": "GET", "auth_required": True},
    )
    return api_id


@pytest.fixture()
def queued(monkeypatch):
    """Celery mode with a fake queue that records run ids instead of needing Redis."""
    monkeypatch.setattr(settings, "scan_executor", "celery")
    monkeypatch.setattr("app.modules.scans.service.settings", settings)
    ids: list[int] = []
    monkeypatch.setattr(jobs, "enqueue", ids.append)
    monkeypatch.setattr("app.modules.authtest.service.engine.PAUSE_SECONDS", 0)
    return ids


def launch(client, api, modules=("auth",)):
    return client.post(f"/apis/{api}/scans", json={"modules": list(modules)})


def test_launch_in_celery_mode_returns_queued_immediately_and_sends_no_traffic(client, api, queued, mock_client):
    r = launch(client, api)
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["status"] == "queued" and run["results"] == [] and run["modules"] == ["auth"]
    assert queued == [run["id"]] and mock_client.seen == []  # nothing ran in the web request


def test_worker_executes_a_queued_scan_to_completion(client, api, queued, mock_client, db_session):
    run_id = launch(client, api).json()["id"]
    done = service.execute_run(db_session, run_id, mock_client)
    assert done.status == "completed" and [r["module"] for r in done.results] == ["auth"]
    assert client.get(f"/apis/{api}/scans/{run_id}").json()["status"] == "completed"


def test_progress_is_visible_between_modules(client, api, queued, mock_client, db_session, monkeypatch):
    run_id = launch(client, api, ("spec", "auth")).json()["id"]
    snapshots = {}
    real_auth = service._RUNNERS["auth"]

    def spy(db, a, c):
        snapshots["status"] = client.get(f"/apis/{api}/scans/{run_id}").json()
        return real_auth(db, a, c)

    monkeypatch.setitem(service._RUNNERS, "auth", spy)
    service.execute_run(db_session, run_id, mock_client)
    mid = snapshots["status"]
    assert mid["status"] == "running" and [r["module"] for r in mid["results"]] == ["spec"]  # spec done, auth pending


def test_redelivery_does_not_run_a_scan_twice(client, api, queued, mock_client, db_session):
    run_id = launch(client, api).json()["id"]
    service.execute_run(db_session, run_id, mock_client)
    n = len(mock_client.seen)
    again = service.execute_run(db_session, run_id, mock_client)
    assert again.status == "completed" and len(mock_client.seen) == n and len(again.results) == 1


def test_cancel_a_queued_scan_is_immediate_and_the_worker_then_skips_it(client, api, queued, mock_client, db_session):
    run_id = launch(client, api).json()["id"]
    r = client.post(f"/apis/{api}/scans/{run_id}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    service.execute_run(db_session, run_id, mock_client)
    assert mock_client.seen == [] and client.get(f"/apis/{api}/scans/{run_id}").json()["status"] == "cancelled"


def test_cancel_a_running_scan_stops_before_the_next_module(client, api, queued, mock_client, db_session, monkeypatch):
    run_id = launch(client, api, ("spec", "auth", "bola")).json()["id"]
    real_spec = service._RUNNERS["spec"]

    def spec_then_cancel(db, a, c):
        out = real_spec(db, a, c)
        assert client.post(f"/apis/{api}/scans/{run_id}/cancel").json()["cancel_requested"] is True
        return out

    monkeypatch.setitem(service._RUNNERS, "spec", spec_then_cancel)
    done = service.execute_run(db_session, run_id, mock_client)
    assert done.status == "cancelled" and [r["module"] for r in done.results] == ["spec"]
    assert mock_client.seen == []  # auth and bola never started


def test_cancelling_a_finished_scan_is_409(client, api, queued, mock_client, db_session):
    run_id = launch(client, api).json()["id"]
    service.execute_run(db_session, run_id, mock_client)
    assert client.post(f"/apis/{api}/scans/{run_id}/cancel").status_code == 409
    assert client.post(f"/apis/{api}/scans/999999/cancel").status_code == 404


def test_queue_down_returns_503_and_marks_the_scan_failed(client, api, monkeypatch, db_session):
    monkeypatch.setattr(settings, "scan_executor", "celery")

    def down(_run_id):
        raise jobs.QueueUnavailableError("redis is down")

    monkeypatch.setattr(jobs, "enqueue", down)
    assert launch(client, api).status_code == 503
    (run,) = db_session.query(ScanRun).all()
    assert run.status == "failed" and "queue" in run.results[0]["message"].lower()


def test_stale_scans_are_abandoned_but_fresh_and_finished_ones_are_untouched(client, api, queued, db_session):
    api_row = db_session.get(Api, api)
    ids = [service.create_run(db_session, api_row, ["auth"], None).id for _ in range(4)]
    old = datetime.now(UTC) - timedelta(minutes=settings.scan_stale_minutes + 5)
    db_session.query(ScanRun).filter(ScanRun.id == ids[0]).update(
        {"status": "running", "heartbeat_at": old}
    )  # dead worker
    db_session.query(ScanRun).filter(ScanRun.id == ids[1]).update({"heartbeat_at": old})  # never picked up
    db_session.query(ScanRun).filter(ScanRun.id == ids[3]).update({"status": "completed", "heartbeat_at": old})
    db_session.commit()
    assert service.reap_stale(db_session) == 2
    by_id = {r.id: r for r in db_session.query(ScanRun)}
    assert by_id[ids[0]].status == "failed" and "stopped responding" in by_id[ids[0]].results[-1]["message"]
    assert by_id[ids[1]].status == "failed" and "picked" in by_id[ids[1]].results[-1]["message"]
    assert by_id[ids[2]].status == "queued"  # fresh
    assert by_id[ids[3]].status == "completed"  # finished runs are never touched


def test_reading_scans_abandons_stale_ones(client, api, queued, db_session):
    run_id = launch(client, api).json()["id"]
    db_session.query(ScanRun).update({"heartbeat_at": datetime.now(UTC) - timedelta(hours=2)})
    db_session.commit()
    assert client.get(f"/apis/{api}/scans/{run_id}").json()["status"] == "failed"


def test_celery_task_wiring_runs_the_scan_with_its_own_session_and_client(
    client, api, queued, mock_client, db_session, monkeypatch
):
    from app import worker

    run_id = launch(client, api).json()["id"]
    monkeypatch.setattr(worker, "SessionLocal", lambda: contextlib.nullcontext(db_session))
    monkeypatch.setattr(worker, "make_client", lambda: contextlib.nullcontext(mock_client))
    worker.execute_scan.run(run_id)
    assert db_session.get(ScanRun, run_id).status == "completed"


def test_a_crash_in_the_worker_marks_the_scan_failed(client, api, queued, mock_client, db_session, monkeypatch):
    from app import worker

    run_id = launch(client, api).json()["id"]
    monkeypatch.setattr(worker, "SessionLocal", lambda: contextlib.nullcontext(db_session))
    monkeypatch.setattr(worker, "make_client", lambda: contextlib.nullcontext(mock_client))

    def boom(*a, **k):
        raise RuntimeError("worker exploded")

    monkeypatch.setattr(worker.service, "execute_run", boom)
    worker.execute_scan.run(run_id)
    run = db_session.get(ScanRun, run_id)
    assert run.status == "failed" and "crashed" in run.results[-1]["message"]


def test_cancel_roles_and_audit(anon_client, client, api, queued, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    run_id = launch(client, api).json()["id"]
    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    vh = {
        "Authorization": f"Bearer {body['access_token']}",
        "X-Organization-Id": str(client.org_id),
    }
    assert anon_client.post(f"/apis/{api}/scans/{run_id}/cancel", headers=vh).status_code == 403
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.post(f"/apis/{api}/scans/{run_id}/cancel", headers=oh).status_code == 404
    client.post(f"/apis/{api}/scans/{run_id}/cancel")
    top = client.get("/audit-logs", params={"category": "scan"}).json()["items"][0]
    assert top["action"] == "scan.cancelled" and top["details"]["run"] == run_id


def test_a_second_launch_while_one_is_queued_is_409_and_nothing_is_enqueued(client, api, queued):
    assert launch(client, api).status_code == 201
    assert launch(client, api).status_code == 409
    assert len(queued) == 1
