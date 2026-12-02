import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.db import get_db
from app.modules.inventory import service
from app.modules.inventory.deps import AuthorizedApiDep
from app.modules.inventory.models import Api


def test_require_authorized_raises_when_not_authorized():
    with pytest.raises(service.NotAuthorizedError):
        service.require_authorized(Api(name="x", base_url="http://x", authorized=False))


def test_require_authorized_returns_api_when_authorized():
    api = Api(name="x", base_url="http://x", authorized=True)
    assert service.require_authorized(api) is api


def test_authorized_dependency_gates_routes(client, db_session):
    probe = FastAPI()
    probe.dependency_overrides[get_db] = lambda: db_session

    @probe.post("/apis/{api_id}/probe")
    def probe_route(api: AuthorizedApiDep):
        return {"ok": api.id}

    api_id = client.post("/apis", json={"name": "A", "base_url": "http://a.io"}).json()["id"]
    probe_client = TestClient(probe, headers=dict(client.headers))
    assert probe_client.post(f"/apis/{api_id}/probe").status_code == 403
    client.patch(f"/apis/{api_id}", json={"authorized": True})
    assert probe_client.post(f"/apis/{api_id}/probe").json() == {"ok": api_id}
    assert probe_client.post("/apis/999/probe").status_code == 404
