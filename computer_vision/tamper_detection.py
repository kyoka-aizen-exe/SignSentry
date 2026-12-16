import cv2
import numpy as np


def analyze_sticker_and_overlay(
    comparison_res: dict,
    valid_mask: np.ndarray,
) -> dict:
    """
    Stage 8: Experimental sticker and overlay tampering analysis.
    Looks for:
      - New rectangular boundaries / elevated edge density in the border ring around the QR
      - Unexpected occlusion (regions where reference had clear printed features/edges
        but current image is flat/covered)
    """
    edges_ref = comparison_res["edges_ref"]
    edges_aln = comparison_res["edges_aln"]
    qx, qy, qw, qh = comparison_res["qr_bbox"]
    h, w = edges_ref.shape[:2]

    # 1. Border ring around QR (12% outward expansion minus QR interior)
    pad_x = max(8, int(qw * 0.14))
    pad_y = max(8, int(qh * 0.14))
    ox1, oy1 = max(0, qx - pad_x), max(0, qy - pad_y)
    ox2, oy2 = min(w, qx + qw + pad_x), min(h, qy + qh + pad_y)

    ring_mask = np.zeros((h, w), dtype=bool)
    ring_mask[oy1:oy2, ox1:ox2] = True
    ring_mask[qy : qy + qh, qx : qx + qw] = False
    ring_mask &= valid_mask > 0

    new_edge_ratio = 0.0
    sticker_boundary_detected = False
    if np.any(ring_mask):
        ref_ring_edges = (edges_ref > 0) & ring_mask
        aln_ring_edges = (edges_aln > 0) & ring_mask
        # New edges in aligned image that were not in reference
        ref_d = cv2.dilate(edges_ref, np.ones((5, 5), np.uint8), iterations=1) > 0
        new_edges = aln_ring_edges & (~ref_d)
        new_edge_ratio = float(np.sum(new_edges)) / float(np.sum(ring_mask))
        if new_edge_ratio > 0.075:
            sticker_boundary_detected = True

    # 2. Occlusion check: regions where reference had strong edges/detail,
    #    but aligned image lost edges AND has high anomaly score
    ref_edge_density = cv2.GaussianBlur((edges_ref > 0).astype(np.float32), (15, 15), 4.0)
    aln_edge_density = cv2.GaussianBlur((edges_aln > 0).astype(np.float32), (15, 15), 4.0)
    lost_detail_map = np.clip(ref_edge_density - aln_edge_density, 0.0, 1.0)
    occluded_mask = ((lost_detail_map > 0.14) & (comparison_res["anomaly_map"] > 0.28) & (valid_mask > 0)).astype(np.uint8) * 255

    occluded_regions = []
    contours, _ = cv2.findContours(occluded_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = max(150, int(0.002 * h * w))
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area >= min_area:
            rx, ry, rw, rh = cv2.boundingRect(cnt)
            occluded_regions.append(
                {
                    "bbox": [int(rx), int(ry), int(rw), int(rh)],
                    "area": int(area),
                    "category": "occluded",
                }
            )

    occlusion_detected = len(occluded_regions) > 0

    return {
        "sticker_boundary_detected": sticker_boundary_detected,
        "ring_new_edge_ratio": round(new_edge_ratio, 4),
        "occlusion_detected": occlusion_detected,
        "occluded_regions": occluded_regions,
        "ring_bbox": [int(ox1), int(oy1), int(ox2 - ox1), int(oy2 - oy1)],
    }


def classify_result(
    qr_match: bool,
    comparison_res: dict,
    sticker_res: dict,
) -> tuple[str, list[str]]:
    """
    Classify the scan conservatively.

    A decoded QR payload match is stronger evidence of QR-content identity than
    pixel-level QR SSIM. Camera sampling, perspective interpolation, blur, and
    display/print texture can make QR SSIM very low for a genuine photograph.
    Sticker/edge heuristics are experimental and must not independently reject
    a scan when the decoded payload matches.
    """
    reasons = []

    if not qr_match:
        return "POSSIBLE TAMPERING", [
            "QR payment information changed compared with the registered sign."
        ]

    if sticker_res.get("occlusion_detected"):
        return "POSSIBLE TAMPERING", [
            "Printed content appears covered or occluded compared with the registered sign."
        ]

    if sticker_res.get("sticker_boundary_detected"):
        return "POSSIBLE TAMPERING", [
            "A new sticker-like boundary or overlay was detected around the registered QR area."
        ]

    qr_ssim = float(comparison_res.get("qr_ssim", 1.0))
    global_ssim = float(comparison_res.get("global_ssim", 1.0))
    surr_ssim = float(comparison_res.get("surrounding_ssim", 1.0))
    anom_ratio = float(comparison_res.get("anomalous_area_ratio", 0.0))

    # With an identical decoded payload, low pixel SSIM inside the QR is not
    # sufficient evidence of tampering. Keep it as a diagnostic metric only.
    # A phone photograph can produce very low pixel SSIM from moire,
    # resampling, glare, paper texture, and perspective interpolation even
    # after successful alignment. Do not flag on SSIM alone. Require both
    # extremely poor similarity and a large anomalous region before warning.
    severe_surrounding_change = (
        (surr_ssim < 0.12 and anom_ratio > 0.30)
        or (global_ssim < 0.15 and anom_ratio > 0.30)
    )

    if severe_surrounding_change:
        return "POSSIBLE TAMPERING", [
            "The decoded QR information matches, but substantial changes were detected in the surrounding sign. Please inspect the comparison images."
        ]

    reasons.append(
        "The decoded QR information matches the registered reference. Minor visual differences may be caused by camera angle, lighting, focus, or image texture."
    )
    if qr_ssim < 0.62:
        reasons.append(
            "QR pixel similarity was low, but this was not treated as tampering because the QR payload decoded to the registered value."
        )

    return "MATCH", reasons
