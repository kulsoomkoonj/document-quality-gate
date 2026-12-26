from __future__ import annotations

from typing import Any, Literal

import cv2
import numpy as np

from app.vision.hashes import ahash, dhash, hamming_distance

Outcome = Literal["pass", "review", "reject"]


def _gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _normalize_for_metrics(gray: np.ndarray, target_width: int = 1200) -> np.ndarray:
    height, width = gray.shape[:2]
    if width == 0 or height == 0:
        return gray
    if width == target_width:
        return gray
    scale = target_width / float(width)
    new_size = (target_width, max(1, int(round(height * scale))))
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
    return cv2.resize(gray, new_size, interpolation=interpolation)


def _ink_mask(gray: np.ndarray) -> np.ndarray:
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    binary = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 35, 11
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    return cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)


def check_blur(image: np.ndarray, thresholds: dict[str, Any]) -> dict[str, Any]:
    gray = _normalize_for_metrics(_gray(image))
    score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    pass_min = float(thresholds["pass_min"])
    review_min = float(thresholds["review_min"])
    if score >= pass_min:
        outcome: Outcome = "pass"
        reason = f"Laplacian variance {score:.1f} meets the sharpness floor of {pass_min:.1f}."
    elif score >= review_min:
        outcome = "review"
        reason = (
            f"Laplacian variance {score:.1f} is below the pass floor {pass_min:.1f} "
            f"but above the reject floor {review_min:.1f}."
        )
    else:
        outcome = "reject"
        reason = f"Laplacian variance {score:.1f} is below the reject floor {review_min:.1f}; the page looks blurred."
    return {
        "metric": "blur",
        "score": round(score, 3),
        "threshold": thresholds,
        "outcome": outcome,
        "reason": reason,
        "details": {"laplacian_variance": round(score, 3)},
    }


def _normalize_min_area_angle(raw_angle: float, width: float, height: float) -> float:
    angle = raw_angle
    if width < height:
        angle = angle + 90.0
    if angle < -45:
        angle += 90
    if angle > 45:
        angle -= 90
    return float(angle)


def _skew_from_min_area(mask: np.ndarray) -> float | None:
    coords = cv2.findNonZero(mask)
    if coords is None or len(coords) < 50:
        return None
    rect = cv2.minAreaRect(coords)
    (width, height) = rect[1]
    if width < 1 or height < 1:
        return None
    return _normalize_min_area_angle(rect[2], width, height)


def _skew_from_hough(mask: np.ndarray) -> float | None:
    edges = cv2.Canny(mask, 50, 150)
    lines = cv2.HoughLines(edges, 1, np.pi / 180.0, threshold=120)
    if lines is None:
        return None
    angles: list[float] = []
    for line in lines[:40]:
        theta = float(line[0][1])
        angle = (theta * 180.0 / np.pi) - 90.0
        if angle < -45:
            angle += 90
        if angle > 45:
            angle -= 90
        if abs(angle) <= 45:
            angles.append(angle)
    if not angles:
        return None
    return float(np.median(angles))


def check_skew(image: np.ndarray, thresholds: dict[str, Any]) -> dict[str, Any]:
    gray = _normalize_for_metrics(_gray(image))
    mask = _ink_mask(gray)
    min_area_angle = _skew_from_min_area(mask)
    hough_angle = _skew_from_hough(mask)
    candidates = [angle for angle in (min_area_angle, hough_angle) if angle is not None]
    if not candidates:
        score = 0.0
        method = "none"
    elif min_area_angle is not None and hough_angle is not None:
        score = float(min_area_angle if abs(min_area_angle) >= abs(hough_angle) else hough_angle)
        method = "min_area_and_hough"
    else:
        score = float(candidates[0])
        method = "min_area" if min_area_angle is not None else "hough"
    abs_score = abs(score)
    pass_max = float(thresholds["pass_max_deg"])
    review_max = float(thresholds["review_max_deg"])
    if abs_score <= pass_max:
        outcome: Outcome = "pass"
        reason = f"Estimated skew {score:.2f}° is within the pass limit of ±{pass_max:.1f}°."
    elif abs_score <= review_max:
        outcome = "review"
        reason = f"Estimated skew {score:.2f}° exceeds ±{pass_max:.1f}° and needs reviewer confirmation."
    else:
        outcome = "reject"
        reason = f"Estimated skew {score:.2f}° exceeds the reject limit of ±{review_max:.1f}°."
    return {
        "metric": "skew",
        "score": round(score, 3),
        "threshold": thresholds,
        "outcome": outcome,
        "reason": reason,
        "details": {
            "absolute_degrees": round(abs_score, 3),
            "min_area_degrees": None if min_area_angle is None else round(min_area_angle, 3),
            "hough_degrees": None if hough_angle is None else round(hough_angle, 3),
            "method": method,
        },
    }


