def test_security_headers_on_every_response(anon_client):
    r = anon_client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in r.headers  # dev runs over plain HTTP
    assert anon_client.get("/apis").headers["x-frame-options"] == "DENY"  # also on error responses


def test_a_route_can_keep_its_own_header(client, monkeypatch):
    # Report downloads set their own CSP and must not be overwritten; the middleware only fills gaps.
    from app.main import app

    @app.get("/__own_header", include_in_schema=False)
    def own():
        from fastapi import Response

        return Response("x", headers={"X-Frame-Options": "SAMEORIGIN"})

    assert client.get("/__own_header").headers["x-frame-options"] == "SAMEORIGIN"


def test_docs_are_only_exposed_in_dev():
    """Checked in a fresh interpreter so the app is built with the production settings."""
    import os
    import subprocess
    import sys

    code = "from app.main import app; print(app.docs_url, app.redoc_url, app.openapi_url)"

    def run(env_name):
        env = {**os.environ, "ENVIRONMENT": env_name, "SECRET_KEY": "k" * 40, "SUPERADMIN_EMAIL": ""}
        return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout.split()

    assert run("prod") == ["None", "None", "None"]
    assert run("dev") == ["/docs", "/redoc", "/openapi.json"]
