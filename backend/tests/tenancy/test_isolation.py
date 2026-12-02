"""Multi-tenancy: one organization must never read or change another's data, and roles are enforced."""

import pytest

from app.modules.findings import service as findings
from app.modules.findings.models import Finding
from app.modules.findings.schemas import FindingDraft, Severity
from app.modules.inventory.models import Api
from app.modules.openapi.models import ApiSpec
from app.modules.organizations import service as orgs
from app.modules.organizations.schemas import Role
from tests.openapi.specs import OPENAPI3, as_bytes


@pytest.fixture()
def tenant(anon_client, register_user):
    """Factory: register a user and return (headers scoped to their workspace, org id, user id)."""

    def make(email: str):
        body = register_user(email)
        headers = {"Authorization": f"Bearer {body['access_token']}"}
        org_id = anon_client.get("/orgs", headers=headers).json()[0]["id"]
        return {**headers, "X-Organization-Id": str(org_id)}, org_id, body["user"]["id"]

    return make


@pytest.fixture()
def world(anon_client, tenant, db_session):
    """Tenant A owns an authorized API with an endpoint, a spec and a finding. Tenant B is separate."""
    a_h, a_org, a_uid = tenant("a@x.io")
    b_h, b_org, _ = tenant("b@x.io")
    api = anon_client.post(
        "/apis", json={"name": "Shop", "base_url": "http://shop.io", "authorized": True}, headers=a_h
    ).json()
    anon_client.post(f"/apis/{api['id']}/endpoints", json={"path": "/x", "method": "GET"}, headers=a_h)
    anon_client.post(f"/apis/{api['id']}/spec/upload", files={"file": ("s.json", as_bytes(OPENAPI3))}, headers=a_h)
    row = db_session.get(Api, api["id"])
    finding, _ = findings.record_finding(
        db_session,
        row,
        FindingDraft(check_id="c", title="A's finding", description="d", severity=Severity.high, method="GET", path="/x"),
    )
    db_session.commit()
    return {"a": a_h, "b": b_h, "a_org": a_org, "b_org": b_org, "a_uid": a_uid, "api": api["id"], "finding": finding.id}


# --- data written by one tenant is invisible to another ------------------------------------------


def test_other_tenant_sees_nothing_in_lists_and_summaries(anon_client, world):
    b = world["b"]
    assert anon_client.get("/apis", headers=b).json() == []
    s = anon_client.get("/apis/summary", headers=b).json()
    assert (s["total_apis"], s["total_endpoints"]) == (0, 0)
    assert anon_client.get("/findings", headers=b).json() == {"items": [], "total": 0}
    assert anon_client.get("/findings/summary", headers=b).json()["total"] == 0
    # ...while the owner still sees everything
    assert len(anon_client.get("/apis", headers=world["a"]).json()) == 1
    assert anon_client.get("/apis/summary", headers=world["a"]).json()["total_endpoints"] > 0


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/apis/{api}", {}),
        ("patch", "/apis/{api}", {"json": {"name": "hijacked"}}),
        ("delete", "/apis/{api}", {}),
        ("get", "/apis/{api}/endpoints", {}),
        ("post", "/apis/{api}/endpoints", {"json": {"path": "/evil", "method": "GET"}}),
        ("delete", "/apis/{api}/endpoints/1", {}),
        ("get", "/apis/{api}/spec", {}),
        ("post", "/apis/{api}/spec/upload", {"files": {"file": ("s.json", b"{}")}}),
        ("post", "/apis/{api}/spec/url", {"json": {"url": "http://shop.io/openapi.json"}}),
        ("get", "/findings/{finding}", {}),
        ("patch", "/findings/{finding}", {"json": {"status": "fixed"}}),
    ],
)
def test_other_tenant_cannot_reach_resources_by_id(anon_client, world, method, path, kwargs):
    url = path.format(api=world["api"], finding=world["finding"])
    r = getattr(anon_client, method)(url, headers=world["b"], **kwargs)
    assert r.status_code == 404, f"{method.upper()} {url} -> {r.status_code}"


