import pytest

from app.modules.findings import service as findings
from app.modules.findings.schemas import EvidenceDraft, FindingDraft
from app.modules.inventory.models import Api
from app.modules.organizations import service as orgs
from app.modules.organizations.schemas import Role


def mk_api(client, name="Shop"):
    return client.post("/apis", json={"name": name, "base_url": "http://x.test", "authorized": True}).json()["id"]


def add(db, api_id, check, sev, owasp, title, *, body=None, status=None, disc=""):
    api = db.get(Api, api_id)
    f, _ = findings.record_finding(
        db, api, FindingDraft(check_id=check, title=title, description="desc <b>x</b>", severity=sev, owasp_category=owasp,
                              method="GET", path="/p", discriminator=disc, remediation="Fix it",
                              evidence=[EvidenceDraft(label="Baseline", request_method="GET", request_url="http://x.test/p",
                                                      response_status=200, response_body=body)]),
    )  # fmt: skip
    if status:
        f.status = status
    db.commit()
    return f


@pytest.fixture()
def seeded(client, db_session):
    a = mk_api(client)
    add(db_session, a, "bola.x", "high", "API1:2023", "BOLA on vehicles", body="victim-data")
    add(db_session, a, "auth.x", "medium", "API2:2023", "Missing auth", disc="1")
    add(db_session, a, "spec.x", "low", "API8:2023", "Old thing", disc="2", status="fixed")
    return a


def make(client, **body):
    r = client.post("/reports", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_report_groups_findings_by_owasp_with_evidence(client, seeded):
    rep = make(client, api_id=seeded)
    html = client.get(f"/reports/{rep['id']}/html").text
    assert html.index("API1:2023") < html.index("API2:2023")  # ordered by category number
    assert "BOLA on vehicles" in html and "victim-data" in html and "Broken Object Level Authorization" in html
    assert "Old thing" not in html  # fixed finding is excluded by default
    assert rep["summary"]["unresolved"] == 2 and rep["summary"]["by_severity"]["high"] == 1


def test_include_resolved_lists_fixed_findings(client, seeded):
    rep = make(client, api_id=seeded, include_resolved=True)
    assert "Old thing" in client.get(f"/reports/{rep['id']}/html").text and rep["summary"]["resolved"] == 1


def test_risk_score_is_weighted_and_capped(client, db_session):
    a = mk_api(client)
    for i in range(5):
        add(db_session, a, "x.c", "critical", "API1:2023", f"C{i}", disc=str(i))
    assert make(client, api_id=a)["summary"]["risk_score"] == 100  # 5*25 capped
    b = mk_api(client, "Two")
    add(db_session, b, "x.h", "high", "API1:2023", "H")
    s = make(client, api_id=b)["summary"]
    assert s["risk_score"] == 10 and s["risk_label"] == "Low"


def test_hostile_content_is_escaped(client, db_session):
    a = mk_api(client)
    add(db_session, a, "x.y", "high", "API1:2023", "<script>alert(1)</script>", body="<img src=x onerror=alert(2)>")
    html = client.get(f"/reports/{make(client, api_id=a)['id']}/html").text
    assert "<script>alert(1)" not in html and "<img src=x" not in html and "&lt;script&gt;" in html


def test_org_wide_report_covers_all_apis_and_api_scope_excludes_others(client, db_session):
    a, b = mk_api(client, "A"), mk_api(client, "B")
    add(db_session, a, "x.a", "high", "API1:2023", "Only in A")
    add(db_session, b, "x.b", "high", "API1:2023", "Only in B")
    only_a = client.get(f"/reports/{make(client, api_id=a)['id']}/html").text
    assert "Only in A" in only_a and "Only in B" not in only_a
    both = client.get(f"/reports/{make(client)['id']}/html").text
    assert "Only in A" in both and "Only in B" in both


def test_long_response_bodies_are_clipped(client, db_session):
    a = mk_api(client)
    add(db_session, a, "x.y", "low", "API1:2023", "Big", body="Z" * 5000)
    html = client.get(f"/reports/{make(client, api_id=a)['id']}/html").text
    assert "Z" * 1500 in html and "Z" * 1600 not in html and "more characters not shown" in html


def test_pdf_download(client, seeded):
    rep = make(client, api_id=seeded)
    r = client.get(f"/reports/{rep['id']}/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and r.headers["content-type"] == "application/pdf"
    assert "attachment" in r.headers["content-disposition"]


def test_pdf_unavailable_gives_503_with_hint(client, seeded, monkeypatch):
    from app.modules.reports import service

    def unavailable(_html):
        raise service.PdfUnavailableError("no pango")

    monkeypatch.setattr(service, "to_pdf", unavailable)
    r = client.get(f"/reports/{make(client, api_id=seeded)['id']}/pdf")
    assert r.status_code == 503 and "HTML" in r.json()["detail"]


def test_html_is_served_as_a_locked_down_attachment(client, seeded):
    r = client.get(f"/reports/{make(client, api_id=seeded)['id']}/html")
    assert "attachment" in r.headers["content-disposition"] and r.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_scan_run_section_and_scope_validation(client, seeded):
    run = client.post(f"/apis/{seeded}/scans", json={"modules": ["spec"]}).json()
    rep = make(client, api_id=seeded, scan_run_id=run["id"])
    assert "Latest scan:" in client.get(f"/reports/{rep['id']}/html").text
    assert client.post("/reports", json={"api_id": seeded, "scan_run_id": 9999}).status_code == 404
    assert client.post("/reports", json={"scan_run_id": run["id"]}).status_code == 404
    assert client.post("/reports", json={"api_id": 9999}).status_code == 404


def test_list_get_delete_and_audit(client, seeded):
    rep = make(client, api_id=seeded, title="Q4 audit")
    assert [r["id"] for r in client.get("/reports").json()] == [rep["id"]]
    assert "html" not in client.get(f"/reports/{rep['id']}").json()
    assert client.delete(f"/reports/{rep['id']}").status_code == 204
    assert client.get(f"/reports/{rep['id']}").status_code == 404
    actions = [e["action"] for e in client.get("/audit-logs").json()["items"]]
    assert "report.generated" in actions and "report.deleted" in actions


def test_roles_and_tenant_isolation(anon_client, client, seeded, register_user, db_session):
    rep = make(client, api_id=seeded)
    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    vh = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.get(f"/reports/{rep['id']}/pdf", headers=vh).status_code == 200  # viewers may download
    assert anon_client.post("/reports", json={}, headers=vh).status_code == 403
    assert anon_client.delete(f"/reports/{rep['id']}", headers=vh).status_code == 403
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.get("/reports", headers=oh).json() == []
    assert anon_client.get(f"/reports/{rep['id']}/html", headers=oh).status_code == 404


def test_org_wide_report_never_includes_another_organizations_findings(anon_client, client, seeded, register_user):
    other = register_user("o2@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    rep = anon_client.post("/reports", json={}, headers=oh).json()
    html = anon_client.get(f"/reports/{rep['id']}/html", headers=oh).text
    assert "BOLA on vehicles" not in html and rep["summary"]["unresolved"] == 0
    assert anon_client.post("/reports", json={"api_id": seeded}, headers=oh).status_code == 404
