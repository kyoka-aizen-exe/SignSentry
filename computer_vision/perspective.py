import cv2
import numpy as np


def warp_to_reference_frame(
    current_bgr: np.ndarray, homography: np.ndarray, ref_shape: tuple[int, int]
) -> tuple[np.ndarray, np.ndarray]:
    """
    Stage 3: Apply perspective transformation to warp the current photograph
    into the registered reference coordinate system.

    Returns:
        warped_bgr: Current image warped to reference dimensions (H, W, 3)
        valid_mask: Binary uint8 mask (255 where warped pixels are valid, 0 for border padding)
    """
    ref_h, ref_w = ref_shape[:2]
    warped_bgr = cv2.warpPerspective(
        current_bgr,
        homography,
        (ref_w, ref_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0),
    )

    ones = np.ones(current_bgr.shape[:2], dtype=np.uint8) * 255
    valid_mask = cv2.warpPerspective(
        ones,
        homography,
        (ref_w, ref_h),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    # Erode slightly to remove interpolation fringe at the warped boundary
    kernel = np.ones((5, 5), np.uint8)
    valid_mask = cv2.erode(valid_mask, kernel, iterations=1)
    return warped_bgr, valid_mask


def compute_qr_perspective_homography(
    cur_corners: np.ndarray, ref_corners: np.ndarray
) -> np.ndarray | None:
    """
    Compute a perspective transform mapping cur_corners -> ref_corners.
    Used only as a geometric fallback or auxiliary check.
    """
    if cur_corners is None or ref_corners is None:
        return None
    src = np.array(cur_corners, dtype=np.float32).reshape(4, 2)
    dst = np.array(ref_corners, dtype=np.float32).reshape(4, 2)
    return cv2.getPerspectiveTransform(src, dst)
