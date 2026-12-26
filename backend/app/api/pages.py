from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload

from app.audit import record_audit
from app.db import get_session
from app.deps import client_ip, get_current_user, require_csrf, require_min_role, require_roles
from app.models import Batch, Page, ReviewDecision, User
from app.schemas import PageDetailOut, PageSummaryOut, QualityResultOut, ReviewOut, ReviewRequest

router = APIRouter(tags=["pages"])


def _load_page(session: Session, page_id: uuid.UUID, user: User) -> Page:
    page = (
        session.query(Page)
        .options(
            selectinload(Page.document),
            selectinload(Page.quality_results),
            selectinload(Page.reviews),
            selectinload(Page.batch),
        )
        .filter(Page.id == page_id)
        .one_or_none()
    )
    if page is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
    if user.role == "operator" and page.batch.created_by_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
    return page


def _detail(page: Page) -> PageDetailOut:
    return PageDetailOut(
        id=page.id,
        document_id=page.document_id,
        batch_id=page.batch_id,
        page_number=page.page_number,
        width=page.width,
        height=page.height,
        machine_decision=page.machine_decision,
        final_decision=page.final_decision,
        status=page.status,
        original_filename=page.document.original_filename if page.document else None,
        dhash=page.dhash,
        ahash=page.ahash,
        quality_results=[QualityResultOut.model_validate(item) for item in page.quality_results],
        reviews=[ReviewOut.model_validate(item) for item in sorted(page.reviews, key=lambda row: row.created_at)],
    )


@router.get("/api/review-queue", response_model=list[PageSummaryOut])
def review_queue(
    session: Session = Depends(get_session),
    user: User = Depends(require_roles("reviewer", "admin")),
) -> list[PageSummaryOut]:
    pages = (
        session.query(Page)
        .options(selectinload(Page.document), selectinload(Page.batch))
        .filter(Page.status == "analyzed", Page.final_decision.in_(["review", "reject"]))
        .order_by(Page.created_at.desc())
        .all()
    )
    return [
        PageSummaryOut(
            id=page.id,
            document_id=page.document_id,
            batch_id=page.batch_id,
            page_number=page.page_number,
            width=page.width,
            height=page.height,
            machine_decision=page.machine_decision,
            final_decision=page.final_decision,
            status=page.status,
            original_filename=page.document.original_filename if page.document else None,
        )
        for page in pages
    ]


@router.get("/api/pages/{page_id}", response_model=PageDetailOut)
def get_page(
    page_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(require_min_role("operator")),
) -> PageDetailOut:
    return _detail(_load_page(session, page_id, user))


@router.get("/api/pages/{page_id}/image")
def get_page_image(
    page_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(require_min_role("operator")),
) -> FileResponse:
    page = _load_page(session, page_id, user)
    path = Path(page.image_path)
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    return FileResponse(path, media_type="image/png", filename=f"page-{page.page_number}.png")


@router.post("/api/pages/{page_id}/review", response_model=PageDetailOut)
def review_page(
    page_id: uuid.UUID,
    payload: ReviewRequest,
    request: Request,
    session: Session = Depends(get_session),
    user: User = Depends(require_roles("reviewer", "admin")),
    _: None = Depends(require_csrf),
) -> PageDetailOut:
    page = _load_page(session, page_id, user)
    previous = page.final_decision
    decision = ReviewDecision(
        page_id=page.id,
        reviewer_id=user.id,
        previous_decision=previous,
        new_decision=payload.decision,
        comment=payload.comment,
    )
    session.add(decision)
    page.final_decision = payload.decision
    record_audit(
        session,
        action="page.review",
        resource_type="page",
        resource_id=str(page.id),
        actor_id=user.id,
        details={
            "machine_decision": page.machine_decision,
            "previous_decision": previous,
            "new_decision": payload.decision,
            "comment": payload.comment,
        },
        ip_address=client_ip(request),
    )
    session.commit()
    session.refresh(page)
    return _detail(_load_page(session, page_id, user))
