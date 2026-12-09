from datetime import UTC, datetime, timedelta

import pytest

from app.modules.audit import service as audit
from app.modules.audit.models import AuditLog
from app.modules.organizations import service as orgs
from app.modules.organizations.schemas import Role


@pytest.fixture()
def members(anon_client, register_user, db_session):
    """Owner o plus analyst s and viewer v in one organization; headers carry the org id."""
    o = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {o['access_token']}"}
    org_id = anon_client.get("/orgs", headers=oh).json()[0]["id"]
    out = {"org": org_id, "o": {**oh, "X-Organization-Id": str(org_id)}, "ids": {"o": o["user"]["id"]}}
    for key, role in [("s", Role.analyst), ("v", Role.viewer)]:
        body = register_user(f"{key}@x.io")
        orgs.add_member(db_session, org_id, body["user"]["id"], role)
        out[key] = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(org_id)}
        out["ids"][key] = body["user"]["id"]
    return out


def create_api(c, h, name):
    assert c.post("/apis", json={"name": name, "base_url": "http://a.io"}, headers=h).status_code == 201


def test_mine_lists_only_my_own_actions(anon_client, members):
    create_api(anon_client, members["s"], "By S")
    create_api(anon_client, members["o"], "By O")
    mine = anon_client.get("/audit-logs/mine", headers=members["s"]).json()
    assert [e["target_label"] for e in mine["items"]] == ["By S"] and mine["total"] == 1
    assert {e["actor_email"] for e in mine["items"]} == {"s@x.io"}
    # The owner's own trail does not include the analyst's action either.
    assert [e["target_label"] for e in anon_client.get("/audit-logs/mine", headers=members["o"]).json()["items"]
            if e["action"].startswith("api.")] == ["By O"]  # fmt: skip


def test_any_role_can_read_their_own_trail_but_not_the_org_wide_one(anon_client, members):
    assert anon_client.get("/audit-logs/mine", headers=members["v"]).status_code == 200
    assert anon_client.get("/audit-logs/mine/summary", headers=members["v"]).status_code == 200
    assert anon_client.get("/audit-logs", headers=members["v"]).status_code == 403


def test_mine_is_scoped_to_the_selected_organization(anon_client, members):
    create_api(anon_client, members["s"], "In team org")
    other = anon_client.get("/orgs", headers={"Authorization": members["s"]["Authorization"]}).json()
    personal = next(o["id"] for o in other if o["id"] != members["org"])
    h = {**members["s"], "X-Organization-Id": str(personal)}
    assert anon_client.get("/audit-logs/mine", headers=h).json()["total"] == 0
    assert anon_client.get("/audit-logs/mine/summary", headers=h).json()["total"] == 0


def test_requires_auth_and_org_membership(anon_client, members, register_user):
    assert anon_client.get("/audit-logs/mine").status_code == 401
    out = register_user("out@x.io")
    h = {"Authorization": f"Bearer {out['access_token']}", "X-Organization-Id": str(members["org"])}
    assert anon_client.get("/audit-logs/mine", headers=h).status_code == 404
    assert anon_client.get("/audit-logs/mine", headers={"Authorization": h["Authorization"]}).status_code == 400


def test_category_filter_and_paging(anon_client, members):
    for n in range(4):
        create_api(anon_client, members["s"], f"A{n}")
    assert anon_client.post("/apis/1/endpoints", json={"path": "/x", "method": "GET"}, headers=members["s"]).status_code == 201
    api_only = anon_client.get("/audit-logs/mine", params={"category": "api", "limit": 2, "offset": 1}, headers=members["s"]).json()
    assert api_only["total"] == 4 and len(api_only["items"]) == 2
    assert anon_client.get("/audit-logs/mine", params={"category": "bogus"}, headers=members["s"]).status_code == 422


def test_summary_counts_by_day_and_category_with_zero_filled_days(anon_client, members, db_session):
    create_api(anon_client, members["s"], "One")
    create_api(anon_client, members["s"], "Two")
    anon_client.post("/apis/1/endpoints", json={"path": "/x", "method": "GET"}, headers=members["s"])
    s = anon_client.get("/audit-logs/mine/summary", params={"days": 14}, headers=members["s"]).json()
    assert s["days"] == 14 and len(s["daily"]) == 14 and s["total"] == 3
    today = datetime.now(UTC).date().isoformat()
    assert s["daily"][-1] == {"date": today, "count": 3}
    assert sum(d["count"] for d in s["daily"]) == 3 and s["daily"][0]["count"] == 0
    dates = [d["date"] for d in s["daily"]]
    assert dates == sorted(dates) and len(set(dates)) == 14
    assert s["by_category"] == {"api": 2, "endpoint": 1} and s["last_action_at"]


def test_summary_ignores_entries_outside_the_window_and_other_users(anon_client, members, db_session):
    audit.record(db_session, members["org"], members["ids"]["s"], "api.created", target_label="old")
    db_session.query(AuditLog).filter_by(target_label="old").update({"created_at": datetime.now(UTC) - timedelta(days=40)})
    db_session.commit()
    audit.record(db_session, members["org"], members["ids"]["o"], "api.created", target_label="someone else")
    s = anon_client.get("/audit-logs/mine/summary", params={"days": 30}, headers=members["s"]).json()
    assert s["total"] == 0 and s["by_category"] == {}
    assert s["last_action_at"] is not None  # the old entry still counts as their last action


def test_summary_parameter_limits(anon_client, members):
    for days in (6, 91, 0):
        assert anon_client.get("/audit-logs/mine/summary", params={"days": days}, headers=members["s"]).status_code == 422
    assert len(anon_client.get("/audit-logs/mine/summary", headers=members["s"]).json()["daily"]) == 30
