from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import StaticPool

from app.core.db import Base
from app.modules import models  # noqa: F401


def _alembic_config(connection) -> Config:
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = connection
    return cfg


def _engine():
    return create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)


def test_upgrade_creates_schema_matching_models():
    with _engine().begin() as conn:
        command.upgrade(_alembic_config(conn), "head")
        assert {"apis", "endpoints"} <= set(inspect(conn).get_table_names())
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
        assert diff == [], f"models and migrations have drifted: {diff}"


def test_downgrade_to_base_removes_tables():
    with _engine().begin() as conn:
        cfg = _alembic_config(conn)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        assert set(inspect(conn).get_table_names()) <= {"alembic_version"}


def test_migrations_do_not_depend_on_app_code():
    from pathlib import Path

    for f in Path("migrations/versions").glob("*.py"):
        assert "app." not in f.read_text(), f"{f.name} references application code"
