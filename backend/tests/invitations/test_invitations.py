from datetime import UTC, datetime, timedelta

import pytest

from app.modules.invitations.models import Invitation
from app.modules.organizations import service as orgs
from app.modules.organizations.schemas import Role


@pytest.fixture()
def make_user(anon_client, register_user):
    def _make(email: str):
        body = register_user(email)
        headers = {"Authorization": f"Bearer {body['access_token']}"}
        org_id = anon_client.get("/orgs", headers=headers).json()[0]["id"]
        return body["user"]["id"], headers, org_id

    return _make


@pytest.fixture()
def team(anon_client, make_user, db_session):
    """Shared org with owner, admin, analyst and viewer."""
    _, o_h, _ = make_user("o@x.io")
    org_id = anon_client.post("/orgs", json={"name": "Team"}, headers=o_h).json()["id"]
    members = {"o": o_h}
    for key, role in [("a", Role.admin), ("s", Role.analyst), ("v", Role.viewer)]:
        uid, h, _ = make_user(f"{key}@x.io")
        orgs.add_member(db_session, org_id, uid, role)
        members[key] = h
    return org_id, members


def _invite(c, org_id, headers, email="new@x.io", role="analyst"):
    return c.post(f"/orgs/{org_id}/invitations", json={"email": email, "role": role}, headers=headers)


def test_admin_invites_and_invitee_joins_with_role(anon_client, team, make_user):
    org_id, m = team
    r = _invite(anon_client, org_id, m["a"], "New@X.io", "viewer")
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new@x.io" and body["role"] == "viewer" and body["invited_by"] == "a@x.io"

    _, h, _ = make_user("new@x.io")
    pv = anon_client.post("/invitations/preview", json={"token": body["token"]}, headers=h)
    assert pv.json() == {"organization_name": "Team", "role": "viewer", "email": "new@x.io"}

    acc = anon_client.post("/invitations/accept", json={"token": body["token"]}, headers=h)
    assert acc.status_code == 200 and acc.json()["id"] == org_id and acc.json()["role"] == "viewer"
    assert any(o["id"] == org_id for o in anon_client.get("/orgs", headers=h).json())
    # No longer pending, and the token is single-use.
    assert anon_client.get(f"/orgs/{org_id}/invitations", headers=m["o"]).json() == []
    assert anon_client.post("/invitations/accept", json={"token": body["token"]}, headers=h).status_code == 404


def test_token_is_stored_hashed_and_never_listed(anon_client, team, db_session):
    org_id, m = team
    token = _invite(anon_client, org_id, m["o"]).json()["token"]
    assert db_session.query(Invitation).filter(Invitation.token_hash == token).count() == 0
    listed = anon_client.get(f"/orgs/{org_id}/invitations", headers=m["o"]).json()
    assert len(listed) == 1 and "token" not in listed[0]


def test_only_admins_manage_invitations(anon_client, team):
    org_id, m = team
    for key in ("s", "v"):
        assert _invite(anon_client, org_id, m[key]).status_code == 403
        assert anon_client.get(f"/orgs/{org_id}/invitations", headers=m[key]).status_code == 403
    inv_id = _invite(anon_client, org_id, m["a"]).json()["id"]
    assert anon_client.delete(f"/orgs/{org_id}/invitations/{inv_id}", headers=m["s"]).status_code == 403


def test_non_member_cannot_touch_org_invitations(anon_client, team, make_user):
    org_id, _ = team
    _, outsider, _ = make_user("out@x.io")
    assert _invite(anon_client, org_id, outsider).status_code == 404
    assert anon_client.get(f"/orgs/{org_id}/invitations", headers=outsider).status_code == 404


def test_only_owner_can_invite_owner(anon_client, team):
    org_id, m = team
    assert _invite(anon_client, org_id, m["a"], role="owner").status_code == 403
    assert _invite(anon_client, org_id, m["o"], role="owner").status_code == 201


def test_cannot_invite_existing_member(anon_client, team):
    org_id, m = team
    assert _invite(anon_client, org_id, m["o"], "S@x.io").status_code == 409


