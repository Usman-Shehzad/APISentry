import pytest

from app.core.config import settings
from app.modules.accounts.models import RefreshToken, User
from tests.conftest import TEST_PASSWORD

EMAIL = "analyst@example.com"


def _login(c, email=EMAIL, password=TEST_PASSWORD):
    return c.post("/auth/login", json={"email": email, "password": password})


def _refresh_cookie(response):
    return response.cookies.get(settings.refresh_cookie_name)


def _use_cookie(c, token):
    """Test client talks to the backend directly (no /api prefix), so scope the cookie to '/'."""
    c.cookies.clear()
    if token:
        c.cookies.set(settings.refresh_cookie_name, token, path="/")


# --- register ----------------------------------------------------------------------------------


def test_register_returns_token_and_sets_httponly_cookie(anon_client):
    r = anon_client.post("/auth/register", json={"email": "New@Example.com", "password": TEST_PASSWORD, "full_name": " Ann "})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "new@example.com" and body["user"]["full_name"] == "Ann"
    assert body["token_type"] == "bearer" and body["expires_in"] == settings.access_token_minutes * 60
    assert "password" not in str(body)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and f"path={settings.refresh_cookie_path}" in cookie


def test_register_duplicate_email_case_insensitive(anon_client, register_user):
    register_user(EMAIL)
    r = anon_client.post("/auth/register", json={"email": EMAIL.upper(), "password": TEST_PASSWORD})
    assert r.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": TEST_PASSWORD},
        {"email": "a@b.io", "password": "short"},
        {"email": "a@b.io", "password": " " * 12},
        {"email": "a@b.io", "password": "x" * 129},
        {"email": "a@b.io"},
    ],
)
def test_register_validation(anon_client, payload):
    assert anon_client.post("/auth/register", json=payload).status_code == 422


def test_password_is_stored_hashed(anon_client, register_user, db_session):
    register_user()
    assert db_session.query(User).one().password_hash.startswith("$argon2")


# --- login -------------------------------------------------------------------------------------


def test_login_success_and_wrong_credentials_are_indistinguishable(anon_client, register_user):
    register_user()
    assert _login(anon_client).status_code == 200
    wrong_pw = _login(anon_client, password="wrong-password-123")
    unknown = _login(anon_client, email="ghost@example.com")
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json()


def test_lockout_after_repeated_failures_blocks_even_correct_password(anon_client, register_user):
    register_user()
    for _ in range(settings.max_failed_logins):
        assert _login(anon_client, password="wrong-password-123").status_code == 401
    assert _login(anon_client).status_code == 429


def test_success_resets_failure_counter(anon_client, register_user, db_session):
    register_user()
    for _ in range(settings.max_failed_logins - 1):
        _login(anon_client, password="wrong-password-123")
    assert _login(anon_client).status_code == 200
    assert db_session.query(User).one().failed_logins == 0
    assert _login(anon_client, password="wrong-password-123").status_code == 401  # not locked


def test_inactive_user_cannot_login(anon_client, register_user, db_session):
    register_user()
    db_session.query(User).update({"is_active": False})
    db_session.commit()
    assert _login(anon_client).status_code == 401


# --- protected routes --------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/apis", "/apis/summary", "/findings", "/findings/summary", "/auth/me"])
def test_protected_routes_require_authentication(anon_client, path):
    r = anon_client.get(path)
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def test_health_and_auth_endpoints_are_public(anon_client):
    assert anon_client.get("/health").status_code == 200


