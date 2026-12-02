import pytest

from app.modules.accounts.models import User
from app.modules.organizations import service
from app.modules.organizations.models import Membership, Organization
from app.modules.organizations.schemas import Role

PW = "correct-horse-battery"


@pytest.fixture()
def make_user(anon_client, register_user, db_session):
    """Create a user; returns (user_id, auth headers, personal org id)."""

    def _make(email: str):
        body = register_user(email)
        headers = {"Authorization": f"Bearer {body['access_token']}"}
        org_id = anon_client.get("/orgs", headers=headers).json()[0]["id"]
        return body["user"]["id"], headers, org_id

    return _make


@pytest.fixture()
def team(anon_client, make_user, db_session):
    """Owner 'o' with a shared org containing admin, analyst, viewer and a second owner."""
    o_id, o_h, _ = make_user("o@x.io")
    org = anon_client.post("/orgs", json={"name": "Team"}, headers=o_h).json()
    members = {"o": (o_id, o_h)}
    for key, role in [("a", Role.admin), ("s", Role.analyst), ("v", Role.viewer), ("o2", Role.owner)]:
        uid, h, _ = make_user(f"{key}@x.io")
        service.add_member(db_session, org["id"], uid, role)
        members[key] = (uid, h)
    return org["id"], members


# --- registration creates a workspace -----------------------------------------------------------


def test_register_creates_personal_workspace_owned_by_user(anon_client, register_user, db_session):
    body = register_user("ann@example.com", full_name="Ann Lee")
    orgs = anon_client.get("/orgs", headers={"Authorization": f"Bearer {body['access_token']}"}).json()
    assert len(orgs) == 1
    assert orgs[0]["name"] == "Ann Lee's workspace" and orgs[0]["role"] == "owner"


def test_failed_registration_leaves_no_orphan_organization(anon_client, register_user, db_session):
    register_user("dup@example.com")
    before = db_session.query(Organization).count()
    assert anon_client.post("/auth/register", json={"email": "dup@example.com", "password": PW}).status_code == 409
    assert db_session.query(Organization).count() == before


def test_workspace_slugs_are_unique(register_user, db_session):
    register_user("a@same.io")
    register_user("a@other.io")
    slugs = [o.slug for o in db_session.query(Organization)]
    assert len(set(slugs)) == 2


# --- listing / creating / reading ---------------------------------------------------------------


def test_create_and_list_organizations(client):
    r = client.post("/orgs", json={"name": "  Acme Security  "})
    assert r.status_code == 201 and r.json()["name"] == "Acme Security" and r.json()["role"] == "owner"
    assert [o["name"] for o in client.get("/orgs").json()][-1] == "Acme Security"
    assert client.post("/orgs", json={"name": "  "}).status_code == 422
    assert client.post("/orgs", json={"name": "x" * 101}).status_code == 422


def test_requires_authentication(anon_client):
    assert anon_client.get("/orgs").status_code == 401
    assert anon_client.post("/orgs", json={"name": "x"}).status_code == 401


def test_non_members_cannot_see_or_probe_an_organization(anon_client, make_user):
    _, a_h, a_org = make_user("a@x.io")
    _, b_h, _ = make_user("b@x.io")
    for method, path in [("get", f"/orgs/{a_org}"), ("get", f"/orgs/{a_org}/members")]:
        assert getattr(anon_client, method)(path, headers=b_h).status_code == 404
    assert anon_client.patch(f"/orgs/{a_org}", json={"name": "pwned"}, headers=b_h).status_code == 404
    assert anon_client.delete(f"/orgs/{a_org}", headers=b_h).status_code == 404
    # indistinguishable from an organization that does not exist
    assert anon_client.get("/orgs/99999", headers=b_h).status_code == 404
    assert anon_client.get(f"/orgs/{a_org}", headers=a_h).status_code == 200


