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
from app.jobs import claim_job_orm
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


def test_skip_locked_claiming(db_session, users, profile):
    batch = Batch(
        name="lock batch",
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
    db_session.commit()

    engine = make_engine(TEST_DATABASE_URL)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    first = factory()
    second = factory()
    try:
        claimed = claim_job_orm(first, "worker-a")
        assert claimed is not None
        skipped = claim_job_orm(second, "worker-b")
        assert skipped is None
        first.commit()
        second.rollback()
    finally:
        first.close()
        second.close()
        engine.dispose()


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
