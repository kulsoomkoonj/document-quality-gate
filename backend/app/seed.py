from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import Settings, get_settings
from app.ingest import create_batch_from_uploads
from app.models import Batch, RefreshToken, ThresholdProfile, User
from app.security import hash_password
from app.vision.fixtures import write_fixture_set
from app.vision.thresholds import DEFAULT_THRESHOLDS
from app.worker import run_once

logger = logging.getLogger("dqg.seed")

DEMO_USERS = (
    ("admin", "admin", "demo_admin_password"),
    ("reviewer", "reviewer", "demo_reviewer_password"),
    ("operator", "operator", "demo_operator_password"),
)
DEMO_USERNAMES = tuple(username for username, _, _ in DEMO_USERS)


class DemoSeedNotAllowedError(RuntimeError):
    """Raised when demo seeding is requested in a production environment."""


def seed_users(session: Session) -> None:
    settings = get_settings()
    passwords = {
        "demo_admin_password": settings.demo_admin_password,
        "demo_reviewer_password": settings.demo_reviewer_password,
        "demo_operator_password": settings.demo_operator_password,
    }
    for username, role, password_attr in DEMO_USERS:
        password = passwords[password_attr]
        if not password:
            raise RuntimeError(f"Missing demo password for {username}")
        existing = session.query(User).filter(User.username == username).one_or_none()
        if existing is None:
            session.add(User(username=username, password_hash=hash_password(password), role=role, is_active=True))
            logger.info("seeded user %s", username)
        elif not existing.is_active:
            existing.is_active = True
            existing.role = role
            existing.password_hash = hash_password(password)
            logger.info("reactivated demo user %s", username)
    session.commit()


def seed_thresholds(session: Session) -> ThresholdProfile:
    profile = (
        session.query(ThresholdProfile)
        .filter(ThresholdProfile.name == "default", ThresholdProfile.is_active.is_(True))
        .one_or_none()
    )
    if profile is None:
        admin = session.query(User).filter(User.username == "admin").one_or_none()
        profile = ThresholdProfile(
            name="default",
            version=1,
            is_active=True,
            thresholds=DEFAULT_THRESHOLDS,
            created_by_id=admin.id if admin else None,
        )
        session.add(profile)
        session.commit()
        session.refresh(profile)
        logger.info("seeded default threshold profile")
    return profile


def seed_sample_batch(session: Session) -> None:
    settings = get_settings()
    if session.query(Batch).count() > 0:
        return
    operator = session.query(User).filter(User.username == "operator").one()
    fixture_dir = settings.storage_dir / "fixtures"
    paths = write_fixture_set(fixture_dir)
    files = []
    for name in ("sharp", "blurred", "skewed", "dark", "blank", "cropped", "duplicate"):
        path = paths[name]
        files.append((path.name, path.read_bytes(), "image/png"))
    batch = create_batch_from_uploads(
        session,
        user=operator,
        name="Synthetic sample batch",
        files=files,
        settings=settings,
    )
    record_audit(
        session,
        action="batch.create",
        resource_type="batch",
        resource_id=str(batch.id),
        actor_id=operator.id,
        details={"name": batch.name, "seeded": True, "page_count": batch.page_count},
    )
    session.commit()
    logger.info("seeded synthetic sample batch")
    # Process immediately so the demo UI has results even before the worker loop starts.
    processed = False
    for _ in range(5):
        if run_once():
            processed = True
            break
    if not processed:
        logger.warning("sample batch job was not claimed during seed")


def disable_demo_users(session: Session) -> int:
    """Deactivate reserved demo accounts and revoke their sessions."""
    users = session.query(User).filter(User.username.in_(DEMO_USERNAMES)).all()
    if not users:
        return 0

    now = datetime.now(timezone.utc)
    disabled = 0
    user_ids = [user.id for user in users]
    for user in users:
        if user.is_active:
            user.is_active = False
            disabled += 1
            logger.warning("disabled demo account %s in production", user.username)

    session.query(RefreshToken).filter(
        RefreshToken.user_id.in_(user_ids),
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": now}, synchronize_session=False)
    session.commit()
    if disabled:
        logger.warning("disabled %s demo account(s) because ENVIRONMENT is production", disabled)
    return disabled


def enforce_demo_account_policy(session: Session, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if settings.is_production:
        disable_demo_users(session)
        if settings.seed_demo:
            logger.error(
                "SEED_DEMO is set but ENVIRONMENT=%s; refusing to start with published demo credentials",
                settings.environment,
            )
            raise DemoSeedNotAllowedError(
                "SEED_DEMO cannot be enabled when ENVIRONMENT is production. "
                "Demo accounts use published credentials and must stay disabled in shared deployments."
            )
        return

    if not settings.seed_demo:
        logger.info("demo account seeding is disabled")
        return

    logger.warning("SEED_DEMO is enabled; creating local demo accounts with published credentials")
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    seed_users(session)
    seed_thresholds(session)
    seed_sample_batch(session)


def seed_if_enabled(session: Session) -> None:
    enforce_demo_account_policy(session)