def test_garbage_and_wrong_scheme_tokens_rejected(anon_client):
    assert anon_client.get("/apis", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert anon_client.get("/apis", headers={"Authorization": "Basic Zm9vOmJhcg=="}).status_code == 401


def test_token_for_deleted_or_deactivated_user_rejected(client, db_session):
    assert client.get("/auth/me").status_code == 200
    db_session.query(User).update({"is_active": False})
    db_session.commit()
    assert client.get("/auth/me").status_code == 401


def test_me(client):
    body = client.get("/auth/me").json()
    assert body["email"] == EMAIL and "password_hash" not in body


# --- refresh / logout --------------------------------------------------------------------------


def test_refresh_rotates_token_and_issues_new_access_token(anon_client, register_user):
    old = _refresh_cookie(anon_client.post("/auth/login", json={"email": register_user()["user"]["email"], "password": TEST_PASSWORD}))
    _use_cookie(anon_client, old)
    r = anon_client.post("/auth/refresh")
    assert r.status_code == 200 and r.json()["user"]["email"] == EMAIL
    new = _refresh_cookie(r)
    assert new and new != old
    anon_client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    assert anon_client.get("/auth/me").status_code == 200


def test_reusing_a_rotated_refresh_token_revokes_the_whole_session(anon_client, register_user, db_session):
    register_user()
    old = _refresh_cookie(_login(anon_client))
    _use_cookie(anon_client, old)
    new = _refresh_cookie(anon_client.post("/auth/refresh"))

    _use_cookie(anon_client, old)  # attacker replays the stolen, already-rotated token
    assert anon_client.post("/auth/refresh").status_code == 401

    _use_cookie(anon_client, new)  # the legitimate holder is signed out too
    assert anon_client.post("/auth/refresh").status_code == 401
    assert db_session.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count() == 0


def test_refresh_without_or_with_unknown_cookie(anon_client):
    assert anon_client.post("/auth/refresh").status_code == 401
    _use_cookie(anon_client, "unknown-token")
    assert anon_client.post("/auth/refresh").status_code == 401


def test_expired_refresh_token_rejected(anon_client, register_user, db_session):
    from datetime import UTC, datetime, timedelta

    register_user()
    _use_cookie(anon_client, _refresh_cookie(_login(anon_client)))
    db_session.query(RefreshToken).update({"expires_at": datetime.now(UTC) - timedelta(seconds=1)})
    db_session.commit()
    assert anon_client.post("/auth/refresh").status_code == 401


def test_logout_revokes_refresh_token(anon_client, register_user):
    register_user()
    token = _refresh_cookie(_login(anon_client))
    _use_cookie(anon_client, token)
    assert anon_client.post("/auth/logout").status_code == 204
    _use_cookie(anon_client, token)
    assert anon_client.post("/auth/refresh").status_code == 401


def test_logout_is_idempotent_without_cookie(anon_client):
    assert anon_client.post("/auth/logout").status_code == 204


def test_refresh_tokens_stored_only_as_hashes(anon_client, register_user, db_session):
    register_user()
    token = _refresh_cookie(_login(anon_client))
    assert all(token not in row.token_hash for row in db_session.query(RefreshToken))


# --- change password ---------------------------------------------------------------------------


def test_change_password_requires_current_and_signs_out_other_sessions(anon_client, register_user):
    register_user()
    login = _login(anon_client)
    anon_client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    other_session = _refresh_cookie(login)

    bad = anon_client.post("/auth/change-password", json={"current_password": "wrong-password-1", "new_password": "brand-new-password"})
    assert bad.status_code == 400
    ok = anon_client.post("/auth/change-password", json={"current_password": TEST_PASSWORD, "new_password": "brand-new-password"})
    assert ok.status_code == 204

    _use_cookie(anon_client, other_session)
    assert anon_client.post("/auth/refresh").status_code == 401
    assert _login(anon_client, password=TEST_PASSWORD).status_code == 401
    assert _login(anon_client, password="brand-new-password").status_code == 200


def test_change_password_validates_new_password_and_needs_auth(anon_client, client):
    r = client.post("/auth/change-password", json={"current_password": TEST_PASSWORD, "new_password": "short"})
    assert r.status_code == 422
    anon_client.headers.pop("Authorization", None)
    assert anon_client.post("/auth/change-password", json={"current_password": "x", "new_password": "y" * 12}).status_code == 401


def test_dev_secret_rejected_outside_dev():
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="prod")
    assert Settings(_env_file=None, environment="prod", secret_key="x" * 40).cookie_secure is True
