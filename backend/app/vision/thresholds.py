from copy import deepcopy
from typing import Any

DEFAULT_THRESHOLDS: dict[str, Any] = {
    "blur": {"pass_min": 90.0, "review_min": 40.0},
    "skew": {"pass_max_deg": 1.8, "review_max_deg": 5.5},
    "exposure": {
        "pass_mean_min": 85.0,
        "pass_mean_max": 225.0,
        "review_mean_min": 50.0,
        "review_mean_max": 242.0,
        "pass_std_min": 22.0,
        "review_std_min": 10.0,
    },
    "blank": {"pass_ink_min": 0.012, "review_ink_min": 0.003},
    "resolution": {"pass_min_side": 1100, "review_min_side": 700},
    "crop": {
        "margin_ratio": 0.018,
        "pass_edge_ink_max": 0.035,
        "review_edge_ink_max": 0.12,
    },
    "duplicate": {"review_hamming_max": 7, "reject_hamming_max": 4},
}


def merge_thresholds(overrides: dict[str, Any] | None) -> dict[str, Any]:
    merged = deepcopy(DEFAULT_THRESHOLDS)
    if not overrides:
        return merged
    for metric, values in overrides.items():
        if metric not in merged or not isinstance(values, dict):
            continue
        merged[metric].update(values)
    return merged
