import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session, selectinload
from sse_starlette.sse import EventSourceResponse

from app.audit import record_audit
from app.config import get_settings
from app import db
from app.db import get_session
from app.deps import client_ip, get_current_user, require_csrf, require_min_role
from app.ingest import create_batch_from_uploads, read_upload, sanitize_filename, validate_payload
from app.models import Batch, Job, Page, User
from app.rate_limit import limiter
from app.schemas import BatchDetailOut, BatchOut, DocumentOut, JobOut, PageSummaryOut

router = APIRouter(prefix="/api/batches", tags=["batches"])


def _page_summary(page: Page) -> PageSummaryOut:
    filename = page.document.original_filename if page.document is not None else None
    return PageSummaryOut(
        id=page.id,
        document_id=page.document_id,
        batch_id=page.batch_id,
        page_number=page.page_number,
        width=page.width,
        height=page.height,
        machine_decision=page.machine_decision,
        final_decision=page.final_decision,
        status=page.status,
        original_filename=filename,
    )


def _visible_batches(session: Session, user: User):
    query = session.query(Batch)
    if user.role == "operator":
        query = query.filter(Batch.created_by_id == user.id)
    return query


@router.post("", response_model=BatchDetailOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(lambda: get_settings().upload_rate_limit)
async def create_batch(
    request: Request,
    name: str = Form("Untitled batch"),
    files: list[UploadFile] = File(...),
    session: Session = Depends(get_session),
    user: User = Depends(require_min_role("operator")),
    _: None = Depends(require_csrf),
) -> BatchDetailOut:
    settings = get_settings()
    prepared: list[tuple[str, bytes, str]] = []
    for upload in files:
        data = await read_upload(upload, settings)
        content_type = validate_payload(data, settings)
        prepared.append((sanitize_filename(upload.filename), data, content_type))
    batch = create_batch_from_uploads(session, user=user, name=name, files=prepared, settings=settings)
    record_audit(
        session,
        action="batch.create",
        resource_type="batch",
        resource_id=str(batch.id),
        actor_id=user.id,
        details={"name": batch.name, "files": [item[0] for item in prepared], "page_count": batch.page_count},
        ip_address=client_ip(request),
    )
    session.commit()
    session.refresh(batch)
    return get_batch(batch.id, session, user)


@router.get("", response_model=list[BatchOut])
def list_batches(
    session: Session = Depends(get_session),
    user: User = Depends(require_min_role("operator")),
) -> list[Batch]:
    return _visible_batches(session, user).order_by(Batch.created_at.desc()).all()


@router.get("/{batch_id}", response_model=BatchDetailOut)
def get_batch(
    batch_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(require_min_role("operator")),
) -> BatchDetailOut:
    batch = (
        _visible_batches(session, user)
        .options(
            selectinload(Batch.documents),
            selectinload(Batch.pages).selectinload(Page.document),
            selectinload(Batch.jobs),
        )
        .filter(Batch.id == batch_id)
        .one_or_none()
    )
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    return BatchDetailOut(
        id=batch.id,
        name=batch.name,
        status=batch.status,
        page_count=batch.page_count,
        processed_count=batch.processed_count,
        error_message=batch.error_message,
        created_at=batch.created_at,
        completed_at=batch.completed_at,
        created_by_id=batch.created_by_id,
        threshold_profile_id=batch.threshold_profile_id,
        documents=[DocumentOut.model_validate(doc) for doc in batch.documents],
        pages=[
            _page_summary(page)
            for page in sorted(
                batch.pages,
                key=lambda item: (
                    item.document.original_filename if item.document else "",
                    item.page_number,
                ),
            )
        ],
        jobs=[JobOut.model_validate(job) for job in batch.jobs],
        threshold_snapshot=batch.threshold_snapshot,
    )


def _batch_event_payload(session: Session, batch_id: uuid.UUID, user: User) -> dict | None:
    batch = (
        _visible_batches(session, user)
        .options(selectinload(Batch.pages).selectinload(Page.document), selectinload(Batch.jobs))
        .filter(Batch.id == batch_id)
        .one_or_none()
    )
    if batch is None:
        return None
    job = batch.jobs[0] if batch.jobs else None
    return {
        "batch_id": str(batch.id),
        "status": batch.status,
        "page_count": batch.page_count,
        "processed_count": batch.processed_count,
        "job_status": job.status if job else None,
        "error_message": batch.error_message,
        "pages": [
            _page_summary(page).model_dump(mode="json")
            for page in sorted(
                batch.pages,
                key=lambda item: (
                    item.document.original_filename if item.document else "",
                    item.page_number,
                ),
            )
        ],
    }


@router.get("/{batch_id}/events")
async def batch_events(
    batch_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),
    user: User = Depends(require_min_role("operator")),
):
    payload = _batch_event_payload(session, batch_id, user)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")

    async def generator():
        last = None
        idle_ticks = 0
        while True:
            if await request.is_disconnected():
                break
            assert db.SessionLocal is not None
            poll = db.SessionLocal()
            try:
                current_user = poll.get(User, user.id)
                snapshot = _batch_event_payload(poll, batch_id, current_user) if current_user else None
            finally:
                poll.close()
            if snapshot is None:
                yield {"event": "error", "data": json.dumps({"detail": "Batch not found"})}
                break
            encoded = json.dumps(snapshot, default=str)
            if encoded != last:
                yield {"event": "progress", "data": encoded}
                last = encoded
                idle_ticks = 0
            else:
                idle_ticks += 1
                if idle_ticks % 10 == 0:
                    yield {"event": "heartbeat", "data": json.dumps({"batch_id": str(batch_id)})}
            if snapshot["status"] in {"completed", "failed"}:
                yield {"event": "done", "data": encoded}
                break
            await asyncio.sleep(0.4)

    return EventSourceResponse(generator())
