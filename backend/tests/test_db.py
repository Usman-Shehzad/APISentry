from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.main import app


def test_session_executes_query(db_session: Session):
    assert db_session.execute(text("SELECT 1")).scalar() == 1


def test_get_db_override_is_used(client: TestClient, db_session: Session):
    assert app.dependency_overrides[get_db]().__next__() is db_session
