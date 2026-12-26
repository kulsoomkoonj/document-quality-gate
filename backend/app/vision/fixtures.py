from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PAGE_WIDTH = 1240
PAGE_HEIGHT = 1754


def _font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def _draw_document(title: str, body_seed: int = 1, margin: int = 90) -> Image.Image:
    image = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), color=(248, 247, 242))
    draw = ImageDraw.Draw(image)
    title_font = _font(42)
    body_font = _font(26)
    small_font = _font(20)
    draw.rectangle((margin - 20, margin - 20, PAGE_WIDTH - margin + 20, PAGE_HEIGHT - margin + 20), outline=(40, 40, 40), width=2)
    draw.text((margin, margin), title, fill=(20, 20, 20), font=title_font)
    draw.text((margin, margin + 60), "Synthetic fixture — not a real record", fill=(70, 70, 70), font=small_font)
    y = margin + 120
    rng = np.random.default_rng(body_seed)
    for index in range(28):
        line_width = int(rng.integers(620, 980))
        shade = int(rng.integers(20, 50))
        draw.rectangle((margin, y, margin + line_width, y + 10), fill=(shade, shade, shade))
        if index % 4 == 0:
            draw.text((margin, y + 16), f"Section {index // 4 + 1}: sample clause text for layout.", fill=(30, 30, 30), font=body_font)
            y += 52
        else:
            y += 28
        if y > PAGE_HEIGHT - margin - 40:
            break
    draw.text((margin, PAGE_HEIGHT - margin - 10), "Document Quality Gate synthetic page", fill=(80, 80, 80), font=small_font)
    return image


def make_sharp(path: Path | None = None) -> Image.Image:
    image = _draw_document("Intake Form — Sharp", body_seed=3)
    if path:
        image.save(path, format="PNG")
    return image


def make_blurred(path: Path | None = None) -> Image.Image:
    image = _draw_document("Intake Form — Blurred", body_seed=11).filter(ImageFilter.GaussianBlur(radius=6.5))
    if path:
        image.save(path, format="PNG")
    return image


def make_skewed(path: Path | None = None, angle: float = 8.0) -> Image.Image:
    base = _draw_document("Intake Form — Skewed", body_seed=5)
    image = base.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=(248, 247, 242))
    if path:
        image.save(path, format="PNG")
    return image


def make_dark(path: Path | None = None) -> Image.Image:
    image = _draw_document("Intake Form — Underexposed", body_seed=7)
    array = np.asarray(image).astype(np.float32) * 0.22
    dark = Image.fromarray(np.clip(array, 0, 255).astype(np.uint8))
    if path:
        dark.save(path, format="PNG")
    return dark


def make_blank(path: Path | None = None) -> Image.Image:
    image = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), color=(250, 250, 248))
    if path:
        image.save(path, format="PNG")
    return image


def make_cropped(path: Path | None = None) -> Image.Image:
    image = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), color=(248, 247, 242))
    draw = ImageDraw.Draw(image)
    font = _font(28)
    draw.text((0, 0), "CROPPED HEADER TOUCHING THE EDGE", fill=(10, 10, 10), font=font)
    for y in range(40, PAGE_HEIGHT, 36):
        draw.rectangle((0, y, PAGE_WIDTH, y + 12), fill=(25, 25, 25))
    draw.rectangle((0, 0, PAGE_WIDTH - 1, PAGE_HEIGHT - 1), outline=(0, 0, 0), width=8)
    if path:
        image.save(path, format="PNG")
    return image


def make_low_resolution(path: Path | None = None) -> Image.Image:
    image = _draw_document("Intake Form — Low Resolution", body_seed=9).resize((480, 680), Image.Resampling.BICUBIC)
    if path:
        image.save(path, format="PNG")
    return image


def make_duplicate(path: Path | None = None) -> Image.Image:
    image = make_sharp()
    if path:
        image.save(path, format="PNG")
    return image


def pil_to_bgr(image: Image.Image) -> np.ndarray:
    rgb = np.array(image.convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


FIXTURE_BUILDERS = {
    "sharp": make_sharp,
    "blurred": make_blurred,
    "skewed": make_skewed,
    "dark": make_dark,
    "blank": make_blank,
    "cropped": make_cropped,
    "low_resolution": make_low_resolution,
    "duplicate": make_duplicate,
}


def write_fixture_set(directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for name, builder in FIXTURE_BUILDERS.items():
        path = directory / f"{name}.png"
        builder(path)
        written[name] = path
    return written
