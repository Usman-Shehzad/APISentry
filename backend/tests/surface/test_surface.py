from app.modules.findings.models import Finding
from app.modules.surface.service import group_name, worst


def add(client, api, path, method="GET", **kw):
    return client.post(f"/apis/{api}/endpoints", json={"path": path, "method": method, **kw}).json()["id"]


def finding(db, org, api, endpoint_id, severity, status="open", n=0):
    db.add(Finding(organization_id=org, api_id=api, endpoint_id=endpoint_id, check_id=f"x.{n}", fingerprint=f"{endpoint_id}{n}",
                   title="t", description="d", severity=severity, confidence="high", status=status))  # fmt: skip
    db.commit()


def test_group_name_and_worst():
    assert group_name("/users/{id}") == "users" and group_name("/{id}") == "/" and group_name("/") == "/"
    assert worst(["low", "critical", "medium"]) == "critical" and worst([]) is None


def test_groups_flags_and_findings(client, db_session):
    api = client.post("/apis", json={"name": "S", "base_url": "http://s.test"}).json()["id"]
    a = add(client, api, "/users", auth_required=False)
    b = add(client, api, "/users/{id}", auth_required=True)
    c = add(client, api, "/orders", "POST")
    finding(db_session, client.org_id, api, a, "low")
    finding(db_session, client.org_id, api, a, "high", n=1)
    finding(db_session, client.org_id, api, b, "critical", status="fixed")  # resolved: ignored
    finding(db_session, client.org_id, api, c, "medium", status="confirmed")
    s = client.get(f"/apis/{api}/surface").json()
    assert s["total_endpoints"] == 3 and s["unauthenticated"] == 1 and s["auth_unknown"] == 1
    assert s["undocumented"] == 3 and s["with_findings"] == 2
    g = {x["name"]: x for x in s["groups"]}
    assert set(g) == {"users", "orders"} and len(g["users"]["endpoints"]) == 2
    assert g["users"]["worst_severity"] == "high" and g["users"]["open_findings"] == 2
    assert g["orders"]["worst_severity"] == "medium"
    assert [x["name"] for x in s["groups"]] == ["orders", "users"]


def test_empty_and_tenant_scoped(anon_client, client, register_user):
    api = client.post("/apis", json={"name": "S", "base_url": "http://s.test"}).json()["id"]
    assert client.get(f"/apis/{api}/surface").json()["groups"] == []
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.get(f"/apis/{api}/surface", headers=oh).status_code == 404