def test_other_tenant_cannot_filter_into_foreign_findings(anon_client, world):
    r = anon_client.get("/findings", params={"api_id": world["api"]}, headers=world["b"])
    assert r.json()["total"] == 0


def test_foreign_data_is_untouched_after_attempted_attacks(anon_client, world, db_session):
    b = world["b"]
    anon_client.patch(f"/apis/{world['api']}", json={"name": "hijacked"}, headers=b)
    anon_client.delete(f"/apis/{world['api']}", headers=b)
    anon_client.patch(f"/findings/{world['finding']}", json={"status": "false_positive"}, headers=b)
    db_session.expire_all()
    assert db_session.get(Api, world["api"]).name == "Shop"
    assert db_session.get(Finding, world["finding"]).status == "open"
    assert db_session.query(ApiSpec).count() == 1


def test_cannot_use_another_tenants_organization_header(anon_client, world):
    forged = {**world["b"], "X-Organization-Id": str(world["a_org"])}
    for path in ["/apis", "/apis/summary", "/findings", "/findings/summary"]:
        assert anon_client.get(path, headers=forged).status_code == 404, path
    assert anon_client.post("/apis", json={"name": "x", "base_url": "http://x.io"}, headers=forged).status_code == 404


def test_organization_header_is_required_and_validated(anon_client, world):
    no_header = {"Authorization": world["a"]["Authorization"]}
    assert anon_client.get("/apis", headers=no_header).status_code == 400
    assert anon_client.get("/apis", headers={**no_header, "X-Organization-Id": "abc"}).status_code == 422
    assert anon_client.get("/apis", headers={**no_header, "X-Organization-Id": "99999"}).status_code == 404


def test_names_are_unique_per_organization_not_globally(anon_client, world):
    r = anon_client.post("/apis", json={"name": "Shop", "base_url": "http://b.io"}, headers=world["b"])
    assert r.status_code == 201  # same name as tenant A's API
    assert anon_client.post("/apis", json={"name": "Shop", "base_url": "http://b.io"}, headers=world["b"]).status_code == 409
    assert len(anon_client.get("/apis", headers=world["a"]).json()) == 1


def test_one_user_in_two_organizations_sees_each_separately(anon_client, world):
    a = world["a"]
    second = anon_client.post("/orgs", json={"name": "Second"}, headers=a).json()
    in_second = {**a, "X-Organization-Id": str(second["id"])}
    assert anon_client.get("/apis", headers=in_second).json() == []
    anon_client.post("/apis", json={"name": "Other", "base_url": "http://o.io"}, headers=in_second)
    assert [x["name"] for x in anon_client.get("/apis", headers=a).json()] == ["Shop"]
    assert [x["name"] for x in anon_client.get("/apis", headers=in_second).json()] == ["Other"]


def test_deleting_an_organization_deletes_its_data(anon_client, world, db_session):
    anon_client.post("/orgs", json={"name": "Spare"}, headers=world["a"])  # a second org so deletion is allowed
    assert anon_client.delete(f"/orgs/{world['a_org']}", headers=world["a"]).status_code == 204
    assert db_session.query(Api).count() == 0
    assert db_session.query(Finding).count() == 0
    assert db_session.query(ApiSpec).count() == 0


def test_finding_organization_follows_its_api(world, db_session):
    assert db_session.get(Finding, world["finding"]).organization_id == world["a_org"]


# --- roles ---------------------------------------------------------------------------------------


@pytest.fixture()
def member(anon_client, tenant, db_session, world):
    """Factory: a user who joins tenant A's organization with the given role."""

    def make(role: Role):
        h, _, uid = tenant(f"{role.value}@x.io")
        orgs.add_member(db_session, world["a_org"], uid, role)
        return {"Authorization": h["Authorization"], "X-Organization-Id": str(world["a_org"])}, uid

    return make