def test_users_only_list_their_own_organizations(anon_client, make_user):
    _, a_h, a_org = make_user("a@x.io")
    _, b_h, b_org = make_user("b@x.io")
    assert [o["id"] for o in anon_client.get("/orgs", headers=a_h).json()] == [a_org]
    assert [o["id"] for o in anon_client.get("/orgs", headers=b_h).json()] == [b_org]


# --- role gates ---------------------------------------------------------------------------------


@pytest.mark.parametrize(("who", "expected"), [("v", 403), ("s", 403), ("a", 200), ("o", 200)])
def test_rename_requires_admin(anon_client, team, who, expected):
    org_id, m = team
    r = anon_client.patch(f"/orgs/{org_id}", json={"name": "Renamed"}, headers=m[who][1])
    assert r.status_code == expected


@pytest.mark.parametrize(("who", "expected"), [("v", 403), ("s", 403), ("a", 403), ("o", 204)])
def test_delete_requires_owner(anon_client, team, who, expected):
    org_id, m = team
    assert anon_client.delete(f"/orgs/{org_id}", headers=m[who][1]).status_code == expected


def test_every_member_can_view_members_without_secrets(anon_client, team):
    org_id, m = team
    r = anon_client.get(f"/orgs/{org_id}/members", headers=m["v"][1])
    assert r.status_code == 200 and len(r.json()) == 5
    assert {x["role"] for x in r.json()} == {"owner", "admin", "analyst", "viewer"}
    assert "password" not in r.text


def test_cannot_delete_only_organization(anon_client, make_user):
    _, h, org = make_user("solo@x.io")
    assert anon_client.delete(f"/orgs/{org}", headers=h).status_code == 409


def test_delete_organization_cascades_memberships(anon_client, team, db_session):
    org_id, m = team
    assert anon_client.delete(f"/orgs/{org_id}", headers=m["o"][1]).status_code == 204
    assert db_session.query(Membership).filter_by(organization_id=org_id).count() == 0
    assert db_session.query(User).count() == 5  # users themselves are untouched


# --- changing roles -----------------------------------------------------------------------------


def _set_role(c, org_id, actor_headers, target_id, role):
    return c.patch(f"/orgs/{org_id}/members/{target_id}", json={"role": role}, headers=actor_headers)


def test_admin_can_manage_analysts_and_viewers(anon_client, team):
    org_id, m = team
    r = _set_role(anon_client, org_id, m["a"][1], m["v"][0], "analyst")
    assert r.status_code == 200 and r.json()["role"] == "analyst"
    assert _set_role(anon_client, org_id, m["a"][1], m["s"][0], "admin").status_code == 200


def test_admin_cannot_touch_or_create_owners(anon_client, team):
    org_id, m = team
    assert _set_role(anon_client, org_id, m["a"][1], m["v"][0], "owner").status_code == 403
    assert _set_role(anon_client, org_id, m["a"][1], m["o"][0], "viewer").status_code == 403


def test_analyst_and_viewer_cannot_change_roles(anon_client, team):
    org_id, m = team
    assert _set_role(anon_client, org_id, m["s"][1], m["v"][0], "analyst").status_code == 403
    assert _set_role(anon_client, org_id, m["v"][1], m["v"][0], "owner").status_code == 403


def test_owner_can_promote_and_demote_owners(anon_client, team):
    org_id, m = team
    assert _set_role(anon_client, org_id, m["o"][1], m["v"][0], "owner").status_code == 200
    assert _set_role(anon_client, org_id, m["o"][1], m["o2"][0], "admin").status_code == 200


def test_last_owner_cannot_be_demoted(anon_client, team):
    org_id, m = team
    _set_role(anon_client, org_id, m["o"][1], m["o2"][0], "admin")  # now only 'o' is an owner
    assert _set_role(anon_client, org_id, m["o"][1], m["o"][0], "admin").status_code == 409


def test_unknown_member_and_invalid_role(anon_client, team):
    org_id, m = team
    assert _set_role(anon_client, org_id, m["o"][1], 99999, "viewer").status_code == 404
    assert _set_role(anon_client, org_id, m["o"][1], m["v"][0], "superuser").status_code == 422


