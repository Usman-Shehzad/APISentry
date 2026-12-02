import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit import service as audit
from app.modules.audit.models import AuditLog
from app.modules.findings import service as findings
from app.modules.findings.schemas import FindingDraft, Severity
from app.modules.inventory.models import Api
from app.modules.organizations import service as orgs
from app.modules.organizations.schemas import Role
from tests.openapi.specs import OPENAPI3, as_bytes


@pytest.fixture()
def make_user(anon_client, register_user):
    def _make(email: str):
        body = register_user(email)
        h = {"Authorization": f"Bearer {body['access_token']}"}
        org_id = anon_client.get("/orgs", headers=h).json()[0]["id"]
        return body["user"]["id"], h, org_id

    return _make


@pytest.fixture()
def team(anon_client, make_user, db_session):
    """Shared org: owner o, admin a, analyst s, viewer v. Headers carry the org id."""
    _, o_h, _ = make_user("o@x.io")
    org_id = anon_client.post("/orgs", json={"name": "Team"}, headers=o_h).json()["id"]
    m = {"o": {**o_h, "X-Organization-Id": str(org_id)}}
    uids = {}
    for key, role in [("a", Role.admin), ("s", Role.analyst), ("v", Role.viewer)]:
        uid, h, _ = make_user(f"{key}@x.io")
        orgs.add_member(db_session, org_id, uid, role)
        m[key] = {**h, "X-Organization-Id": str(org_id)}
        uids[key] = uid
    return org_id, m, uids


