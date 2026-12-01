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
