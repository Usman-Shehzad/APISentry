import httpx
import pytest

from tests.openapi.specs import OPENAPI3, as_bytes

BASE = "http://shop.io:8080"


@pytest.fixture()
def api_id(client):
    r = client.post("/apis", json={"name": "Shop", "base_url": BASE, "authorized": True})
    return r.json()["id"]


def _import(client, api_id, url):
    return client.post(f"/apis/{api_id}/spec/url", json={"url": url})


def _ok(_):
    return httpx.Response(200, content=as_bytes(OPENAPI3))


def test_import_from_same_origin(client, api_id, mock_upstream):
    seen = mock_upstream(_ok)
    r = _import(client, api_id, f"{BASE}/v3/api-docs")
    assert r.status_code == 200
    assert r.json()["created"] == 4
    assert r.json()["spec"]["source"] == "url"
    assert seen == [f"{BASE}/v3/api-docs"]


def test_requires_authorization(client, mock_upstream):
    seen = mock_upstream(_ok)
    api_id = client.post("/apis", json={"name": "X", "base_url": BASE}).json()["id"]
    assert _import(client, api_id, f"{BASE}/openapi.json").status_code == 403
    assert seen == []  # no outbound request was made


@pytest.mark.parametrize(
    "url",
    [
        "http://evil.io:8080/openapi.json",  # different host
        "http://shop.io/openapi.json",  # different port (80 vs 8080)
        "https://shop.io:8080/openapi.json",  # different scheme
        "http://169.254.169.254:8080/latest/meta-data",  # metadata IP
        "http://shop.io:8080@evil.io/x",  # userinfo trick
        "http://user:pw@shop.io:8080/x",  # credentials in URL
        "file:///etc/passwd",
        "ftp://shop.io:8080/x",
        "not a url",
    ],
)
def test_blocks_other_origins_without_requesting(client, api_id, mock_upstream, url):
    seen = mock_upstream(_ok)
    assert _import(client, api_id, url).status_code == 422
    assert seen == []


def test_host_match_is_case_insensitive(client, api_id, mock_upstream):
    mock_upstream(_ok)
    assert _import(client, api_id, "http://SHOP.io:8080/openapi.json").status_code == 200


def test_follows_same_origin_redirect(client, api_id, mock_upstream):
    def handler(request):
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/openapi.json"})
        return _ok(request)

    seen = mock_upstream(handler)
    assert _import(client, api_id, f"{BASE}/old").status_code == 200
    assert seen == [f"{BASE}/old", f"{BASE}/openapi.json"]


def test_blocks_redirect_to_other_origin(client, api_id, mock_upstream):
    def handler(_):
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})

    seen = mock_upstream(handler)
    assert _import(client, api_id, f"{BASE}/openapi.json").status_code == 422
    assert seen == [f"{BASE}/openapi.json"]  # the internal address was never requested


def test_redirect_loop_gives_up(client, api_id, mock_upstream):
    seen = mock_upstream(lambda _: httpx.Response(302, headers={"location": "/again"}))
    assert _import(client, api_id, f"{BASE}/start").status_code == 502
    assert len(seen) == 4


def test_upstream_errors_become_502(client, api_id, mock_upstream):
    mock_upstream(lambda _: httpx.Response(404))
    assert _import(client, api_id, f"{BASE}/nope").status_code == 502

    def boom(request):
        raise httpx.ConnectError("refused", request=request)

    mock_upstream(boom)
    assert _import(client, api_id, f"{BASE}/x").status_code == 502


def test_non_spec_response_422_and_inventory_untouched(client, api_id, mock_upstream):
    mock_upstream(lambda _: httpx.Response(200, content=b"<html>login</html>"))
    assert _import(client, api_id, f"{BASE}/x").status_code == 422
    assert client.get(f"/apis/{api_id}/endpoints").json() == []


def test_oversized_response_413(client, api_id, mock_upstream):
    mock_upstream(lambda _: httpx.Response(200, content=b" " * (5 * 1024 * 1024 + 1)))
    assert _import(client, api_id, f"{BASE}/big").status_code == 413


def test_unknown_api_404_and_bad_body_422(client, api_id, mock_upstream):
    mock_upstream(_ok)
    assert _import(client, 999, f"{BASE}/x").status_code == 404
    assert client.post(f"/apis/{api_id}/spec/url", json={}).status_code == 422
