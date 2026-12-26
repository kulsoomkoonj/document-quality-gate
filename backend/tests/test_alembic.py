from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.db import make_engine
import os

ALEMBIC_DATABASE_URL = os.environ.get(
    "ALEMBIC_DATABASE_URL",
    "postgresql+psycopg://dqg:dqg_dev_password@localhost:5432/dqg_alembic",
)

EXPECTED_TABLES = {
    "users",
    "threshold_profiles",
    "batches",
    "documents",
    "pages",
    "quality_results",
    "review_decisions",
    "jobs",
    "audit_events",
    "refresh_tokens",
}


def test_alembic_upgrade_from_empty_db_to_head(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", ALEMBIC_DATABASE_URL)
    engine = make_engine(ALEMBIC_DATABASE_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", ALEMBIC_DATABASE_URL)
    command.upgrade(cfg, "head")
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES <= tables
    engine.dispose()
