from app.vision.engine import analyze_page
from app.vision.fixtures import (
    _draw_document,
    make_blank,
    make_blurred,
    make_cropped,
    make_dark,
    make_duplicate,
    make_low_resolution,
    make_sharp,
    make_skewed,
    pil_to_bgr,
)
from app.vision.hashes import dhash, hamming_distance
from app.vision.thresholds import merge_thresholds


def _metric(result: dict, name: str) -> dict:
    return next(item for item in result["results"] if item["metric"] == name)


def test_sharp_page_passes_core_metrics():
    result = analyze_page(pil_to_bgr(make_sharp()))
    assert result["decision"] == "pass"
    assert _metric(result, "blur")["outcome"] == "pass"
    assert _metric(result, "skew")["outcome"] == "pass"
    assert _metric(result, "blank")["outcome"] == "pass"


def test_blurred_page_scores_lower_than_sharp():
    sharp = analyze_page(pil_to_bgr(make_sharp()))
    blurred = analyze_page(pil_to_bgr(make_blurred()))
    assert _metric(blurred, "blur")["score"] < _metric(sharp, "blur")["score"]
    assert _metric(blurred, "blur")["outcome"] == "reject"
    assert blurred["decision"] == "reject"


def test_skew_detects_rotation():
    upright = analyze_page(pil_to_bgr(make_sharp()))
    skewed = analyze_page(pil_to_bgr(make_skewed(angle=8.0)))
    assert abs(_metric(upright, "skew")["score"]) < 1.8
    assert abs(_metric(skewed, "skew")["score"]) > 5.5
    assert _metric(skewed, "skew")["outcome"] == "reject"


def test_blank_page_rejected():
    result = analyze_page(pil_to_bgr(make_blank()))
    assert _metric(result, "blank")["outcome"] == "reject"
    assert result["decision"] == "reject"


def test_dark_page_fails_exposure():
    result = analyze_page(pil_to_bgr(make_dark()))
    assert _metric(result, "exposure")["outcome"] == "reject"


def test_cropped_page_flags_crop_risk():
    result = analyze_page(pil_to_bgr(make_cropped()))
    assert _metric(result, "crop")["outcome"] == "reject"


def test_low_resolution_rejected():
    result = analyze_page(pil_to_bgr(make_low_resolution()))
    assert _metric(result, "resolution")["outcome"] == "reject"


def test_duplicate_detection_within_batch():
    sharp = pil_to_bgr(make_sharp())
    duplicate = pil_to_bgr(make_duplicate())
    other = pil_to_bgr(_draw_document("Different Form", body_seed=42))
    first = analyze_page(sharp)
    peers = [{"page_id": "p1", "dhash": first["dhash"], "ahash": first["ahash"]}]
    dup = analyze_page(duplicate, duplicate_peers=peers)
    distinct = analyze_page(other, duplicate_peers=peers)
    assert _metric(dup, "duplicate")["outcome"] == "reject"
    assert _metric(dup, "duplicate")["score"] <= 4
    assert _metric(distinct, "duplicate")["outcome"] == "pass"
    assert hamming_distance(dhash(sharp), dhash(duplicate)) == 0


def test_threshold_override_changes_blur_decision():
    blurred = pil_to_bgr(make_blurred())
    strict = analyze_page(blurred)
    relaxed = analyze_page(blurred, thresholds=merge_thresholds({"blur": {"pass_min": 0.1, "review_min": 0.0}}))
    assert _metric(strict, "blur")["outcome"] == "reject"
    assert _metric(relaxed, "blur")["outcome"] == "pass"
    assert _metric(relaxed, "blur")["threshold"]["pass_min"] == 0.1
