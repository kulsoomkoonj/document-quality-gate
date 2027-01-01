from __future__ import annotations

import io
import json
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import sessionmaker

from app.db import make_engine
from app.jobs import claim_job
from app.models import Batch, Job, Page
from app.processing import process_batch
from app.vision.fixtures import make_blurred, make_sharp
from app.worker import run_once
from tests.conftest import CSRF, TEST_DATABASE_URL, login


def _png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_upload_rejects_bad_magic_bytes(client: TestClient, users, profile):
    login(client, "operator", "OperatorDemo!2026")
    response = client.post(
        "/api/batches",
        data={"name": "bad"},
        files=[("files", ("note.txt", b"this is not an image", "text/plain"))],
        headers=CSRF,
    )
    assert response.status_code == 400
    assert "magic" in response.json()["detail"].lower() or "spoofed" in response.json()["detail"].lower()


def test_upload_rejects_oversized_file(client: TestClient, users, profile, monkeypatch):
    login(client, "operator", "OperatorDemo!2026")
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "max_upload_bytes", 128)
    payload = _png_bytes(make_sharp())
    assert len(payload) > 128
    response = client.post(
        "/api/batches",
        data={"name": "huge"},
        files=[("files", ("sharp.png", payload, "image/png"))],
        headers=CSRF,
    )
    assert response.status_code == 413


