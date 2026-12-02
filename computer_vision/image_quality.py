import cv2
import numpy as np


def assess_image_quality(image_bgr: np.ndarray, qr_detections: list[dict] | None = None) -> dict:
    """
    Stage 1: Assess image resolution, blur (Laplacian variance), brightness,
    exposure clipping, contrast, QR visibility, and framing.
    Returns {"ok": bool, "issues": list[str], "metrics": dict}.
    """
    issues = []
    if image_bgr is None or image_bgr.size == 0:
        return {
            "ok": False,
            "issues": ["The image could not be decoded."],
            "metrics": {},
        }

    h, w = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    # 1. Resolution check
    min_dim = min(h, w)
    if min_dim < 300:
        issues.append(
            f"Image resolution is too low ({w}x{h}). Please capture a clearer, closer photo."
        )

    # 2. Blur estimation via variance of Laplacian
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if lap_var < 35.0:
        issues.append(
            "Photograph is too blurry for reliable verification. Hold the camera steady and refocus."
        )

    # 3. Brightness & exposure clipping
    mean_brightness = float(gray.mean())
    std_contrast = float(gray.std())
    dark_ratio = float(np.mean(gray <= 12))
    bright_ratio = float(np.mean(gray >= 248))

    if mean_brightness < 38.0 or dark_ratio > 0.65:
        issues.append("Lighting is too dark. Please move to a better-lit area or use flash.")
    elif mean_brightness > 238.0 or bright_ratio > 0.72:
        issues.append("Image is severely overexposed or washed out by glare.")
    elif std_contrast < 18.0:
        issues.append("Image contrast is too low to distinguish printed sign details.")

    # 4. QR visibility & framing
    qr_area_ratio = 0.0
    if qr_detections is not None:
        if len(qr_detections) == 0:
            issues.append(
                "No readable QR code could be detected. Ensure the entire QR sign is visible and in focus."
            )
        else:
            primary = qr_detections[0]
            qr_area_ratio = float(primary["area"]) / float(max(1, h * w))
            if qr_area_ratio < 0.004:
                issues.append(
                    "The QR code appears too small or far away. Move closer to the payment sign."
                )

            # Check if QR corners are clipped at the image edge
            corners = np.array(primary["corners"], dtype=np.float32)
            margin = 2.0
            if (
                np.any(corners[:, 0] < margin)
                or np.any(corners[:, 1] < margin)
                or np.any(corners[:, 0] > w - margin)
                or np.any(corners[:, 1] > h - margin)
            ):
                issues.append(
                    "The sign or QR code appears partially cut off at the edge of the photograph."
                )

    metrics = {
        "width": int(w),
        "height": int(h),
        "laplacian_variance": round(lap_var, 2),
        "mean_brightness": round(mean_brightness, 2),
        "contrast_std": round(std_contrast, 2),
        "dark_ratio": round(dark_ratio, 4),
        "bright_ratio": round(bright_ratio, 4),
        "qr_area_ratio": round(qr_area_ratio, 4),
    }

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "metrics": metrics,
    }
