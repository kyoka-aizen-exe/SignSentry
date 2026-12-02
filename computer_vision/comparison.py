import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim


def normalize_lighting(
    ref_bgr: np.ndarray, aligned_bgr: np.ndarray, valid_mask: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """
    Stage 5: Convert to grayscale, apply CLAHE for local contrast normalization,
    and match global mean/std brightness of the aligned image to the reference
    over the valid region so reasonable lighting changes do not trigger false alerts.
    """
    ref_gray = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY)
    aln_gray = cv2.cvtColor(aligned_bgr, cv2.COLOR_BGR2GRAY)

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    ref_eq = clahe.apply(ref_gray).astype(np.float32)
    aln_eq = clahe.apply(aln_gray).astype(np.float32)

    mask_bool = valid_mask > 0
    if np.any(mask_bool):
        ref_mean = float(ref_eq[mask_bool].mean())
        ref_std = float(ref_eq[mask_bool].std()) + 1e-5
        aln_mean = float(aln_eq[mask_bool].mean())
        aln_std = float(aln_eq[mask_bool].std()) + 1e-5

        aln_norm = (aln_eq - aln_mean) * (ref_std / aln_std) + ref_mean
        aln_norm = np.clip(aln_norm, 0, 255)
    else:
        aln_norm = aln_eq

    return ref_eq.astype(np.uint8), aln_norm.astype(np.uint8)


