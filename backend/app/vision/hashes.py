from __future__ import annotations

import cv2
import numpy as np


def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def dhash(image: np.ndarray, hash_size: int = 8) -> str:
    gray = _to_gray(image)
    resized = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    return _bits_to_hex(diff)


def ahash(image: np.ndarray, hash_size: int = 8) -> str:
    gray = _to_gray(image)
    resized = cv2.resize(gray, (hash_size, hash_size), interpolation=cv2.INTER_AREA)
    mean = float(resized.mean())
    bits = resized >= mean
    return _bits_to_hex(bits)


def hamming_distance(left: str, right: str) -> int:
    if not left or not right:
        return 64
    return bin(int(left, 16) ^ int(right, 16)).count("1")


def _bits_to_hex(bits: np.ndarray) -> str:
    flat = bits.flatten()
    value = 0
    for bit in flat:
        value = (value << 1) | int(bool(bit))
    width = (len(flat) + 3) // 4
    return f"{value:0{width}x}"
