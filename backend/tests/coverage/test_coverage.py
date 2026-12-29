from app.modules.coverage import service
from app.modules.findings.models import Finding
from app.modules.scans.models import ScanRun


def make_api(client, name="A"):
    return client.post("/apis", json={"name": name, "base_url": f"http://{name.lower()}.test"}).json()["id"]


def add_run(db, org_id, api_id, results):
    db.add(ScanRun(organization_id=org_id, api_id=api_id, status="completed", modules=[r["module"] for r in results],
                   results=results))  # fmt: skip
    db.commit()


def add_finding(db, org_id, api_id, category, status="open", severity="high", n=0):
    db.add(Finding(organization_id=org_id, api_id=api_id, check_id=f"x.{category}{n}", fingerprint=f"{category}{status}{n}",
                   title="t", description="d", severity=severity, confidence="high", owasp_category=category,
                   status=status))  # fmt: skip
    db.commit()


def cats(client, **params):
    body = client.get("/coverage", params=params).json()
    return {c["key"]: c for c in body["categories"]}


def test_lists_all_ten_categories_and_uncovered_ones(client):
    c = cats(client)
    assert list(c) == [f"API{i}" for i in range(1, 11)]
    assert {k for k, v in c.items() if v["state"] == "not_covered"} == {"API6", "API7", "API10"}
    assert c["API1"]["state"] == "untested" and c["API1"]["modules"] == ["bola"]


def test_state_follows_scans_and_findings(client, db_session):
    api = make_api(client)
    org = client.org_id
    add_run(db_session, org, api, [{"module": "bola", "status": "ok"}, {"module": "auth", "status": "failed"}])
    c = cats(client)
    assert c["API1"]["state"] == "clear" and c["API1"]["modules_run"] == ["bola"] and c["API1"]["apis_tested"] == 1
    assert c["API2"]["state"] == "untested"  # a failed or skipped module is not coverage
    add_finding(db_session, org, api, "API1:2023", severity="critical")
    c = cats(client)
    assert c["API1"]["state"] == "findings" and c["API1"]["unresolved"]["critical"] == 1


def test_resolved_findings_do_not_count_and_uncovered_with_findings_shows_them(client, db_session):
    api = make_api(client)
    add_finding(db_session, client.org_id, api, "API1:2023", status="fixed")
    add_finding(db_session, client.org_id, api, "API1:2023", status="false_positive", n=1)
    add_finding(db_session, client.org_id, api, "API10:2023", status="confirmed")
    c = cats(client)
    assert c["API1"]["unresolved_total"] == 0
    assert c["API10"]["state"] == "findings" and c["API10"]["unresolved_total"] == 1


def test_api_filter_and_org_scoping(anon_client, client, db_session, register_user):
    a, b = make_api(client, "A"), make_api(client, "B")
    add_run(db_session, client.org_id, a, [{"module": "bola", "status": "ok"}])
    add_finding(db_session, client.org_id, b, "API5:2023")
    assert cats(client, api_id=a)["API1"]["state"] == "clear" and cats(client, api_id=a)["API5"]["unresolved_total"] == 0
    assert cats(client, api_id=b)["API1"]["state"] == "untested" and cats(client, api_id=b)["API5"]["state"] == "findings"
    assert client.get("/coverage").json()["apis_in_scope"] == 2
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.get(f"/coverage?api_id={a}", headers=oh).status_code == 404
    theirs = anon_client.get("/coverage", headers=oh).json()
    assert theirs["apis_in_scope"] == 0 and all(c["unresolved_total"] == 0 for c in theirs["categories"])


def test_every_scan_module_in_the_map_exists():
    from app.modules.scans.schemas import MODULES

    assert {m for mods in service.COVERED_BY.values() for m in mods} <= set(MODULES)