def log(anon_client, headers, **params):
    r = anon_client.get("/audit-logs", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def actions(anon_client, headers, **params):
    return [e["action"] for e in log(anon_client, headers, **params)["items"]]


# --- what gets recorded ----------------------------------------------------------------------------


def test_api_lifecycle_is_recorded_with_actor_and_target(anon_client, team):
    _, m, _ = team
    api = anon_client.post("/apis", json={"name": "Shop", "base_url": "http://shop.io"}, headers=m["s"]).json()
    anon_client.patch(f"/apis/{api['id']}", json={"notes": "secret note text", "name": "Shop2"}, headers=m["s"])
    anon_client.delete(f"/apis/{api['id']}", headers=m["s"])

    items = log(anon_client, m["a"], category="api")["items"]
    assert [e["action"] for e in items] == ["api.deleted", "api.updated", "api.created"]  # newest first
    created, updated, deleted = items[2], items[1], items[0]
    assert created["actor_email"] == "s@x.io" and created["target_label"] == "Shop"
    assert created["target_id"] == api["id"] and created["created_at"]
    # Only field names are logged, never their values.
    assert set(updated["details"]["fields"]) == {"notes", "name"}
    assert "secret note text" not in str(items)
    assert deleted["target_label"] == "Shop2"


def test_authorization_grant_and_revoke_are_recorded(anon_client, team):
    _, m, _ = team
    api = anon_client.post("/apis", json={"name": "Shop", "base_url": "http://shop.io"}, headers=m["a"]).json()
    anon_client.patch(f"/apis/{api['id']}", json={"authorized": True}, headers=m["a"])
    anon_client.patch(f"/apis/{api['id']}", json={"authorized": False}, headers=m["s"])
    items = log(anon_client, m["o"], category="api")["items"]
    assert [(e["action"], e["actor_email"]) for e in items[:2]] == [
        ("api.authorization_revoked", "s@x.io"),
        ("api.authorization_granted", "a@x.io"),
    ]


def test_created_authorized_records_grant(anon_client, team):
    _, m, _ = team
    anon_client.post("/apis", json={"name": "A", "base_url": "http://a.io", "authorized": True}, headers=m["a"])
    assert "api.authorization_granted" in actions(anon_client, m["o"])


def test_unchanged_update_and_failed_actions_record_nothing(anon_client, team):
    _, m, _ = team
    api = anon_client.post("/apis", json={"name": "A", "base_url": "http://a.io"}, headers=m["s"]).json()
    before = log(anon_client, m["o"])["total"]
    assert anon_client.patch(f"/apis/{api['id']}", json={"authorized": True}, headers=m["s"]).status_code == 403
    assert anon_client.post("/apis", json={"name": "A", "base_url": "http://a.io"}, headers=m["s"]).status_code == 409
    assert anon_client.delete("/apis/999", headers=m["s"]).status_code == 404
    assert log(anon_client, m["o"])["total"] == before


def test_endpoints_spec_and_findings_are_recorded(anon_client, team, db_session):
    _, m, _ = team
    api = anon_client.post(
        "/apis", json={"name": "Shop", "base_url": "http://shop.io", "authorized": True}, headers=m["a"]
    ).json()
    ep = anon_client.post(f"/apis/{api['id']}/endpoints", json={"path": "/x", "method": "GET"}, headers=m["s"]).json()
    anon_client.delete(f"/apis/{api['id']}/endpoints/{ep['id']}", headers=m["s"])
    anon_client.post(f"/apis/{api['id']}/spec/upload", files={"file": ("s.json", as_bytes(OPENAPI3))}, headers=m["s"])
    finding, _ = findings.record_finding(
        db_session,
        db_session.get(Api, api["id"]),
        FindingDraft(check_id="c", title="Broken thing", description="d", severity=Severity.high),
    )
    db_session.commit()
    anon_client.patch(f"/findings/{finding.id}", json={"status": "confirmed"}, headers=m["s"])
    anon_client.patch(f"/findings/{finding.id}", json={"status": "confirmed"}, headers=m["s"])  # no change

    got = log(anon_client, m["a"])["items"]
    names = [e["action"] for e in got]
    assert names.count("finding.status_changed") == 1
    assert {"endpoint.created", "endpoint.deleted", "spec.imported"} <= set(names)
    status = next(e for e in got if e["action"] == "finding.status_changed")
    assert status["details"] == {"from": "open", "to": "confirmed"} and status["target_label"] == "Broken thing"
    imp = next(e for e in got if e["action"] == "spec.imported")
    assert imp["details"]["source"] == "upload"


def test_organization_member_and_invitation_events(anon_client, team, make_user):
    org_id, m, uids = team
    anon_client.patch(f"/orgs/{org_id}", json={"name": "Renamed"}, headers=m["a"])
    anon_client.patch(f"/orgs/{org_id}/members/{uids['v']}", json={"role": "analyst"}, headers=m["a"])
    anon_client.delete(f"/orgs/{org_id}/members/{uids['s']}", headers=m["a"])
    anon_client.delete(f"/orgs/{org_id}/members/{uids['v']}", headers=m["v"])  # leaves
    inv = anon_client.post(
        f"/orgs/{org_id}/invitations", json={"email": "new@x.io", "role": "viewer"}, headers=m["a"]
    ).json()
    anon_client.delete(f"/orgs/{org_id}/invitations/{inv['id']}", headers=m["a"])
    token = anon_client.post(
        f"/orgs/{org_id}/invitations", json={"email": "new@x.io", "role": "viewer"}, headers=m["a"]
    ).json()["token"]
    _, new_h, _ = make_user("new@x.io")
    anon_client.post("/invitations/accept", json={"token": token}, headers=new_h)

    items = log(anon_client, m["o"])["items"]
    by = {e["action"]: e for e in items}
    assert by["org.renamed"]["details"] == {"from": "Team", "to": "Renamed"}
    assert by["member.role_changed"]["details"] == {"from": "viewer", "to": "analyst"}
    assert by["member.removed"]["target_label"] == "s@x.io"
    assert by["member.left"]["actor_email"] == "v@x.io"
    assert by["invitation.revoked"]["target_label"] == "new@x.io"
    assert by["invitation.accepted"]["actor_email"] == "new@x.io"
    assert "invitation.created" in by
    assert token not in str(items)  # invitation tokens never reach the log


# --- access and isolation ----------------------------------------------------------------------------


def test_only_admins_can_read_the_audit_log(anon_client, team):
    _, m, _ = team
    for key in ("s", "v"):
        assert anon_client.get("/audit-logs", headers=m[key]).status_code == 403
    for key in ("a", "o"):
        assert anon_client.get("/audit-logs", headers=m[key]).status_code == 200
    assert anon_client.get("/audit-logs").status_code == 401


def test_non_member_and_missing_org_header(anon_client, team, make_user):
    org_id, _, _ = team
    _, h, _ = make_user("out@x.io")
    assert anon_client.get("/audit-logs", headers={**h, "X-Organization-Id": str(org_id)}).status_code == 404
    assert anon_client.get("/audit-logs", headers=h).status_code == 400


def test_logs_are_isolated_between_organizations(anon_client, team, make_user):
    _, m, _ = team
    anon_client.post("/apis", json={"name": "Mine", "base_url": "http://m.io"}, headers=m["s"])
    _, h, other = make_user("other@x.io")
    h = {**h, "X-Organization-Id": str(other)}
    anon_client.post("/apis", json={"name": "Theirs", "base_url": "http://t.io"}, headers=h)
    mine = log(anon_client, m["o"])["items"]
    theirs = log(anon_client, h)["items"]
    assert all(e["target_label"] != "Theirs" for e in mine)
    assert [e["target_label"] for e in theirs] == ["Theirs"]


def test_category_filter_and_pagination(anon_client, team):
    _, m, _ = team
    for n in range(5):
        anon_client.post("/apis", json={"name": f"A{n}", "base_url": "http://a.io"}, headers=m["s"])
    anon_client.post("/apis/1/endpoints", json={"path": "/x", "method": "GET"}, headers=m["s"])
    assert set(actions(anon_client, m["o"], category="api")) == {"api.created"}
    page = log(anon_client, m["o"], category="api", limit=2, offset=2)
    assert page["total"] == 5 and len(page["items"]) == 2
    assert anon_client.get("/audit-logs", headers=m["o"], params={"category": "nope"}).status_code == 422
    assert anon_client.get("/audit-logs", headers=m["o"], params={"limit": 0}).status_code == 422


def test_org_deletion_removes_its_log(anon_client, team, db_session):
    org_id, m, _ = team
    anon_client.post("/apis", json={"name": "A", "base_url": "http://a.io"}, headers=m["s"])
    assert db_session.query(AuditLog).filter_by(organization_id=org_id).count() > 0
    anon_client.delete(f"/orgs/{org_id}", headers=m["o"])
    assert db_session.query(AuditLog).filter_by(organization_id=org_id).count() == 0


def test_audit_failure_never_breaks_the_action(anon_client, team, monkeypatch):
    _, m, _ = team

    def boom(*_a, **_k):
        raise SQLAlchemyError("audit table unavailable")

    monkeypatch.setattr("app.modules.audit.service.AuditLog", boom)
    r = anon_client.post("/apis", json={"name": "Resilient", "base_url": "http://r.io"}, headers=m["s"])
    assert r.status_code == 201
    assert anon_client.get("/apis", headers=m["s"]).json()[0]["name"] == "Resilient"


def test_record_snapshots_actor_email(db_session, anon_client, register_user):
    body = register_user("snap@x.io")
    org_id = anon_client.get("/orgs", headers={"Authorization": f"Bearer {body['access_token']}"}).json()[0]["id"]
    audit.record(db_session, org_id, body["user"]["id"], "api.created", target_label="x" * 1000)
    row = db_session.query(AuditLog).one()
    assert row.actor_email == "snap@x.io" and len(row.target_label) == 300
