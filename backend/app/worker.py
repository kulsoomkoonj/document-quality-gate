from __future__ import annotations

import logging
import os
import socket
import time

from app.config import get_settings
from app import db
from app.jobs import claim_job, mark_failed_or_retry, mark_succeeded, requeue_stale_jobs
from app.models import Batch
from app.processing import process_batch

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("dqg.worker")


def worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def run_once(session_factory=None) -> bool:
    settings = get_settings()
    factory = session_factory or db.SessionLocal
    if factory is None:
        db.init_engine()
        factory = db.SessionLocal
    assert factory is not None
    session = factory()
    try:
        requeue_stale_jobs(session, settings.worker_stale_seconds)
        job = claim_job(session, worker_id())
        if job is None:
            return False
        logger.info("claimed job %s batch %s attempt %s", job.id, job.batch_id, job.attempts)
        try:
            process_batch(session, job.batch_id)
            session.refresh(job)
            mark_succeeded(session, job)
            logger.info("job %s succeeded", job.id)
        except Exception as exc:
            logger.exception("job %s failed", job.id)
            session.rollback()
            job = session.get(type(job), job.id)
            if job is not None:
                batch = session.get(Batch, job.batch_id)
                if batch is not None and job.attempts >= job.max_attempts:
                    batch.status = "failed"
                    batch.error_message = str(exc)[:2000]
                    session.commit()
                mark_failed_or_retry(session, job, str(exc))
        return True
    finally:
        session.close()


def main() -> None:
    settings = get_settings()
    db.init_engine()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    logger.info("worker started as %s", worker_id())
    while True:
        worked = run_once()
        if not worked:
            time.sleep(settings.worker_poll_seconds)


if __name__ == "__main__":
    main()
