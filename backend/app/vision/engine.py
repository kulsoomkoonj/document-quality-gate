from __future__ import annotations

from typing import Any, Literal

import numpy as np

from app.vision.checks import (
    check_blank,
    check_blur,
    check_crop,
    check_duplicate,
    check_exposure,
    check_resolution,
    check_skew,
)
from app.vision.thresholds import merge_thresholds

Outcome = Literal["pass", "review", "reject"]
SEVERITY = {"pass": 0, "review": 1, "reject": 2}


def decide_page(results: list[dict[str, Any]]) -> Outcome:
    worst: Outcome = "pass"
    for result in results:
        outcome = result["outcome"]
        if SEVERITY[outcome] > SEVERITY[worst]:
            worst = outcome
    return worst


def analyze_page(
    image: np.ndarray,
    thresholds: dict[str, Any] | None = None,
    duplicate_peers: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    active = merge_thresholds(thresholds)
    results = [
        check_blur(image, active["blur"]),
        check_skew(image, active["skew"]),
        check_exposure(image, active["exposure"]),
        check_blank(image, active["blank"]),
        check_resolution(image, active["resolution"]),
        check_crop(image, active["crop"]),
        check_duplicate(image, active["duplicate"], duplicate_peers or []),
    ]
    decision = decide_page(results)
    duplicate = next(item for item in results if item["metric"] == "duplicate")
    return {
        "decision": decision,
        "results": results,
        "dhash": duplicate["details"]["dhash"],
        "ahash": duplicate["details"]["ahash"],
        "width": int(image.shape[1]),
        "height": int(image.shape[0]),
    }