# --- removing members / leaving -----------------------------------------------------------------


def _remove(c, org_id, actor_headers, target_id):
    return c.delete(f"/orgs/{org_id}/members/{target_id}", headers=actor_headers)


def test_admin_removes_lower_roles_but_not_owners(anon_client, team):
    org_id, m = team
    assert _remove(anon_client, org_id, m["a"][1], m["v"][0]).status_code == 204
    assert _remove(anon_client, org_id, m["a"][1], m["o"][0]).status_code == 403


def test_analyst_cannot_remove_others(anon_client, team):
    org_id, m = team
    assert _remove(anon_client, org_id, m["s"][1], m["v"][0]).status_code == 403


def test_removed_member_loses_access_immediately(anon_client, team):
    org_id, m = team
    assert anon_client.get(f"/orgs/{org_id}", headers=m["v"][1]).status_code == 200
    _remove(anon_client, org_id, m["o"][1], m["v"][0])
    assert anon_client.get(f"/orgs/{org_id}", headers=m["v"][1]).status_code == 404


def test_member_can_leave_when_they_have_another_org(anon_client, team):
    org_id, m = team  # every team member also has their personal workspace
    assert _remove(anon_client, org_id, m["v"][1], m["v"][0]).status_code == 204


def test_cannot_leave_your_only_organization(anon_client, make_user):
    uid, h, org = make_user("solo@x.io")
    assert _remove(anon_client, org, h, uid).status_code == 409


def test_last_owner_cannot_leave_or_be_removed(anon_client, team):
    org_id, m = team
    _remove(anon_client, org_id, m["o"][1], m["o2"][0])  # remove the second owner
    assert _remove(anon_client, org_id, m["o"][1], m["o"][0]).status_code == 409


def test_remove_unknown_member_404(anon_client, team):
    org_id, m = team
    assert _remove(anon_client, org_id, m["o"][1], 99999).status_code == 404


# --- header-based context (used by tenant-scoped routes in 4.3) ---------------------------------


def test_header_membership_dependency(db_session, anon_client, make_user):
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient

    from app.core.db import get_db
    from app.modules.organizations.deps import (
        OrgMember,
        get_header_membership,
        require_role,
    )

    probe = FastAPI()
    probe.dependency_overrides[get_db] = lambda: db_session

    @probe.get("/whoami")
    def whoami(m: OrgMember):
        return {"org": m.organization_id, "role": m.role}

    analyst_gate = Depends(require_role(Role.analyst, source=get_header_membership))

    @probe.get("/analyst-only", dependencies=[analyst_gate])
    def analyst_only():
        return {"ok": True}

    uid, h, org = make_user("a@x.io")
    _, other_h, other_org = make_user("b@x.io")
    c = TestClient(probe)
    assert c.get("/whoami", headers=h).status_code == 400  # header missing
    assert c.get("/whoami", headers={**h, "X-Organization-Id": str(org)}).json() == {"org": org, "role": "owner"}
    assert c.get("/whoami", headers={**h, "X-Organization-Id": str(other_org)}).status_code == 404
    assert c.get("/whoami", headers={**h, "X-Organization-Id": "abc"}).status_code == 422
    assert c.get("/analyst-only", headers={**h, "X-Organization-Id": str(org)}).status_code == 200
    service.set_member_role(db_session, service.get_membership(db_session, org, uid), uid, Role.owner)
    other_user = db_session.query(User).filter_by(email="b@x.io").one()
    service.add_member(db_session, org, other_user.id, Role.viewer)
    assert c.get("/analyst-only", headers={**other_h, "X-Organization-Id": str(org)}).status_code == 403


def test_role_ordering():
    assert Role.viewer.rank < Role.analyst.rank < Role.admin.rank < Role.owner.rank
    assert Role.admin.at_least(Role.analyst) and not Role.viewer.at_least(Role.analyst)
