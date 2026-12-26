from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Batch, Document, Job, ThresholdProfile, User
from app.pdf import count_pages
from app.vision.io import sniff_content_type


SAFE_FILENAME_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._- ")


def sanitize_filename(name: str | None) -> str:
    raw = Path(name or "upload").name
    cleaned = "".join(ch if ch in SAFE_FILENAME_CHARS else "_" for ch in raw).strip() or "upload"
    return cleaned[:200]


async def read_upload(upload: UploadFile, settings: Settings) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > settings.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds size cap of {settings.max_upload_bytes} bytes",
            )
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty upload")
    return data


def validate_payload(data: bytes, settings: Settings) -> str:
    content_type = sniff_content_type(data[:16])
    if content_type is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported or spoofed file type; expected PNG, JPEG, TIFF, or PDF magic bytes",
        )
    if content_type != "application/pdf":
        Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
        try:
            from io import BytesIO

            with Image.open(BytesIO(data)) as image:
                image.verify()
            with Image.open(BytesIO(data)) as image:
                width, height = image.size
                if width * height > settings.max_image_pixels:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Image exceeds decompression-bomb pixel limit",
                    )
        except Image.DecompressionBombError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Image exceeds decompression-bomb pixel limit",
            ) from exc
        except UnidentifiedImageError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File could not be decoded as an image",
            ) from exc
    return content_type


def active_profile(session: Session) -> ThresholdProfile:
    profile = (
        session.query(ThresholdProfile)
        .filter(ThresholdProfile.is_active.is_(True))
        .order_by(ThresholdProfile.version.desc())
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="No active threshold profile")
    return profile


def create_batch_from_uploads(
    session: Session,
    *,
    user: User,
    name: str,
    files: list[tuple[str, bytes, str]],
    settings: Settings,
) -> Batch:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one file is required")
    settings.originals_dir.mkdir(parents=True, exist_ok=True)
    settings.pages_dir.mkdir(parents=True, exist_ok=True)

    profile = active_profile(session)
    batch = Batch(
        name=name.strip() or "Untitled batch",
        status="queued",
        created_by_id=user.id,
        threshold_profile_id=profile.id,
        threshold_snapshot={"profile_id": str(profile.id), "version": profile.version, "thresholds": profile.thresholds},
    )
    session.add(batch)
    session.flush()

    total_pages = 0
    for filename, data, content_type in files:
        stored_name = f"{uuid.uuid4().hex}"
        stored_path = settings.originals_dir / stored_name
        stored_path.write_bytes(data)
        try:
            pages = count_pages(stored_path, content_type)
        except Exception as exc:
            stored_path.unlink(missing_ok=True)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not read {filename}") from exc
        total_pages += pages
        if total_pages > settings.max_pages_per_batch:
            stored_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Batch exceeds page-count cap of {settings.max_pages_per_batch}",
            )
        document = Document(
            batch_id=batch.id,
            original_filename=filename,
            stored_path=str(stored_path),
            content_type=content_type,
            byte_size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            page_count=pages,
        )
        session.add(document)

    batch.page_count = total_pages
    job = Job(
        batch_id=batch.id,
        job_type="process_batch",
        status="queued",
        max_attempts=settings.worker_max_attempts,
        payload={"batch_id": str(batch.id)},
    )
    session.add(job)
    session.flush()
    return batch