def check_exposure(image: np.ndarray, thresholds: dict[str, Any]) -> dict[str, Any]:
    gray = _gray(image)
    mean = float(gray.mean())
    std = float(gray.std())
    pass_mean_min = float(thresholds["pass_mean_min"])
    pass_mean_max = float(thresholds["pass_mean_max"])
    review_mean_min = float(thresholds["review_mean_min"])
    review_mean_max = float(thresholds["review_mean_max"])
    pass_std_min = float(thresholds["pass_std_min"])
    review_std_min = float(thresholds["review_std_min"])

    reject_reasons: list[str] = []
    review_reasons: list[str] = []
    if mean < review_mean_min:
        reject_reasons.append(f"mean brightness {mean:.1f} is below {review_mean_min:.1f}")
    elif mean < pass_mean_min:
        review_reasons.append(f"mean brightness {mean:.1f} is below {pass_mean_min:.1f}")
    if mean > review_mean_max:
        reject_reasons.append(f"mean brightness {mean:.1f} is above {review_mean_max:.1f}")
    elif mean > pass_mean_max:
        review_reasons.append(f"mean brightness {mean:.1f} is above {pass_mean_max:.1f}")
    if std < review_std_min:
        reject_reasons.append(f"contrast spread {std:.1f} is below {review_std_min:.1f}")
    elif std < pass_std_min:
        review_reasons.append(f"contrast spread {std:.1f} is below {pass_std_min:.1f}")

    if reject_reasons:
        outcome: Outcome = "reject"
        reason = "Exposure reject: " + "; ".join(reject_reasons) + "."
    elif review_reasons:
        outcome = "review"
        reason = "Exposure review: " + "; ".join(review_reasons) + "."
    else:
        outcome = "pass"
        reason = f"Mean brightness {mean:.1f} and contrast spread {std:.1f} are within pass limits."
    return {
        "metric": "exposure",
        "score": round(mean, 3),
        "threshold": thresholds,
        "outcome": outcome,
        "reason": reason,
        "details": {"mean_brightness": round(mean, 3), "contrast_std": round(std, 3)},
    }


def check_blank(image: np.ndarray, thresholds: dict[str, Any]) -> dict[str, Any]:
    gray = _gray(image)
    mask = _ink_mask(gray)
    ink_ratio = float(np.count_nonzero(mask)) / float(mask.size)
    pass_min = float(thresholds["pass_ink_min"])
    review_min = float(thresholds["review_ink_min"])
    if ink_ratio >= pass_min:
        outcome: Outcome = "pass"
        reason = f"Ink-pixel ratio {ink_ratio:.4f} meets the content floor of {pass_min:.4f}."
    elif ink_ratio >= review_min:
        outcome = "review"
        reason = f"Ink-pixel ratio {ink_ratio:.4f} is sparse and needs reviewer confirmation."
    else:
        outcome = "reject"
        reason = f"Ink-pixel ratio {ink_ratio:.4f} is below {review_min:.4f}; the page looks blank."
    return {
        "metric": "blank",
        "score": round(ink_ratio, 6),
        "threshold": thresholds,
        "outcome": outcome,
        "reason": reason,
        "details": {"ink_pixel_ratio": round(ink_ratio, 6)},
    }


