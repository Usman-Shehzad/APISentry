VALID = {"name": "crAPI", "base_url": "http://localhost:8888/"}


def test_create_api_defaults_unauthorized(client):
    r = client.post("/apis", json=VALID)
    assert r.status_code == 201
    body = r.json()
    assert body["authorized"] is False
    assert body["base_url"] == "http://localhost:8888"
    assert body["environment"] == "dev"
    assert body["auth_type"] == "none"


def test_get_and_list(client):
    api_id = client.post("/apis", json=VALID).json()["id"]
    assert client.get(f"/apis/{api_id}").json()["name"] == "crAPI"
    assert len(client.get("/apis").json()) == 1


def test_get_missing_returns_404(client):
    assert client.get("/apis/999").status_code == 404


def test_invalid_base_url_rejected(client):
    for bad in ["localhost:8888", "ftp://x", "http://", "not a url"]:
        r = client.post("/apis", json={**VALID, "base_url": bad})
        assert r.status_code == 422, bad


def test_duplicate_name_conflict(client):
    client.post("/apis", json=VALID)
    assert client.post("/apis", json=VALID).status_code == 409


def test_invalid_enums_rejected(client):
    assert client.post("/apis", json={**VALID, "environment": "moon"}).status_code == 422


def _create(client, **over):
    return client.post("/apis", json={**VALID, **over}).json()


def test_patch_partial_update(client):
    api = _create(client)
    r = client.patch(f"/apis/{api['id']}", json={"authorized": True, "environment": "lab"})
    assert r.status_code == 200
    body = r.json()
    assert body["authorized"] is True
    assert body["environment"] == "lab"
    assert body["name"] == "crAPI"  # untouched


def test_patch_validates_and_normalizes_url(client):
    api = _create(client)
    assert client.patch(f"/apis/{api['id']}", json={"base_url": "nope"}).status_code == 422
    r = client.patch(f"/apis/{api['id']}", json={"base_url": "https://x.io/"})
    assert r.json()["base_url"] == "https://x.io"


def test_patch_ignores_null_for_required_fields_but_clears_notes(client):
    api = _create(client, notes="hi")
    r = client.patch(f"/apis/{api['id']}", json={"name": None, "notes": None})
    assert r.json()["name"] == "crAPI"
    assert r.json()["notes"] is None


def test_patch_duplicate_name_conflict(client):
    _create(client)
    other = _create(client, name="Juice Shop")
    r = client.patch(f"/apis/{other['id']}", json={"name": "crAPI"})
    assert r.status_code == 409


def test_patch_missing_returns_404(client):
    assert client.patch("/apis/999", json={"notes": "x"}).status_code == 404


def test_delete(client):
    api = _create(client)
    assert client.delete(f"/apis/{api['id']}").status_code == 204
    assert client.get(f"/apis/{api['id']}").status_code == 404
    assert client.delete(f"/apis/{api['id']}").status_code == 404
