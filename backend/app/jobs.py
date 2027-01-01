from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Job


CLAIM_SQL = """
UPDATE jobs
SET status = 'running',
    attempts = attempts + 1,
    locked_at = NOW(),
    locked_by = :worker_id,
    started_at = COALESCE(started_at, NOW()),
    error = NULL
WHERE id = (
    SELECT id
    FROM jobs
    WHERE status = 'queued'
      AND attempts < max_attempts
    ORDER BY created_at
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
RETURNING id
"""


def requeue_stale_jobs(session: Session, stale_seconds: int) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_seconds)
    stale = (
        session.query(Job)
        .filter(Job.status == "running", Job.locked_at.is_not(None), Job.locked_at < cutoff)
        .all()
    )
    count = 0
    for job in stale:
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.finished_at = datetime.now(timezone.utc)
            job.error = (job.error or "") + " | stale lock exceeded max attempts"
        else:
            job.status = "queued"
            job.locked_at = None
            job.locked_by = None
        count += 1
    if count:
        session.commit()
    return count


def claim_job(session: Session, worker_id: str) -> Job | None:
    row = session.execute(text(CLAIM_SQL), {"worker_id": worker_id}).first()
    session.commit()
    if row is None:
        return None
    job_id = row[0]
    if not isinstance(job_id, uuid.UUID):
        job_id = uuid.UUID(str(job_id))
    return session.get(Job, job_id)


def mark_succeeded(session: Session, job: Job) -> None:
    job.status = "succeeded"
    job.finished_at = datetime.now(timezone.utc)
    job.locked_at = None
    job.error = None
    session.commit()


def mark_failed_or_retry(session: Session, job: Job, error: str) -> None:
    job.error = error[:4000]
    job.locked_at = None
    job.locked_by = None
    if job.attempts >= job.max_attempts:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
    else:
        job.status = "queued"
        job.finished_at = None
    session.commit()
