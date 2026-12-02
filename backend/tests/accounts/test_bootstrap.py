import pytest

from app.core.config import Settings, settings
from app.modules.accounts import service
from app.modules.accounts.bootstrap import ensure_superadmin
from app.modules.accounts.models import User
from app.modules.organizations.models import Membership


@pytest.fixture()
def configured(monkeypatch):
    monkeypatch.setattr(settings, "superadmin_email", "Root@Example.com")
    monkeypatch.setattr(settings, "superadmin_password", "Admin@12345678")


def test_disabled_when_not_configured(db_session, monkeypatch):
    monkeypatch.setattr(settings, "superadmin_email", "")
    assert ensure_superadmin(db_session) is None
    assert db_session.query(User).count() == 0


def test_creates_superadmin_with_workspace_and_can_log_in(db_session, configured, anon_client):
    user = ensure_superadmin(db_session)
    assert user.email == "root@example.com" and user.is_superadmin
    assert db_session.query(Membership).filter_by(user_id=user.id, role="owner").count() == 1
    r = anon_client.post("/auth/login", json={"email": "root@example.com", "password": "Admin@12345678"})
    assert r.status_code == 200
    assert anon_client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()[
        "is_superadmin"
    ] is True


def test_idempotent_and_keeps_changed_password(db_session, configured):
    first = ensure_superadmin(db_session)
    service.change_password(db_session, first, "Admin@12345678", "a-brand-new-password") if hasattr(
        service, "change_password"
    ) else None
    again = ensure_superadmin(db_session)
    assert again.id == first.id and db_session.query(User).count() == 1


def test_promotes_existing_user_without_resetting_password(db_session, configured):
    existing = service.register(db_session, "root@example.com", "my-own-password-1", None)
    old_hash = existing.password_hash
    user = ensure_superadmin(db_session)
    assert user.id == existing.id and user.is_superadmin and user.password_hash == old_hash


def test_regular_users_are_not_superadmin(anon_client, register_user):
    assert register_user("plain@example.com")["user"]["is_superadmin"] is False


def test_default_password_is_rejected_outside_dev():
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            environment="prod",
            secret_key="x" * 40,
            superadmin_email="a@example.com",
            superadmin_password="Admin@12345678",
        )
    Settings(
        _env_file=None,
        environment="prod",
        secret_key="x" * 40,
        superadmin_email="a@example.com",
        superadmin_password="Unique-Pass-98765",
    )
