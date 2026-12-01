import pytest


@pytest.fixture()
def api_id(client):
    return client.post("/apis", json={"name": "crAPI", "base_url": "http://localhost:8888"}).json()["id"]


def _add(client, api_id, path="/users/{id}", method="GET", **extra):
    return client.post(f"/apis/{api_id}/endpoints", json={"path": path, "method": method, **extra})


def test_add_and_list(client, api_id):
    r = _add(client, api_id, auth_required=True)
    assert r.status_code == 201
    body = r.json()
    assert body["source"] == "manual"
    assert body["spec_status"] == "undocumented"
    assert body["auth_required"] is True
    assert client.get(f"/apis/{api_id}/endpoints").json()[0]["path"] == "/users/{id}"


def test_auth_required_defaults_unknown(client, api_id):
    assert _add(client, api_id).json()["auth_required"] is None


def test_duplicate_method_path_conflict(client, api_id):
    _add(client, api_id)
    assert _add(client, api_id).status_code == 409
    assert _add(client, api_id, method="POST").status_code == 201  # same path, other method


def test_same_path_allowed_on_different_apis(client, api_id):
    other = client.post("/apis", json={"name": "Other", "base_url": "http://x.io"}).json()["id"]
    assert _add(client, api_id).status_code == 201
    assert _add(client, other).status_code == 201


@pytest.mark.parametrize("path", ["users", "/a?b=1", "/a b", "/a#x", ""])
def test_bad_path_rejected(client, api_id, path):
    assert _add(client, api_id, path=path).status_code == 422


def test_bad_method_rejected(client, api_id):
    assert _add(client, api_id, method="FETCH").status_code == 422


def test_unknown_api_404(client):
    assert _add(client, 999).status_code == 404
    assert client.get("/apis/999/endpoints").status_code == 404


def test_delete_endpoint(client, api_id):
    eid = _add(client, api_id).json()["id"]
    assert client.delete(f"/apis/{api_id}/endpoints/{eid}").status_code == 204
    assert client.delete(f"/apis/{api_id}/endpoints/{eid}").status_code == 404
    assert client.get(f"/apis/{api_id}/endpoints").json() == []


def test_cannot_delete_endpoint_via_other_api(client, api_id):
    other = client.post("/apis", json={"name": "Other", "base_url": "http://x.io"}).json()["id"]
    eid = _add(client, api_id).json()["id"]
    assert client.delete(f"/apis/{other}/endpoints/{eid}").status_code == 404


def test_deleting_api_cascades_endpoints(client, api_id, db_session):
    from app.modules.inventory.models import Endpoint

    _add(client, api_id)
    client.delete(f"/apis/{api_id}")
    assert db_session.query(Endpoint).count() == 0