def test_reinvite_revokes_previous_token(anon_client, team, make_user):
    org_id, m = team
    first = _invite(anon_client, org_id, m["a"]).json()["token"]
    second = _invite(anon_client, org_id, m["a"], role="admin").json()["token"]
    assert len(anon_client.get(f"/orgs/{org_id}/invitations", headers=m["a"]).json()) == 1
    _, h, _ = make_user("new@x.io")
    assert anon_client.post("/invitations/accept", json={"token": first}, headers=h).status_code == 404
    assert anon_client.post("/invitations/accept", json={"token": second}, headers=h).json()["role"] == "admin"


def test_revoke(anon_client, team, make_user):
    org_id, m = team
    created = _invite(anon_client, org_id, m["a"]).json()
    assert anon_client.delete(f"/orgs/{org_id}/invitations/{created['id']}", headers=m["a"]).status_code == 204
    assert anon_client.delete(f"/orgs/{org_id}/invitations/{created['id']}", headers=m["a"]).status_code == 404
    _, h, _ = make_user("new@x.io")
    assert anon_client.post("/invitations/accept", json={"token": created["token"]}, headers=h).status_code == 404


def test_admin_cannot_revoke_owner_invitation(anon_client, team):
    org_id, m = team
    inv = _invite(anon_client, org_id, m["o"], role="owner").json()
    assert anon_client.delete(f"/orgs/{org_id}/invitations/{inv['id']}", headers=m["a"]).status_code == 403


def test_revoke_is_scoped_to_organization(anon_client, team, make_user):
    org_id, m = team
    inv = _invite(anon_client, org_id, m["o"]).json()
    _, other_h, other_org = make_user("other@x.io")
    assert anon_client.delete(f"/orgs/{other_org}/invitations/{inv['id']}", headers=other_h).status_code == 404


def test_expired_invitation_is_rejected(anon_client, team, make_user, db_session):
    org_id, m = team
    token = _invite(anon_client, org_id, m["a"]).json()["token"]
    db_session.query(Invitation).update({"expires_at": datetime.now(UTC) - timedelta(seconds=1)})
    db_session.commit()
    _, h, _ = make_user("new@x.io")
    assert anon_client.post("/invitations/accept", json={"token": token}, headers=h).status_code == 404
    assert anon_client.get(f"/orgs/{org_id}/invitations", headers=m["a"]).json() == []


def test_wrong_account_cannot_preview_or_accept(anon_client, team, make_user):
    org_id, m = team
    token = _invite(anon_client, org_id, m["a"]).json()["token"]
    _, other, _ = make_user("someone-else@x.io")
    for path in ("preview", "accept"):
        r = anon_client.post(f"/invitations/{path}", json={"token": token}, headers=other)
        assert r.status_code == 403
        assert "Team" not in r.text  # the organization is not revealed


def test_garbage_token_and_anonymous(anon_client, team, make_user):
    _, h, _ = make_user("new@x.io")
    assert anon_client.post("/invitations/accept", json={"token": "nope"}, headers=h).status_code == 404
    assert anon_client.post("/invitations/accept", json={"token": "nope"}).status_code == 401


def test_accept_when_already_member_is_idempotent(anon_client, team, db_session):
    org_id, m = team
    token = _invite(anon_client, org_id, m["a"], "late@x.io").json()["token"]
    body = anon_client.post("/auth/register", json={"email": "late@x.io", "password": "correct-horse-battery"}).json()
    h = {"Authorization": f"Bearer {body['access_token']}"}
    orgs.add_member(db_session, org_id, body["user"]["id"], Role.viewer)  # joined another way meanwhile
    r = anon_client.post("/invitations/accept", json={"token": token}, headers=h)
    assert r.status_code == 200 and r.json()["role"] == "viewer"  # existing role is not overwritten
    assert [x["email"] for x in anon_client.get(f"/orgs/{org_id}/members", headers=h).json()].count("late@x.io") == 1


def test_invitations_are_deleted_with_the_organization(anon_client, team, db_session):
    org_id, m = team
    _invite(anon_client, org_id, m["o"])
    assert anon_client.delete(f"/orgs/{org_id}", headers=m["o"]).status_code == 204
    assert db_session.query(Invitation).count() == 0
