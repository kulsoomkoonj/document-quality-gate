from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.ingest import create_batch_from_uploads
from app.models import Batch, ThresholdProfile, User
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


def seed_if_enabled(session: Session) -> None:
    settings = get_settings()
    if not settings.seed_demo:
        return
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    seed_users(session)
    seed_thresholds(session)
    seed_sample_batch(session)
