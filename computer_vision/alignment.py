import cv2
import numpy as np
from computer_vision.perspective import warp_to_reference_frame, compute_qr_perspective_homography


def _build_surrounding_mask(shape: tuple[int, int], qr_corners: np.ndarray, margin_ratio: float = 0.08) -> np.ndarray:
    """
    Create a uint8 mask (255 = allowed, 0 = excluded) that masks OUT the QR interior
    plus a small margin, so ORB features come from the surrounding sign (logo, text, borders).
    """
    h, w = shape[:2]
    mask = np.ones((h, w), dtype=np.uint8) * 255
    if qr_corners is None or len(qr_corners) != 4:
        return mask

    pts = np.array(qr_corners, dtype=np.float32).reshape(4, 2)
    center = pts.mean(axis=0)
    expanded = center + (pts - center) * (1.0 + margin_ratio)
    expanded = np.clip(expanded, [0, 0], [w - 1, h - 1]).astype(np.int32)
    cv2.fillPoly(mask, [expanded], 0)
    return mask


def _is_homography_sane(H: np.ndarray, cur_shape: tuple[int, int], ref_shape: tuple[int, int]) -> bool:
    """Check that homography maps current image corners to a non-degenerate convex quad with reasonable scale."""
    if H is None or H.shape != (3, 3):
        return False
    ch, cw = cur_shape[:2]
    rh, rw = ref_shape[:2]

    corners = np.array([[[0, 0]], [[cw, 0]], [[cw, ch]], [[0, ch]]], dtype=np.float32)
    try:
        projected = cv2.perspectiveTransform(corners, H).reshape(4, 2)
    except cv2.error:
        return False

    if not np.all(np.isfinite(projected)):
        return False

    if not cv2.isContourConvex(projected.astype(np.float32)):
        return False

    proj_area = float(cv2.contourArea(projected))
    ref_area = float(rh * rw)
    if ref_area <= 0:
        return False

    area_ratio = proj_area / ref_area
    if area_ratio < 0.18 or area_ratio > 6.5:
        return False

    return True


def _compute_reprojection_error(
    H: np.ndarray, src_pts: np.ndarray, dst_pts: np.ndarray, inlier_mask: np.ndarray
) -> float:
    inliers = inlier_mask.ravel().astype(bool)
    if not np.any(inliers):
        return 999.0
    s = src_pts[inliers].reshape(-1, 1, 2)
    d = dst_pts[inliers].reshape(-1, 2)
    proj = cv2.perspectiveTransform(s, H).reshape(-1, 2)
    errors = np.linalg.norm(proj - d, axis=1)
    return float(np.mean(errors))


def align_to_reference(
    ref_bgr: np.ndarray,
    cur_bgr: np.ndarray,
    ref_qr_corners: list,
    cur_qr_corners: list,
) -> dict:
    """
    Stage 4: Align current photograph to reference using ORB features on the
    surrounding sign area + BFMatcher + Lowe's ratio test + RANSAC homography.
    Falls back to QR-geometry homography ONLY if surrounding features are too sparse,
    and rejects unreliable alignments.
    """
    ref_gray = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY)
    cur_gray = cv2.cvtColor(cur_bgr, cv2.COLOR_BGR2GRAY)

    ref_mask = _build_surrounding_mask(ref_gray.shape, np.array(ref_qr_corners, dtype=np.float32))
    cur_mask = _build_surrounding_mask(cur_gray.shape, np.array(cur_qr_corners, dtype=np.float32))

    orb = cv2.ORB_create(nfeatures=2500, scaleFactor=1.2, nlevels=8)
    kp_ref, des_ref = orb.detectAndCompute(ref_gray, ref_mask)
    kp_cur, des_cur = orb.detectAndCompute(cur_gray, cur_mask)

    H = None
    inlier_count = 0
    good_match_count = 0
    reproj_error = 999.0
    alignment_method = "orb_surrounding"

    if des_ref is not None and des_cur is not None and len(kp_ref) >= 10 and len(kp_cur) >= 10:
        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        raw_matches = bf.knnMatch(des_cur, des_ref, k=2)

        good = []
        for pair in raw_matches:
            if len(pair) == 2:
                m, n = pair
                if m.distance < 0.75 * n.distance:
                    good.append(m)

        good_match_count = len(good)
        if good_match_count >= 10:
            src_pts = np.float32([kp_cur[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
            dst_pts = np.float32([kp_ref[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)

            H_orb, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
            if H_orb is not None and mask is not None:
                inliers = int(mask.sum())
                if inliers >= 10 and _is_homography_sane(H_orb, cur_bgr.shape, ref_bgr.shape):
                    err = _compute_reprojection_error(H_orb, src_pts, dst_pts, mask)
                    if err < 8.0:
                        H = H_orb
                        inlier_count = inliers
                        reproj_error = err

    # Fallback to QR corner perspective transform if surrounding features were too sparse
    # (e.g., plain white background around QR), but mark it clearly
    if H is None and ref_qr_corners and cur_qr_corners:
        H_qr = compute_qr_perspective_homography(
            np.array(cur_qr_corners, dtype=np.float32),
            np.array(ref_qr_corners, dtype=np.float32),
        )
        if H_qr is not None and _is_homography_sane(H_qr, cur_bgr.shape, ref_bgr.shape):
            H = H_qr
            alignment_method = "qr_geometry_fallback"
            reproj_error = 2.5  # Nominal for 4-point exact fit

    if H is None:
        return {
            "ok": False,
            "reason": "Unable to reliably align the current photograph with the registered sign.",
            "alignment_quality": 0.0,
            "metrics": {
                "method": "failed",
                "good_matches": good_match_count,
                "inliers": 0,
                "reprojection_error": None,
                "overlap_ratio": 0.0,
            },
        }

    warped_bgr, valid_mask = warp_to_reference_frame(cur_bgr, H, ref_bgr.shape)
    overlap_ratio = float(np.mean(valid_mask > 0))

    if overlap_ratio < 0.48:
        return {
            "ok": False,
            "reason": "Too much of the registered sign is outside the captured frame for reliable comparison.",
            "alignment_quality": round(overlap_ratio * 0.5, 3),
            "metrics": {
                "method": alignment_method,
                "good_matches": good_match_count,
                "inliers": inlier_count,
                "reprojection_error": round(reproj_error, 3),
                "overlap_ratio": round(overlap_ratio, 4),
            },
        }

    # Compute alignment quality score in [0, 1]
    if alignment_method == "orb_surrounding":
        inlier_score = min(1.0, inlier_count / 40.0)
        err_score = max(0.0, 1.0 - (reproj_error / 8.0))
        quality = 0.45 * inlier_score + 0.30 * err_score + 0.25 * overlap_ratio
    else:
        quality = 0.55 * overlap_ratio + 0.20

    return {
        "ok": True,
        "warped_bgr": warped_bgr,
        "valid_mask": valid_mask,
        "homography": H,
        "alignment_quality": round(float(min(1.0, max(0.0, quality))), 3),
        "metrics": {
            "method": alignment_method,
            "good_matches": good_match_count,
            "inliers": inlier_count,
            "reprojection_error": round(reproj_error, 3),
            "overlap_ratio": round(overlap_ratio, 4),
        },
    }
