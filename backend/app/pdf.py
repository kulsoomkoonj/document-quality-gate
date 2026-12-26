from __future__ import annotations

from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image

from app.config import get_settings
from app.vision.io import load_bgr, save_png


def count_pages(path: Path, content_type: str) -> int:
    if content_type == "application/pdf":
        document = pdfium.PdfDocument(str(path))
        try:
            return len(document)
        finally:
            document.close()
    return 1


def rasterize_to_pngs(source: Path, content_type: str, destination_dir: Path, stem: str) -> list[tuple[Path, int, int]]:
    settings = get_settings()
    destination_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[tuple[Path, int, int]] = []
    if content_type == "application/pdf":
        document = pdfium.PdfDocument(str(source))
        try:
            if len(document) > settings.max_pages_per_batch:
                raise ValueError("PDF exceeds page-count cap")
            for index in range(len(document)):
                page = document[index]
                bitmap = page.render(scale=2.0)
                pil_image = bitmap.to_pil()
                if pil_image.mode != "RGB":
                    pil_image = pil_image.convert("RGB")
                width, height = pil_image.size
                if width * height > settings.max_image_pixels:
                    raise ValueError("Rasterized PDF page exceeds pixel limit")
                out_path = destination_dir / f"{stem}-p{index + 1}.png"
                pil_image.save(out_path, format="PNG")
                outputs.append((out_path, width, height))
        finally:
            document.close()
        return outputs

    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    bgr = load_bgr(source)
    height, width = bgr.shape[:2]
    if width * height > settings.max_image_pixels:
        raise ValueError("Image exceeds pixel limit")
    out_path = destination_dir / f"{stem}-p1.png"
    save_png(bgr, out_path)
    outputs.append((out_path, width, height))
    return outputs
