from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://dqg:dqg_dev_password@localhost:5432/dqg_test",
)

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["JWT_SECRET"] = "test-jwt-secret-value-32-characters!"
os.environ["ENVIRONMENT"] = "test"
os.environ["SEED_DEMO"] = "false"
os.environ["COOKIE_SECURE"] = "false"
os.environ["LOGIN_RATE_LIMIT"] = "1000/minute"
os.environ["UPLOAD_RATE_LIMIT"] = "1000/minute"
os.environ["STORAGE_DIR"] = str(Path("/tmp/dqg-test-storage"))
os.environ["DEMO_ADMIN_PASSWORD"] = "AdminDemo!2026"
os.environ["DEMO_REVIEWER_PASSWORD"] = "ReviewerDemo!2026"
os.environ["DEMO_OPERATOR_PASSWORD"] = "OperatorDemo!2026"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"

from alembic import command
from alembic.config import Config

from app.config import get_settings
from app.db import Base, init_engine, make_engine
from app.main import create_app
from app.models import ThresholdProfile, User
from app.security import hash_password
from app.vision.thresholds import DEFAULT_THRESHOLDS

get_settings.cache_clear()


def _alembic_upgrade() -> None:
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
def prepare_database() -> Generator[None, None, None]:
    engine = make_engine(TEST_DATABASE_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    _alembic_upgrade()
    init_engine(TEST_DATABASE_URL)
    yield


@pytest.fixture(autouse=True)
def clean_tables() -> Generator[None, None, None]:
    engine = make_engine(TEST_DATABASE_URL)
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                TRUNCATE TABLE
                    review_decisions,
                    quality_results,
                    pages,
                    documents,
                    jobs,
                    batches,
                    audit_events,
                    refresh_tokens,
                    threshold_profiles,
                    users
                RESTART IDENTITY CASCADE
                """
            )
        )
    engine.dispose()
    yield


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = make_engine(TEST_DATABASE_URL)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    storage = tmp_path / "storage"
    storage.mkdir()
    monkeypatch.setenv("STORAGE_DIR", str(storage))
    get_settings.cache_clear()
    init_engine(TEST_DATABASE_URL)
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


@pytest.fixture()
def users(db_session: Session) -> dict[str, User]:
    db_session.query(User).delete()
    db_session.commit()
    created = {}
    specs = {
        "admin": ("admin", "AdminDemo!2026"),
        "reviewer": ("reviewer", "ReviewerDemo!2026"),
        "operator": ("operator", "OperatorDemo!2026"),
        "operator2": ("operator", "OperatorDemo!2026"),
    }
    for username, (role, password) in specs.items():
        user = User(username=username, password_hash=hash_password(password), role=role, is_active=True)
        db_session.add(user)
        created[username] = user
    db_session.commit()
    for user in created.values():
        db_session.refresh(user)
    return created


@pytest.fixture()
def profile(db_session: Session, users: dict[str, User]) -> ThresholdProfile:
    db_session.query(ThresholdProfile).delete()
    db_session.commit()
    item = ThresholdProfile(
        name="default",
        version=1,
        is_active=True,
        thresholds=DEFAULT_THRESHOLDS,
        created_by_id=users["admin"].id,
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(item)
    return item


CSRF = {"X-Requested-With": "document-quality-gate"}


def login(client: TestClient, username: str, password: str) -> None:
    response = client.post("/api/auth/login", json={"username": username, "password": password}, headers=CSRF)
    assert response.status_code == 200, response.text
