from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import init_engine
from app.main import create_app
from app.models import RefreshToken, User
from app.security import hash_password
from app.seed import DEMO_USERNAMES, DemoSeedNotAllowedError, seed_if_enabled
from tests.conftest import CSRF, TEST_DATABASE_URL


def _apply_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, **values: str) -> None:
    storage = tmp_path / "storage"
    storage.mkdir(exist_ok=True)
    monkeypatch.setenv("STORAGE_DIR", str(storage))
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-value-32-characters!")
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    init_engine(TEST_DATABASE_URL)


@pytest.fixture()
def started_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    _apply_env(monkeypatch, tmp_path)
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def test_demo_accounts_are_off_by_default(started_client: TestClient, db_session: Session):
    assert get_settings().seed_demo is False
    assert db_session.query(User).count() == 0
    for username, password in (
        ("admin", "AdminDemo!2026"),
        ("reviewer", "ReviewerDemo!2026"),
        ("operator", "OperatorDemo!2026"),
    ):
        response = started_client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
            headers=CSRF,
        )
        assert response.status_code == 401


def test_seed_if_enabled_does_nothing_without_opt_in(db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _apply_env(monkeypatch, tmp_path, ENVIRONMENT="development", SEED_DEMO="false")
    seed_if_enabled(db_session)
    assert db_session.query(User).count() == 0
    get_settings.cache_clear()


def test_opt_in_seeds_demo_accounts_in_non_production(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    _apply_env(
        monkeypatch,
        tmp_path,
        ENVIRONMENT="development",
        SEED_DEMO="true",
        DEMO_ADMIN_PASSWORD="AdminDemo!2026",
        DEMO_REVIEWER_PASSWORD="ReviewerDemo!2026",
        DEMO_OPERATOR_PASSWORD="OperatorDemo!2026",
    )
    app = create_app()
    with TestClient(app) as client:
        users = {user.username: user for user in db_session.query(User).all()}
        assert set(users) == set(DEMO_USERNAMES)
        assert all(user.is_active for user in users.values())
        login = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "AdminDemo!2026"},
            headers=CSRF,
        )
        assert login.status_code == 200, login.text
        assert login.json()["role"] == "admin"
    get_settings.cache_clear()


def test_production_refuses_demo_seed_opt_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db_session: Session):
    _apply_env(
        monkeypatch,
        tmp_path,
        ENVIRONMENT="production",
        SEED_DEMO="true",
        DEMO_ADMIN_PASSWORD="AdminDemo!2026",
        DEMO_REVIEWER_PASSWORD="ReviewerDemo!2026",
        DEMO_OPERATOR_PASSWORD="OperatorDemo!2026",
    )
    app = create_app()
    with pytest.raises(DemoSeedNotAllowedError, match="SEED_DEMO cannot be enabled"):
        with TestClient(app):
            pass
    assert db_session.query(User).count() == 0
    get_settings.cache_clear()


def test_production_startup_disables_existing_demo_users(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    demo_admin = User(
        username="admin",
        password_hash=hash_password("AdminDemo!2026"),
        role="admin",
        is_active=True,
    )
    real_admin = User(
        username="clinic-admin",
        password_hash=hash_password("UniqueAdmin!2026"),
        role="admin",
        is_active=True,
    )
    db_session.add_all([demo_admin, real_admin])
    db_session.commit()
    db_session.refresh(demo_admin)

    _apply_env(monkeypatch, tmp_path, ENVIRONMENT="production", SEED_DEMO="false")
    app = create_app()
    with TestClient(app) as client:
        db_session.expire_all()
        stored_demo = db_session.query(User).filter(User.username == "admin").one()
        stored_real = db_session.query(User).filter(User.username == "clinic-admin").one()
        assert stored_demo.is_active is False
        assert stored_real.is_active is True

        denied = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "AdminDemo!2026"},
            headers=CSRF,
        )
        assert denied.status_code == 401

        allowed = client.post(
            "/api/auth/login",
            json={"username": "clinic-admin", "password": "UniqueAdmin!2026"},
            headers=CSRF,
        )
        assert allowed.status_code == 200, allowed.text
    get_settings.cache_clear()


def test_production_disables_demo_users_and_revokes_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    _apply_env(
        monkeypatch,
        tmp_path,
        ENVIRONMENT="development",
        SEED_DEMO="true",
        DEMO_ADMIN_PASSWORD="AdminDemo!2026",
        DEMO_REVIEWER_PASSWORD="ReviewerDemo!2026",
        DEMO_OPERATOR_PASSWORD="OperatorDemo!2026",
    )
    app = create_app()
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": "operator", "password": "OperatorDemo!2026"},
            headers=CSRF,
        )
        assert login.status_code == 200, login.text
        refresh_cookie = client.cookies.get("dqg_refresh")
        assert refresh_cookie

    db_session.expire_all()
    assert db_session.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count() == 1

    _apply_env(monkeypatch, tmp_path, ENVIRONMENT="prod", SEED_DEMO="false")
    production_app = create_app()
    with TestClient(production_app) as production_client:
        db_session.expire_all()
        demo_users = db_session.query(User).filter(User.username.in_(DEMO_USERNAMES)).all()
        assert demo_users
        assert all(user.is_active is False for user in demo_users)
        assert db_session.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count() == 0

        production_client.cookies.set("dqg_refresh", refresh_cookie)
        reused = production_client.post("/api/auth/refresh", headers=CSRF)
        assert reused.status_code == 401
    get_settings.cache_clear()


def test_local_opt_in_reactivates_disabled_demo_users(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    db_session.add(
        User(
            username="admin",
            password_hash=hash_password("AdminDemo!2026"),
            role="admin",
            is_active=False,
        )
    )
    db_session.commit()

    _apply_env(
        monkeypatch,
        tmp_path,
        ENVIRONMENT="development",
        SEED_DEMO="true",
        DEMO_ADMIN_PASSWORD="AdminDemo!2026",
        DEMO_REVIEWER_PASSWORD="ReviewerDemo!2026",
        DEMO_OPERATOR_PASSWORD="OperatorDemo!2026",
    )
    app = create_app()
    with TestClient(app) as client:
        db_session.expire_all()
        admin = db_session.query(User).filter(User.username == "admin").one()
        assert admin.is_active is True
        login = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "AdminDemo!2026"},
            headers=CSRF,
        )
        assert login.status_code == 200, login.text
    get_settings.cache_clear()