def test_batch_processing_review_and_sse(client: TestClient, users, profile, db_session):
    login(client, "operator", "OperatorDemo!2026")
    sharp = _png_bytes(make_sharp())
    blurred = _png_bytes(make_blurred())
    created = client.post(
        "/api/batches",
        data={"name": "fixture batch"},
        files=[
            ("files", ("sharp.png", sharp, "image/png")),
            ("files", ("blurred.png", blurred, "image/png")),
        ],
        headers=CSRF,
    )
    assert created.status_code == 201, created.text
    batch_id = created.json()["id"]
    assert created.json()["status"] == "queued"

    engine = make_engine(TEST_DATABASE_URL)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    assert run_once(factory) is True

    detail = client.get(f"/api/batches/{batch_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "completed"
    assert body["processed_count"] == 2
    decisions = {page["original_filename"]: page["machine_decision"] for page in body["pages"]}
    assert decisions["sharp.png"] == "pass"
    assert decisions["blurred.png"] == "reject"

    with client.stream("GET", f"/api/batches/{batch_id}/events") as stream:
        assert stream.status_code == 200
        chunks = []
        for line in stream.iter_lines():
            if line:
                chunks.append(line)
            if any(item.startswith("event: done") or item.startswith("event:done") for item in chunks):
                break
            if len(chunks) > 40:
                break
    joined = "\n".join(chunks)
    assert "progress" in joined or "done" in joined
    data_lines = [line[5:].strip() if line.startswith("data:") else line for line in chunks if "batch_id" in line or line.startswith("data:")]
    payload = None
    for line in chunks:
        if line.startswith("data:"):
            payload = json.loads(line[5:].strip())
            break
    assert payload is not None
    assert payload["batch_id"] == batch_id
    assert payload["status"] == "completed"
    assert payload["processed_count"] == 2

    blurred_page = next(page for page in body["pages"] if page["original_filename"] == "blurred.png")
    page_detail = client.get(f"/api/pages/{blurred_page['id']}")
    assert page_detail.status_code == 200
    metrics = {item["metric"] for item in page_detail.json()["quality_results"]}
    assert {"blur", "skew", "exposure", "blank", "resolution", "crop", "duplicate"} <= metrics
    image = client.get(f"/api/pages/{blurred_page['id']}/image")
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/")

    operator_review = client.post(
        f"/api/pages/{blurred_page['id']}/review",
        json={"decision": "pass", "comment": "operator should not override"},
        headers=CSRF,
    )
    assert operator_review.status_code == 403

    client.post("/api/auth/logout", headers=CSRF)
    login(client, "reviewer", "ReviewerDemo!2026")
    reviewed = client.post(
        f"/api/pages/{blurred_page['id']}/review",
        json={"decision": "review", "comment": "Blur looks recoverable after rescan request"},
        headers=CSRF,
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["machine_decision"] == "reject"
    assert reviewed.json()["final_decision"] == "review"
    assert reviewed.json()["reviews"][-1]["comment"].startswith("Blur looks")

    audit = client.get("/api/audit")
    assert audit.status_code == 200
    actions = [item["action"] for item in audit.json()]
    assert "page.review" in actions
    engine.dispose()


def _enqueue_jobs(db_session, users, profile, count: int) -> list:
    job_ids = []
    for index in range(count):
        batch = Batch(
            name=f"lock batch {index}",
            status="queued",
            created_by_id=users["operator"].id,
            threshold_profile_id=profile.id,
            threshold_snapshot={"thresholds": profile.thresholds},
            page_count=0,
        )
        db_session.add(batch)
        db_session.flush()
        job = Job(batch_id=batch.id, status="queued", max_attempts=3, payload={})
        db_session.add(job)
        db_session.flush()
        job_ids.append(job.id)
    db_session.commit()
    return job_ids


def test_claim_job_concurrent_postgresql(db_session, users, profile):
    assert db_session.bind is not None
    assert db_session.bind.dialect.name == "postgresql"

    job_ids = _enqueue_jobs(db_session, users, profile, count=8)
    worker_count = 16
    claimed: list[tuple] = []
    errors: list[BaseException] = []
    claimed_lock = threading.Lock()
    start = threading.Barrier(worker_count)

    def worker(index: int) -> None:
        engine = make_engine(TEST_DATABASE_URL)
        factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        worker_id = f"worker-{index}"
        session = factory()
        try:
            start.wait(timeout=10)
            job = claim_job(session, worker_id)
            if job is not None:
                with claimed_lock:
                    claimed.append((job.id, job.status, job.attempts, job.locked_by))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            session.close()
            engine.dispose()

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(worker_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()

    assert errors == []
    claimed_ids = [item[0] for item in claimed]
    assert sorted(claimed_ids) == sorted(job_ids)
    assert len(claimed_ids) == len(set(claimed_ids))
    for _job_id, status, attempts, locked_by in claimed:
        assert status == "running"
        assert attempts == 1
        assert locked_by is not None
        assert locked_by.startswith("worker-")

    db_session.expire_all()
    remaining = db_session.query(Job).filter(Job.id.in_(job_ids)).all()
    assert {job.status for job in remaining} == {"running"}
    assert {job.attempts for job in remaining} == {1}
    assert len({job.locked_by for job in remaining}) == len(job_ids)


def test_claim_job_single_job_stampede(db_session, users, profile):
    assert db_session.bind is not None
    assert db_session.bind.dialect.name == "postgresql"

    job_ids = _enqueue_jobs(db_session, users, profile, count=1)
    worker_count = 20
    winners: list = []
    errors: list[BaseException] = []
    winners_lock = threading.Lock()
    start = threading.Barrier(worker_count)

    def worker(index: int) -> None:
        engine = make_engine(TEST_DATABASE_URL)
        factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        session = factory()
        try:
            start.wait(timeout=10)
            job = claim_job(session, f"stampede-{index}")
            if job is not None:
                with winners_lock:
                    winners.append(job.id)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            session.close()
            engine.dispose()

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(worker_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()

    assert errors == []
    assert winners == job_ids
    db_session.expire_all()
    claimed = db_session.get(Job, job_ids[0])
    assert claimed is not None
    assert claimed.status == "running"
    assert claimed.attempts == 1
    assert claimed.locked_by is not None
    assert claimed.locked_by.startswith("stampede-")


def test_job_retry_then_fail(db_session, users, profile, monkeypatch):
    batch = Batch(
        name="retry batch",
        status="queued",
        created_by_id=users["operator"].id,
        threshold_profile_id=profile.id,
        threshold_snapshot={"thresholds": profile.thresholds},
        page_count=0,
    )
    db_session.add(batch)
    db_session.flush()
    job = Job(batch_id=batch.id, status="queued", max_attempts=2, payload={})
    db_session.add(job)
    db_session.commit()
    job_id = job.id

    def boom(session, batch_id):
        raise RuntimeError("synthetic worker failure")

    monkeypatch.setattr("app.worker.process_batch", boom)
    engine = make_engine(TEST_DATABASE_URL)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    assert run_once(factory) is True
    db_session.expire_all()
    refreshed = db_session.get(Job, job_id)
    assert refreshed is not None
    assert refreshed.status == "queued"
    assert refreshed.attempts == 1

    assert run_once(factory) is True
    db_session.expire_all()
    refreshed = db_session.get(Job, job_id)
    assert refreshed is not None
    assert refreshed.status == "failed"
    assert refreshed.attempts == 2
    engine.dispose()
