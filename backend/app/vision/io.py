from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.config import get_settings


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
TIFF_LE = b"II*\x00"
TIFF_BE = b"MM\x00*"
PDF_MAGIC = b"%PDF"

ALLOWED_TYPES = {
    "image/png": "png",
    "image/jpeg": "jpeg",
    "image/tiff": "tiff",
    "application/pdf": "pdf",
}


def sniff_content_type(header: bytes) -> str | None:
    if header.startswith(PNG_MAGIC):
        return "image/png"
    if header.startswith(JPEG_MAGIC):
        return "image/jpeg"
    if header.startswith(TIFF_LE) or header.startswith(TIFF_BE):
        return "image/tiff"
    if header.startswith(PDF_MAGIC):
        return "application/pdf"
    return None


def load_bgr(path: Path) -> np.ndarray:
    settings = get_settings()
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    with Image.open(path) as pil_image:
        pil_image = ImageOps.exif_transpose(pil_image)
        if pil_image.mode not in ("RGB", "L"):
            pil_image = pil_image.convert("RGB")
        elif pil_image.mode == "L":
            pil_image = pil_image.convert("RGB")
        rgb = np.array(pil_image)
    if rgb.ndim == 2:
        return cv2.cvtColor(rgb, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def save_png(image: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    Image.fromarray(rgb).save(path, format="PNG", optimize=True)
