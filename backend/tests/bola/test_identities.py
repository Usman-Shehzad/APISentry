import pytest

from app.core.crypto import decrypt, encrypt
from app.modules.bola.models import TestIdentity


def test_crypto_roundtrip_and_rejects_bad_token():
    from app.core.crypto import DecryptionError

    token = encrypt("abc123")
    assert token != "abc123" and decrypt(token) == "abc123"
    assert encrypt("abc123") != encrypt("abc123")  # Fernet is randomized
    with pytest.raises(DecryptionError):
        decrypt("not-a-token")


@pytest.fixture()
def api(client):
    return client.post("/apis", json={"name": "T", "base_url": "http://t.io", "authorized": True}).json()["id"]


def create(client, api, **over):
    body = {"label": "User A", "secret": "tokA", **over}
    return client.post(f"/apis/{api}/test-identities", json=body)


def test_create_returns_no_secret_and_stores_encrypted(client, api, db_session):
    r = create(client, api, note="the attacker baseline")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["label"] == "User A" and body["secret_set"] is True and body["header_name"] == "Authorization"
    assert "secret" not in body and "secret_encrypted" not in body and "tokA" not in str(body)

    row = db_session.query(TestIdentity).filter_by(id=body["id"]).one()
    assert row.secret_encrypted != "tokA" and decrypt(row.secret_encrypted) == "tokA"


def test_duplicate_label_per_api_is_409_but_ok_on_another_api(client, api):
    assert create(client, api).status_code == 201
    assert create(client, api).status_code == 409
    other = client.post("/apis", json={"name": "T2", "base_url": "http://t2.io"}).json()["id"]
    assert create(client, other).status_code == 201


def test_update_changes_fields_and_rotates_secret(client, api, db_session):
    ident = create(client, api).json()
    r = client.patch(f"/apis/{api}/test-identities/{ident['id']}", json={"label": "User B", "secret": "tokB", "token_prefix": "Token "})
    assert r.status_code == 200 and r.json()["label"] == "User B" and r.json()["token_prefix"] == "Token "
    row = db_session.query(TestIdentity).filter_by(id=ident["id"]).one()
    assert decrypt(row.secret_encrypted) == "tokB"


def test_update_without_secret_keeps_the_old_one(client, api, db_session):
    ident = create(client, api).json()
    client.patch(f"/apis/{api}/test-identities/{ident['id']}", json={"note": "renamed note"})
    row = db_session.query(TestIdentity).filter_by(id=ident["id"]).one()
    assert decrypt(row.secret_encrypted) == "tokA" and row.note == "renamed note"


def test_list_and_delete(client, api):
    a = create(client, api).json()
    create(client, api, label="User B", secret="tokB")
    listed = client.get(f"/apis/{api}/test-identities").json()
    assert [i["label"] for i in listed] == ["User A", "User B"] and all("secret" not in i for i in listed)
    assert client.delete(f"/apis/{api}/test-identities/{a['id']}").status_code == 204
    assert [i["label"] for i in client.get(f"/apis/{api}/test-identities").json()] == ["User B"]
    assert client.delete(f"/apis/{api}/test-identities/{a['id']}").status_code == 404


def test_roles_and_tenancy(anon_client, client, api, register_user, db_session):
    from app.modules.organizations import service as orgs
    from app.modules.organizations.schemas import Role

    create(client, api)
    # Viewer may read but not write.
    body = register_user("v@x.io")
    orgs.add_member(db_session, client.org_id, body["user"]["id"], Role.viewer)
    vh = {"Authorization": f"Bearer {body['access_token']}", "X-Organization-Id": str(client.org_id)}
    assert anon_client.get(f"/apis/{api}/test-identities", headers=vh).status_code == 200
    assert anon_client.post(f"/apis/{api}/test-identities", json={"label": "X", "secret": "s"}, headers=vh).status_code == 403
    # Another tenant cannot see or touch this API's identities.
    other = register_user("o@x.io")
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    oh["X-Organization-Id"] = str(anon_client.get("/orgs", headers=oh).json()[0]["id"])
    assert anon_client.get(f"/apis/{api}/test-identities", headers=oh).status_code == 404
    assert anon_client.post(f"/apis/{api}/test-identities", json={"label": "X", "secret": "s"}, headers=oh).status_code == 404


def test_identities_are_audited_without_leaking_the_secret(client, api):
    ident = create(client, api).json()
    client.patch(f"/apis/{api}/test-identities/{ident['id']}", json={"secret": "rotated"})
    client.delete(f"/apis/{api}/test-identities/{ident['id']}")
    items = client.get("/audit-logs", params={"category": "identity"}).json()["items"]
    assert [e["action"] for e in items] == ["identity.deleted", "identity.updated", "identity.created"]
    assert "tokA" not in str(items) and "rotated" not in str(items)


def test_identity_cannot_be_reached_through_another_apis_url(client, api):
    """Same org, two APIs: API 2's URL must not touch API 1's identity (per-API scoping)."""
    ident = create(client, api).json()
    other = client.post("/apis", json={"name": "Other", "base_url": "http://o.io"}).json()["id"]
    assert client.patch(f"/apis/{other}/test-identities/{ident['id']}", json={"note": "x"}).status_code == 404
    assert client.delete(f"/apis/{other}/test-identities/{ident['id']}").status_code == 404
    # The identity is unchanged and still only on its own API.
    assert client.get(f"/apis/{other}/test-identities").json() == []
    assert len(client.get(f"/apis/{api}/test-identities").json()) == 1
