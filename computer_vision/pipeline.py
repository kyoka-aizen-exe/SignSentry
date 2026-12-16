import os
import uuid
import cv2
import numpy as np

from computer_vision.qr_detection import detect_qr_codes
from computer_vision.image_quality import assess_image_quality
from computer_vision.alignment import align_to_reference
from computer_vision.comparison import compare_images
from computer_vision.tamper_detection import analyze_sticker_and_overlay, classify_result
from computer_vision.visualization import generate_heatmap, generate_annotated_image


def select_primary_qr(
    detections: list[dict],
    ref_qr_hash: str,
    ref_qr_corners: list,
) -> dict | None:
    """Choose the exact registered QR when present, otherwise the nearest QR."""
    for detection in detections:
        if detection["hash"] == ref_qr_hash:
            return detection

    if not detections:
        return None

    if ref_qr_corners:
        ref_points = np.asarray(ref_qr_corners, dtype=np.float32).reshape(-1, 2)
        ref_center = ref_points.mean(axis=0)
        return min(
            detections,
            key=lambda detection: np.linalg.norm(
                np.asarray(detection["corners"], dtype=np.float32).mean(axis=0)
                - ref_center
            ),
        )

    return detections[0]


def run_verification_pipeline(
    ref_image_abs: str,
    cur_image_abs: str,
    ref_qr_content: str,
    ref_qr_hash: str,
    ref_qr_corners: list,
    results_dir_abs: str,
) -> dict:
    """
    Execute the full 8-stage computer vision verification pipeline.
    Returns a dictionary with result, metrics, reasons, and relative paths
    of generated visual artifacts (aligned, heatmap, annotated).
    """
    steps_log = []

    ref_bgr = cv2.imread(ref_image_abs)
    cur_bgr = cv2.imread(cur_image_abs)

    if ref_bgr is None or cur_bgr is None:
        return {
            "result": "RETAKE PHOTO",
            "reasons": ["Unable to load the reference or captured photograph."],
            "similarity_score": None,
            "qr_match": None,
            "alignment_quality": 0.0,
            "aligned_rel": None,
            "diff_rel": None,
            "annotated_rel": None,
            "metrics": {"steps": ["Failed to read image files"]},
        }

    # Stage 2 (early): Detect QR codes in current photo (needed for quality framing check too)
    steps_log.append("Detecting QR code")
    qr_detections = detect_qr_codes(cur_bgr)

    # Stage 1: Image quality assessment
    steps_log.append("Checking image quality")
    quality = assess_image_quality(cur_bgr, qr_detections=qr_detections)
    if not quality["ok"]:
        return {
            "result": "RETAKE PHOTO",
            "reasons": quality["issues"],
            "similarity_score": None,
            "qr_match": None,
            "alignment_quality": 0.0,
            "aligned_rel": None,
            "diff_rel": None,
            "annotated_rel": None,
            "metrics": {
                "quality": quality["metrics"],
                "qr_detected_count": len(qr_detections),
                "steps": steps_log,
            },
        }

    # Pick the QR that matches the registered payload first. This prevents a
    # second, larger QR code elsewhere in the photograph from being compared
    # instead of the registered payment QR.
    cur_qr = select_primary_qr(qr_detections, ref_qr_hash, ref_qr_corners)
    steps_log.append("Comparing QR information")
    qr_match = cur_qr["hash"] == ref_qr_hash

    # Stage 3 & 4: Perspective correction & ORB/RANSAC alignment
    steps_log.append("Correcting perspective and aligning photographs")
    alignment = align_to_reference(
        ref_bgr=ref_bgr,
        cur_bgr=cur_bgr,
        ref_qr_corners=ref_qr_corners,
        cur_qr_corners=cur_qr["corners"],
    )

    if not alignment["ok"]:
        return {
            "result": "RETAKE PHOTO",
            "reasons": [alignment["reason"]],
            "similarity_score": None,
            "qr_match": qr_match,
            "alignment_quality": alignment["alignment_quality"],
            "aligned_rel": None,
            "diff_rel": None,
            "annotated_rel": None,
            "metrics": {
                "quality": quality["metrics"],
                "alignment": alignment["metrics"],
                "qr_detected_count": len(qr_detections),
                "cur_qr_hash": cur_qr["hash"],
                "steps": steps_log,
            },
        }

    warped_bgr = alignment["warped_bgr"]
    valid_mask = alignment["valid_mask"]

    # Stage 5, 6 & 7: Lighting normalization, SSIM, multi-scale & edge comparison
    steps_log.append("Analyzing visual differences")
    comparison_res = compare_images(
        ref_bgr=ref_bgr,
        aligned_bgr=warped_bgr,
        valid_mask=valid_mask,
        ref_qr_corners=ref_qr_corners,
    )

    # Stage 8: Sticker & overlay analysis
    steps_log.append("Checking for sticker overlays and occlusion")
    sticker_res = analyze_sticker_and_overlay(comparison_res, valid_mask)

    # Classification
    steps_log.append("Generating security report")
    final_result, reasons = classify_result(
        qr_match=qr_match,
        comparison_res=comparison_res,
        sticker_res=sticker_res,
    )

    # Generate visual artifacts
    os.makedirs(results_dir_abs, exist_ok=True)
    uid = uuid.uuid4().hex
    aligned_name = f"aligned_{uid}.jpg"
    heatmap_name = f"heatmap_{uid}.jpg"
    annotated_name = f"annotated_{uid}.jpg"

    heatmap_bgr = generate_heatmap(ref_bgr, comparison_res["anomaly_map"], valid_mask)
    annotated_bgr = generate_annotated_image(warped_bgr, qr_match, comparison_res, sticker_res)

    cv2.imwrite(os.path.join(results_dir_abs, aligned_name), warped_bgr)
    cv2.imwrite(os.path.join(results_dir_abs, heatmap_name), heatmap_bgr)
    cv2.imwrite(os.path.join(results_dir_abs, annotated_name), annotated_bgr)

    metrics = {
        "quality": quality["metrics"],
        "alignment": alignment["metrics"],
        "global_ssim": comparison_res["global_ssim"],
        "surrounding_ssim": comparison_res["surrounding_ssim"],
        "qr_ssim": comparison_res["qr_ssim"],
        "qr_diff_mean": comparison_res["qr_diff_mean"],
        "anomalous_area_ratio": comparison_res["anomalous_area_ratio"],
        "suspicious_regions": comparison_res["suspicious_regions"],
        "sticker_analysis": {
            "sticker_boundary_detected": sticker_res["sticker_boundary_detected"],
            "ring_new_edge_ratio": sticker_res["ring_new_edge_ratio"],
            "occlusion_detected": sticker_res["occlusion_detected"],
            "occluded_regions": sticker_res["occluded_regions"],
        },
        "qr_detected_count": len(qr_detections),
        "qr_match": qr_match,
        "cur_qr_hash": cur_qr["hash"],
        "ref_qr_hash": ref_qr_hash,
        "cur_qr_content_preview": cur_qr["content"][:80],
        "steps": steps_log,
    }

    return {
        "result": final_result,
        "reasons": reasons,
        "similarity_score": comparison_res["global_ssim"],
        "qr_match": qr_match,
        "alignment_quality": alignment["alignment_quality"],
        "aligned_rel": f"results/{aligned_name}",
        "diff_rel": f"results/{heatmap_name}",
        "annotated_rel": f"results/{annotated_name}",
        "metrics": metrics,
    }
