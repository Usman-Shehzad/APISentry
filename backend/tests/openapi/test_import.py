import copy

import pytest

from tests.openapi.specs import OPENAPI3, SWAGGER2_YAML, as_bytes


@pytest.fixture()
def api_id(client):
    return client.post("/apis", json={"name": "Shop", "base_url": "http://shop.io"}).json()["id"]


def _upload(client, api_id, content: bytes, name="spec.json"):
    return client.post(f"/apis/{api_id}/spec/upload", files={"file": (name, content)})


def _endpoints(client, api_id):
    return {(e["method"], e["path"]): e for e in client.get(f"/apis/{api_id}/endpoints").json()}


def test_import_creates_documented_endpoints(client, api_id):
    r = _upload(client, api_id, as_bytes(OPENAPI3))
    assert r.status_code == 200
    body = r.json()
    assert (body["created"], body["updated"], body["marked_undocumented"]) == (4, 0, 0)
    assert body["spec"]["title"] == "Shop API"
    assert body["security_schemes"] == {"bearerAuth": "http"}
    eps = _endpoints(client, api_id)
    assert len(eps) == 4
    ep = eps[("GET", "/users/{id}/orders")]
    assert (ep["source"], ep["spec_status"], ep["auth_required"]) == ("openapi", "documented", True)
    assert eps[("GET", "/health")]["auth_required"] is False


def test_yaml_upload(client, api_id):
    assert _upload(client, api_id, SWAGGER2_YAML, "spec.yaml").json()["created"] == 2


def test_reimport_updates_in_place_and_flags_removed(client, api_id):
    _upload(client, api_id, as_bytes(OPENAPI3))
    doc = copy.deepcopy(OPENAPI3)
    del doc["paths"]["/maybe"]
    doc["paths"]["/new"] = {"get": {}}
    body = _upload(client, api_id, as_bytes(doc)).json()
    assert (body["created"], body["updated"], body["marked_undocumented"]) == (1, 3, 1)
    eps = _endpoints(client, api_id)
    assert eps[("GET", "/maybe")]["spec_status"] == "undocumented"
    assert eps[("GET", "/new")]["spec_status"] == "documented"
    assert len(eps) == 5


def test_manual_endpoint_is_adopted_by_spec(client, api_id):
    client.post(f"/apis/{api_id}/endpoints", json={"path": "/health", "method": "GET", "auth_required": True})
    body = _upload(client, api_id, as_bytes(OPENAPI3)).json()
    assert (body["created"], body["updated"]) == (3, 1)
    ep = _endpoints(client, api_id)[("GET", "/health")]
    assert (ep["source"], ep["spec_status"], ep["auth_required"]) == ("openapi", "documented", False)


def test_unrelated_manual_endpoint_becomes_undocumented(client, api_id):
    client.post(f"/apis/{api_id}/endpoints", json={"path": "/secret", "method": "GET"})
    body = _upload(client, api_id, as_bytes(OPENAPI3)).json()
    assert body["marked_undocumented"] == 0  # manual ones are already undocumented
    assert _endpoints(client, api_id)[("GET", "/secret")]["spec_status"] == "undocumented"


def test_get_spec_metadata(client, api_id):
    assert client.get(f"/apis/{api_id}/spec").status_code == 404
    _upload(client, api_id, as_bytes(OPENAPI3))
    r = client.get(f"/apis/{api_id}/spec")
    assert r.status_code == 200
    assert r.json()["title"] == "Shop API"
    assert "content" not in r.json()


def test_reimport_replaces_single_spec_row(client, api_id, db_session):
    from app.modules.openapi.models import ApiSpec

    _upload(client, api_id, as_bytes(OPENAPI3))
    _upload(client, api_id, SWAGGER2_YAML)
    assert db_session.query(ApiSpec).count() == 1
    assert client.get(f"/apis/{api_id}/spec").json()["title"] == "Legacy"


def test_invalid_file_rejected_and_inventory_untouched(client, api_id):
    r = _upload(client, api_id, b"not a spec")
    assert r.status_code == 422
    assert _endpoints(client, api_id) == {}


def test_oversized_file_rejected(client, api_id):
    r = _upload(client, api_id, b" " * (5 * 1024 * 1024 + 1))
    assert r.status_code == 413


def test_unknown_api_404(client):
    assert _upload(client, 999, as_bytes(OPENAPI3)).status_code == 404


def test_missing_file_field_422(client, api_id):
    assert client.post(f"/apis/{api_id}/spec/upload").status_code == 422


def test_deleting_api_removes_spec(client, api_id, db_session):
    from app.modules.openapi.models import ApiSpec

    _upload(client, api_id, as_bytes(OPENAPI3))
    client.delete(f"/apis/{api_id}")
    assert db_session.query(ApiSpec).count() == 0
