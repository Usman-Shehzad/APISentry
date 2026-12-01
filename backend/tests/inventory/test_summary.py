def _api(client, name, authorized=False):
    return client.post("/apis", json={"name": name, "base_url": "http://x.io", "authorized": authorized}).json()["id"]


def _ep(client, api_id, path, method="GET", auth=None):
    client.post(f"/apis/{api_id}/endpoints", json={"path": path, "method": method, "auth_required": auth})


def test_empty_summary(client):
    r = client.get("/apis/summary")
    assert r.status_code == 200
    assert r.json() == {
        "total_apis": 0,
        "authorized_apis": 0,
        "total_endpoints": 0,
        "unauthenticated_endpoints": 0,
        "unknown_auth_endpoints": 0,
        "undocumented_endpoints": 0,
        "endpoints_by_method": {},
    }


def test_summary_counts(client):
    a = _api(client, "A", authorized=True)
    b = _api(client, "B")
    _ep(client, a, "/x", "GET", auth=True)
    _ep(client, a, "/y", "GET", auth=False)
    _ep(client, a, "/y", "POST")
    _ep(client, b, "/z", "GET", auth=False)
    body = client.get("/apis/summary").json()
    assert body["total_apis"] == 2
    assert body["authorized_apis"] == 1
    assert body["total_endpoints"] == 4
    assert body["unauthenticated_endpoints"] == 2
    assert body["unknown_auth_endpoints"] == 1
    assert body["undocumented_endpoints"] == 4
    assert body["endpoints_by_method"] == {"GET": 3, "POST": 1}


def test_summary_route_not_shadowed_by_id(client):
    assert client.get("/apis/summary").status_code == 200