def compare_images(
    ref_bgr: np.ndarray,
    aligned_bgr: np.ndarray,
    valid_mask: np.ndarray,
    ref_qr_corners: list,
) -> dict:
    """
    Stage 6 & 7: Structural similarity (SSIM), multi-scale normalized absolute difference,
    edge-map comparison, QR-pattern comparison, and suspicious region contour extraction.
    """
    ref_norm, aln_norm = normalize_lighting(ref_bgr, aligned_bgr, valid_mask)
    h, w = ref_norm.shape[:2]
    mask_bool = valid_mask > 0

    # Slight blur reduces sub-pixel interpolation noise after perspective warping
    ref_smooth = cv2.GaussianBlur(ref_norm, (3, 3), 0.6)
    aln_smooth = cv2.GaussianBlur(aln_norm, (3, 3), 0.6)

    # 1. Global & Local SSIM
    win_size = min(11, h if h % 2 == 1 else h - 1, w if w % 2 == 1 else w - 1)
    win_size = max(3, win_size)
    _, ssim_map = ssim(
        ref_smooth,
        aln_smooth,
        full=True,
        win_size=win_size,
        data_range=255,
    )
    ssim_map = np.clip(ssim_map, 0.0, 1.0)
    global_ssim = float(ssim_map[mask_bool].mean()) if np.any(mask_bool) else 0.0

    # 2. Multi-scale normalized absolute difference
    abs_diff_full = cv2.absdiff(ref_smooth, aln_smooth).astype(np.float32) / 255.0
    half_w, half_h = max(16, w // 2), max(16, h // 2)
    ref_half = cv2.resize(ref_smooth, (half_w, half_h), interpolation=cv2.INTER_AREA)
    aln_half = cv2.resize(aln_smooth, (half_w, half_h), interpolation=cv2.INTER_AREA)
    abs_diff_half = cv2.absdiff(ref_half, aln_half).astype(np.float32) / 255.0
    abs_diff_half_up = cv2.resize(abs_diff_half, (w, h), interpolation=cv2.INTER_LINEAR)
    multi_scale_diff = 0.6 * abs_diff_full + 0.4 * abs_diff_half_up

    # 3. Edge-map comparison (dilated to tolerate 1-2px alignment jitter)
    edges_ref = cv2.Canny(ref_smooth, 60, 160)
    edges_aln = cv2.Canny(aln_smooth, 60, 160)
    dilate_k = np.ones((3, 3), np.uint8)
    edges_ref_d = cv2.dilate(edges_ref, dilate_k, iterations=1)
    edges_aln_d = cv2.dilate(edges_aln, dilate_k, iterations=1)
    edge_diff = cv2.absdiff(edges_ref_d, edges_aln_d).astype(np.float32) / 255.0
    edge_diff_smooth = cv2.GaussianBlur(edge_diff, (7, 7), 1.5)

    # 4. Combined anomaly map in [0, 1]
    ssim_anom = 1.0 - ssim_map
    combined_anom = 0.50 * ssim_anom + 0.30 * multi_scale_diff + 0.20 * edge_diff_smooth
    combined_anom = np.where(mask_bool, combined_anom, 0.0)

    # 5. QR pattern specific comparison
    qr_pts = np.array(ref_qr_corners, dtype=np.int32).reshape(4, 2)
    qx, qy, qw, qh = cv2.boundingRect(qr_pts)
    qx2 = min(w, qx + qw)
    qy2 = min(h, qy + qh)
    qx = max(0, qx)
    qy = max(0, qy)

    qr_ssim = 1.0
    qr_diff_mean = 0.0
    if qx2 - qx >= 16 and qy2 - qy >= 16:
        qr_ref_crop = ref_smooth[qy:qy2, qx:qx2]
        qr_aln_crop = aln_smooth[qy:qy2, qx:qx2]
        q_win = min(7, (qy2 - qy) if (qy2 - qy) % 2 == 1 else (qy2 - qy) - 1,
                    (qx2 - qx) if (qx2 - qx) % 2 == 1 else (qx2 - qx) - 1)
        q_win = max(3, q_win)
        qr_ssim_val, _ = ssim(qr_ref_crop, qr_aln_crop, full=True, win_size=q_win, data_range=255)
        qr_ssim = float(np.clip(qr_ssim_val, 0.0, 1.0))
        qr_diff_mean = float(np.mean(cv2.absdiff(qr_ref_crop, qr_aln_crop)) / 255.0)

    # 6. Surrounding area comparison (outside QR bounding box)
    surr_mask = mask_bool.copy()
    surr_mask[qy:qy2, qx:qx2] = False
    surr_ssim = float(ssim_map[surr_mask].mean()) if np.any(surr_mask) else global_ssim

    # 7. Extract suspicious region contours
    anom_thresh = (combined_anom > 0.32).astype(np.uint8) * 255
    morph_k = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    anom_clean = cv2.morphologyEx(anom_thresh, cv2.MORPH_CLOSE, morph_k)
    anom_clean = cv2.morphologyEx(anom_clean, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))

    contours, _ = cv2.findContours(anom_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_contour_area = max(120, int(0.0018 * h * w))
    suspicious_regions = []
    total_anom_area = 0

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_contour_area:
            continue
        rx, ry, rw, rh = cv2.boundingRect(cnt)
        region_score = float(combined_anom[ry : ry + rh, rx : rx + rw].mean())
        if region_score < 0.25:
            continue
        total_anom_area += area

        # Determine if region overlaps QR area
        inter_x1 = max(rx, qx)
        inter_y1 = max(ry, qy)
        inter_x2 = min(rx + rw, qx2)
        inter_y2 = min(ry + rh, qy2)
        overlaps_qr = inter_x2 > inter_x1 and inter_y2 > inter_y1

        suspicious_regions.append(
            {
                "bbox": [int(rx), int(ry), int(rw), int(rh)],
                "area": int(area),
                "score": round(region_score, 3),
                "category": "qr_pattern" if overlaps_qr else "structural",
            }
        )

    valid_area = max(1, int(np.sum(mask_bool)))
    anomalous_area_ratio = float(total_anom_area) / float(valid_area)

    return {
        "global_ssim": round(global_ssim, 4),
        "surrounding_ssim": round(surr_ssim, 4),
        "qr_ssim": round(qr_ssim, 4),
        "qr_diff_mean": round(qr_diff_mean, 4),
        "anomalous_area_ratio": round(anomalous_area_ratio, 4),
        "suspicious_regions": suspicious_regions,
        "anomaly_map": combined_anom,
        "edges_ref": edges_ref,
        "edges_aln": edges_aln,
        "ref_norm": ref_norm,
        "aln_norm": aln_norm,
        "qr_bbox": [int(qx), int(qy), int(qx2 - qx), int(qy2 - qy)],
    }
