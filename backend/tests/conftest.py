from collections.abc import Callable, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, enable_sqlite_foreign_keys, get_db
from app.main import app

TEST_PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True, scope="session")
def _fast_password_hashing():
    """Argon2 at production cost makes every test that signs in take ~100ms; use minimal cost."""
    from argon2 import PasswordHasher

    from app.modules.accounts import security

    security._hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    security._DUMMY_HASH = security._hasher.hash("not-a-real-password")
    yield


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enable_sqlite_foreign_keys(engine)
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = testing_session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def anon_client(db_session: Session) -> Generator[TestClient, None, None]:
    """Unauthenticated client wired to the in-memory database."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def register_user(anon_client: TestClient) -> Callable[..., dict]:
    def _register(email: str = "analyst@example.com", password: str = TEST_PASSWORD, **extra) -> dict:
        r = anon_client.post("/auth/register", json={"email": email, "password": password, **extra})
        assert r.status_code == 201, r.text
        return r.json()

    return _register


@pytest.fixture()
def client(anon_client: TestClient, register_user: Callable[..., dict]) -> TestClient:
    """Signed-in client: sends a valid access token on every request."""
    token = register_user()["access_token"]
    anon_client.headers["Authorization"] = f"Bearer {token}"
    return anon_client
