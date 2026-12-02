import cv2
import numpy as np


# BGR colors matching the SignSentry design palette
COLOR_QR_CHANGE = (68, 68, 239)       # Red #EF4444
COLOR_STRUCTURAL = (11, 158, 245)     # Amber #F59E0B
COLOR_STICKER = (212, 182, 6)         # Cyan #06B6D4
COLOR_OCCLUDED = (247, 85, 168)       # Purple #A855F7


def generate_heatmap(ref_bgr: np.ndarray, anomaly_map: np.ndarray, valid_mask: np.ndarray) -> np.ndarray:
    """Create a difference heatmap overlaid on the grayscale reference image."""
    norm_map = np.clip(anomaly_map * 255.0, 0, 255).astype(np.uint8)
    norm_map = np.where(valid_mask > 0, norm_map, 0)
    heat = cv2.applyColorMap(norm_map, cv2.COLORMAP_INFERNO)

    gray = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY)
    gray_bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    blended = cv2.addWeighted(gray_bgr, 0.55, heat, 0.45, 0)
    return blended


def _draw_translucent_box(
    img: np.ndarray, bbox: list[int], color: tuple[int, int, int], label: str, alpha: float = 0.22
) -> None:
    x, y, w, h = bbox
    h_img, w_img = img.shape[:2]
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(w_img, x + w), min(h_img, y + h)
    if x2 <= x1 or y2 <= y1:
        return

    overlay = img.copy()
    cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)
    cv2.addWeighted(overlay, alpha, img, 1.0 - alpha, 0, img)
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)

    if label:
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.48
        thickness = 1
        (tw, th), _ = cv2.getTextSize(label, font, scale, thickness)
        ly1 = max(0, y1 - th - 8)
        ly2 = ly1 + th + 6
        cv2.rectangle(img, (x1, ly1), (min(w_img, x1 + tw + 10), ly2), color, -1)
        cv2.putText(img, label, (x1 + 5, ly2 - 4), font, scale, (255, 255, 255), thickness, cv2.LINE_AA)


def generate_annotated_image(
    aligned_bgr: np.ndarray,
    qr_match: bool,
    comparison_res: dict,
    sticker_res: dict,
) -> np.ndarray:
    """
    Create an annotated comparison image marking suspicious regions with
    distinct colors for QR changes, structural differences, sticker boundaries,
    and occluded areas, plus a bottom legend bar.
    """
    annotated = aligned_bgr.copy()
    qx, qy, qw, qh = comparison_res["qr_bbox"]

    if not qr_match or comparison_res["qr_ssim"] < 0.62:
        label = "QR Payload Changed" if not qr_match else "QR Pattern Diff"
        _draw_translucent_box(annotated, [qx, qy, qw, qh], COLOR_QR_CHANGE, label, alpha=0.25)

    for reg in comparison_res["suspicious_regions"]:
        if reg["category"] == "qr_pattern" and (not qr_match or comparison_res["qr_ssim"] < 0.62):
            continue
        _draw_translucent_box(
            annotated,
            reg["bbox"],
            COLOR_STRUCTURAL,
            "Visual Change",
            alpha=0.20,
        )

    if sticker_res.get("sticker_boundary_detected"):
        _draw_translucent_box(
            annotated,
            sticker_res["ring_bbox"],
            COLOR_STICKER,
            "Sticker Boundary",
            alpha=0.12,
        )

    for occ in sticker_res.get("occluded_regions", []):
        _draw_translucent_box(
            annotated,
            occ["bbox"],
            COLOR_OCCLUDED,
            "Covered Area",
            alpha=0.25,
        )

    # Add compact dark legend bar at the bottom
    h, w = annotated.shape[:2]
    bar_h = 34
    bar = np.full((bar_h, w, 3), (32, 23, 17), dtype=np.uint8)  # #111720-ish BGR
    items = [
        ("QR Change", COLOR_QR_CHANGE),
        ("Structural Diff", COLOR_STRUCTURAL),
        ("Sticker Edge", COLOR_STICKER),
        ("Covered Area", COLOR_OCCLUDED),
    ]
    x_cursor = 12
    font = cv2.FONT_HERSHEY_SIMPLEX
    for name, color in items:
        if x_cursor + 125 > w:
            break
        cv2.rectangle(bar, (x_cursor, 10), (x_cursor + 12, 22), color, -1)
        cv2.putText(bar, name, (x_cursor + 18, 21), font, 0.42, (240, 244, 248), 1, cv2.LINE_AA)
        x_cursor += 130

    return np.vstack([annotated, bar])
