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


def test_upgrade_preserves_existing_data_on_file_database(tmp_path):
    """Batch migrations rebuild SQLite tables; child rows must survive (no cascade deletes)."""
    import sqlite3

    db = tmp_path / "old.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db}")
    command.upgrade(cfg, "6984f952fb32")  # schema before organizations scoping

    c = sqlite3.connect(db)
    c.executescript("""
        insert into users (id,email,password_hash,is_active,failed_logins,created_at)
            values (1,'o@x.io','x',1,0,'2026-01-01');
        insert into organizations (id,name,slug,created_at) values (1,'W','w','2026-01-01');
        insert into memberships (organization_id,user_id,role,created_at) values (1,1,'owner','2026-01-01');
        insert into apis (id,name,base_url,environment,auth_type,authorized,created_at,updated_at)
            values (1,'crAPI','http://x','lab','none',1,'2026-01-02','2026-01-02');
        insert into endpoints (api_id,path,method,source,spec_status,created_at)
            values (1,'/a','GET','manual','undocumented','2026-01-02');
        insert into api_specs (api_id,title,version,spec_version,source,content,imported_at)
            values (1,'t','1','3.0.0','upload','{}','2026-01-02');
        insert into findings (api_id,check_id,fingerprint,title,description,severity,confidence,status,
            first_seen_at,last_seen_at,updated_at)
            values (1,'c','f','t','d','high','high','open','2026-01-02','2026-01-02','2026-01-02');
    """)
    c.commit()
    c.close()

    command.upgrade(cfg, "head")

    c = sqlite3.connect(db)
    counts = {t: c.execute(f"select count(*) from {t}").fetchone()[0] for t in ("apis", "endpoints", "api_specs", "findings")}
    assert counts == {"apis": 1, "endpoints": 1, "api_specs": 1, "findings": 1}
    assert c.execute("select organization_id from apis").fetchone() == (1,)
    assert c.execute("select organization_id from findings").fetchone() == (1,)
    assert c.execute("pragma foreign_key_check").fetchall() == []
    c.close()

    command.downgrade(cfg, "6984f952fb32")
    c = sqlite3.connect(db)
    assert c.execute("select count(*) from findings").fetchone()[0] == 1
    c.close()