def test_viewer_can_read_everything_but_change_nothing(anon_client, world, member):
    h, _ = member(Role.viewer)
    api, finding = world["api"], world["finding"]
    for path in ["/apis", "/apis/summary", f"/apis/{api}", f"/apis/{api}/endpoints", f"/apis/{api}/spec", "/findings", f"/findings/{finding}", "/findings/summary"]:
        assert anon_client.get(path, headers=h).status_code == 200, path
    writes = [
        anon_client.post("/apis", json={"name": "n", "base_url": "http://n.io"}, headers=h),
        anon_client.patch(f"/apis/{api}", json={"notes": "x"}, headers=h),
        anon_client.delete(f"/apis/{api}", headers=h),
        anon_client.post(f"/apis/{api}/endpoints", json={"path": "/n", "method": "GET"}, headers=h),
        anon_client.delete(f"/apis/{api}/endpoints/1", headers=h),
        anon_client.post(f"/apis/{api}/spec/upload", files={"file": ("s.json", as_bytes(OPENAPI3))}, headers=h),
        anon_client.post(f"/apis/{api}/spec/url", json={"url": "http://shop.io/o.json"}, headers=h),
        anon_client.patch(f"/findings/{finding}", json={"status": "fixed"}, headers=h),
    ]
    assert [r.status_code for r in writes] == [403] * len(writes)


def test_analyst_can_manage_inventory_and_triage(anon_client, world, member):
    h, _ = member(Role.analyst)
    r = anon_client.post("/apis", json={"name": "Mine", "base_url": "http://m.io"}, headers=h)
    assert r.status_code == 201
    assert anon_client.post(f"/apis/{r.json()['id']}/endpoints", json={"path": "/m", "method": "GET"}, headers=h).status_code == 201
    assert anon_client.patch(f"/findings/{world['finding']}", json={"status": "confirmed"}, headers=h).status_code == 200
    assert anon_client.delete(f"/apis/{r.json()['id']}", headers=h).status_code == 204


def test_only_admins_can_grant_testing_authorization(anon_client, world, member):
    analyst, _ = member(Role.analyst)
    admin, admin_uid = member(Role.admin)

    # An analyst may not register an API as already authorized, nor flip an existing one on.
    r = anon_client.post("/apis", json={"name": "N", "base_url": "http://n.io", "authorized": True}, headers=analyst)
    assert r.status_code == 403
    plain = anon_client.post("/apis", json={"name": "P", "base_url": "http://p.io"}, headers=analyst).json()
    assert anon_client.patch(f"/apis/{plain['id']}", json={"authorized": True}, headers=analyst).status_code == 403
    assert anon_client.get(f"/apis/{plain['id']}", headers=analyst).json()["authorized"] is False

    # An admin can, and the grant is attributed.
    granted = anon_client.patch(f"/apis/{plain['id']}", json={"authorized": True}, headers=admin).json()
    assert granted["authorized"] is True and granted["authorized_by_user_id"] == admin_uid and granted["authorized_at"]

    # Anyone with write access may revoke; the attribution is cleared.
    revoked = anon_client.patch(f"/apis/{plain['id']}", json={"authorized": False}, headers=analyst).json()
    assert revoked["authorized"] is False and revoked["authorized_by_user_id"] is None and revoked["authorized_at"] is None


def test_grant_attribution_on_create_and_idempotent_patch(anon_client, world):
    a = world["a"]
    shop = anon_client.get(f"/apis/{world['api']}", headers=a).json()
    assert shop["authorized_by_user_id"] == world["a_uid"] and shop["authorized_at"]
    again = anon_client.patch(f"/apis/{world['api']}", json={"authorized": True, "notes": "n"}, headers=a).json()
    assert again["authorized_at"] == shop["authorized_at"]  # re-sending true does not re-stamp


def test_viewer_cannot_trigger_outbound_fetch_even_on_authorized_api(anon_client, world, member):
    h, _ = member(Role.viewer)
    r = anon_client.post(f"/apis/{world['api']}/spec/url", json={"url": "http://shop.io/o.json"}, headers=h)
    assert r.status_code == 403