def check_resolution(image: np.ndarray, thresholds: dict[str, Any]) -> dict[str, Any]:
    height, width = image.shape[:2]
    min_side = float(min(width, height))
    pass_min = float(thresholds["pass_min_side"])
    review_min = float(thresholds["review_min_side"])
    if min_side >= pass_min:
        outcome: Outcome = "pass"
        reason = f"Minimum side {int(min_side)}px meets the pass floor of {int(pass_min)}px."
    elif min_side >= review_min:
        outcome = "review"
        reason = f"Minimum side {int(min_side)}px is below {int(pass_min)}px and needs review."
    else:
        outcome = "reject"
        reason = f"Minimum side {int(min_side)}px is below the reject floor of {int(review_min)}px."
    return {
        "metric": "resolution",
        "score": min_side,
        "threshold": thresholds,
        "outcome": outcome,
        "reason": reason,
        "details": {"width": int(width), "height": int(height), "min_side": int(min_side)},
    }


def check_crop(image: np.ndarray, thresholds: dict[str, Any]) -> dict[str, Any]:
    gray = _gray(image)
    mask = _ink_mask(gray)
    height, width = mask.shape[:2]
    margin_ratio = float(thresholds["margin_ratio"])
    margin_y = max(2, int(round(height * margin_ratio)))
    margin_x = max(2, int(round(width * margin_ratio)))
    bands = {
        "top": mask[:margin_y, :],
        "bottom": mask[height - margin_y :, :],
        "left": mask[:, :margin_x],
        "right": mask[:, width - margin_x :],
    }
    edge_ratios = {
        name: float(np.count_nonzero(band)) / float(band.size) if band.size else 0.0
        for name, band in bands.items()
    }
    score = max(edge_ratios.values()) if edge_ratios else 0.0
    pass_max = float(thresholds["pass_edge_ink_max"])
    review_max = float(thresholds["review_edge_ink_max"])
    hot_edges = [name for name, ratio in edge_ratios.items() if ratio > pass_max]
    if score <= pass_max:
        outcome: Outcome = "pass"
        reason = f"Maximum margin ink ratio {score:.4f} is within the pass limit of {pass_max:.4f}."
    elif score <= review_max:
        outcome = "review"
        reason = (
            f"Content approaches the page edge (margin ink {score:.4f} on {', '.join(hot_edges) or 'an edge'})."
        )
    else:
        outcome = "reject"
        reason = (
            f"Content touches the page margin (margin ink {score:.4f} on {', '.join(hot_edges) or 'an edge'}); crop risk is high."
        )
    return {
        "metric": "crop",
        "score": round(score, 6),
        "threshold": thresholds,
        "outcome": outcome,
        "reason": reason,
        "details": {"edge_ink_ratios": {k: round(v, 6) for k, v in edge_ratios.items()}},
    }


def check_duplicate(
    image: np.ndarray,
    thresholds: dict[str, Any],
    peers: list[dict[str, str]],
) -> dict[str, Any]:
    page_dhash = dhash(image)
    page_ahash = ahash(image)
    nearest_distance = 64
    nearest_peer: str | None = None
    nearest_ahash = 64
    for peer in peers:
        d_dist = hamming_distance(page_dhash, peer.get("dhash", ""))
        a_dist = hamming_distance(page_ahash, peer.get("ahash", ""))
        if d_dist < nearest_distance:
            nearest_distance = d_dist
            nearest_peer = peer.get("page_id")
            nearest_ahash = a_dist
    review_max = int(thresholds["review_hamming_max"])
    reject_max = int(thresholds["reject_hamming_max"])
    if not peers:
        outcome: Outcome = "pass"
        reason = "No other pages in the batch to compare for duplicates."
        score = 64.0
    elif nearest_distance <= reject_max:
        outcome = "reject"
        reason = (
            f"dHash Hamming distance {nearest_distance} is at or below the duplicate reject limit of {reject_max}."
        )
        score = float(nearest_distance)
    elif nearest_distance <= review_max:
        outcome = "review"
        reason = (
            f"dHash Hamming distance {nearest_distance} is close to another page and needs review."
        )
        score = float(nearest_distance)
    else:
        outcome = "pass"
        reason = f"Nearest dHash distance {nearest_distance} is above the review limit of {review_max}."
        score = float(nearest_distance)
    return {
        "metric": "duplicate",
        "score": score,
        "threshold": thresholds,
        "outcome": outcome,
        "reason": reason,
        "details": {
            "dhash": page_dhash,
            "ahash": page_ahash,
            "nearest_page_id": nearest_peer,
            "nearest_distance": nearest_distance if peers else None,
            "nearest_ahash_distance": nearest_ahash if peers else None,
            "algorithm": "dhash",
        },
    }
