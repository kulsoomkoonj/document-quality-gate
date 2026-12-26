from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Batch, Document, Page, QualityResult
from app.pdf import rasterize_to_pngs
from app.vision.engine import analyze_page
from app.vision.io import load_bgr
from app.vision.thresholds import merge_thresholds


def process_batch(session: Session, batch_id: uuid.UUID) -> None:
    settings = get_settings()
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise RuntimeError(f"Batch {batch_id} not found")
    batch.status = "processing"
    batch.error_message = None
    session.commit()

    documents = session.query(Document).filter(Document.batch_id == batch.id).order_by(Document.created_at).all()
    existing_pages = session.query(Page).filter(Page.batch_id == batch.id).all()
    if not existing_pages:
        for document in documents:
            rasters = rasterize_to_pngs(
                Path(document.stored_path),
                document.content_type,
                settings.pages_dir,
                stem=str(document.id),
            )
            for index, (image_path, width, height) in enumerate(rasters, start=1):
                page = Page(
                    document_id=document.id,
                    batch_id=batch.id,
                    page_number=index,
                    image_path=str(image_path),
                    width=width,
                    height=height,
                    status="pending",
                )
                session.add(page)
        session.commit()

    pages = (
        session.query(Page)
        .filter(Page.batch_id == batch.id)
        .order_by(Page.created_at, Page.page_number)
        .all()
    )
    batch.page_count = len(pages)
    thresholds = merge_thresholds((batch.threshold_snapshot or {}).get("thresholds"))
    processed = 0
    peers: list[dict[str, str]] = []
    for page in pages:
        if page.status == "analyzed" and page.dhash and page.ahash:
            peers.append({"page_id": str(page.id), "dhash": page.dhash, "ahash": page.ahash})
            processed += 1
            continue
        image = load_bgr(Path(page.image_path))
        analysis = analyze_page(image, thresholds=thresholds, duplicate_peers=peers)
        session.query(QualityResult).filter(QualityResult.page_id == page.id).delete()
        for result in analysis["results"]:
            session.add(
                QualityResult(
                    page_id=page.id,
                    metric=result["metric"],
                    score=float(result["score"]),
                    threshold=result["threshold"],
                    outcome=result["outcome"],
                    reason=result["reason"],
                    details=result["details"],
                )
            )
        page.width = analysis["width"]
        page.height = analysis["height"]
        page.dhash = analysis["dhash"]
        page.ahash = analysis["ahash"]
        page.machine_decision = analysis["decision"]
        if page.final_decision is None:
            page.final_decision = analysis["decision"]
        page.status = "analyzed"
        peers.append({"page_id": str(page.id), "dhash": page.dhash, "ahash": page.ahash})
        processed += 1
        batch.processed_count = processed
        session.commit()

    batch.processed_count = processed
    batch.status = "completed"
    batch.completed_at = datetime.now(timezone.utc)
    session.commit()
