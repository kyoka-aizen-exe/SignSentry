import hashlib
import cv2
import numpy as np


def order_corners(pts: np.ndarray) -> np.ndarray:
    """
    Order 4 corner points consistently as:
    [top-left, top-right, bottom-right, bottom-left].
    """
    pts = np.array(pts, dtype=np.float32).reshape(4, 2)
    rect = np.zeros((4, 2), dtype=np.float32)

    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # top-left has smallest x + y
    rect[2] = pts[np.argmax(s)]  # bottom-right has largest x + y

    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # top-right has smallest y - x
    rect[3] = pts[np.argmax(diff)]  # bottom-left has largest y - x
    return rect


def corners_to_bbox(corners: np.ndarray) -> list[int]:
    """Convert 4x2 corner array to [x, y, w, h] integer bounding box."""
    xs = corners[:, 0]
    ys = corners[:, 1]
    x_min = int(max(0, np.floor(xs.min())))
    y_min = int(max(0, np.floor(ys.min())))
    x_max = int(np.ceil(xs.max()))
    y_max = int(np.ceil(ys.max()))
    return [x_min, y_min, max(1, x_max - x_min), max(1, y_max - y_min)]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _extract_from_detector(detector: cv2.QRCodeDetector, img: np.ndarray, scale: float = 1.0):
    results = []
    try:
        retval, decoded_info, points, _ = detector.detectAndDecodeMulti(img)
    except cv2.error:
        retval, decoded_info, points = False, [], None

    if retval and points is not None and len(decoded_info) > 0:
        for text, pts in zip(decoded_info, points):
            if text and pts is not None and len(pts) == 4:
                scaled_pts = order_corners(pts / scale)
                bbox = corners_to_bbox(scaled_pts)
                area = float(cv2.contourArea(scaled_pts))
                results.append(
                    {
                        "content": text,
                        "hash": sha256_text(text),
                        "corners": scaled_pts.tolist(),
                        "bbox": bbox,
                        "area": area,
                    }
                )

    if not results:
        try:
            text, pts, _ = detector.detectAndDecode(img)
            if text and pts is not None:
                pts_arr = np.array(pts, dtype=np.float32).reshape(-1, 2)
                if len(pts_arr) == 4:
                    scaled_pts = order_corners(pts_arr / scale)
                    bbox = corners_to_bbox(scaled_pts)
                    area = float(cv2.contourArea(scaled_pts))
                    results.append(
                        {
                            "content": text,
                            "hash": sha256_text(text),
                            "corners": scaled_pts.tolist(),
                            "bbox": bbox,
                            "area": area,
                        }
                    )
        except cv2.error:
            pass

    return results


def detect_qr_codes(image_bgr: np.ndarray) -> list[dict]:
    """
    Detect and decode all QR codes in a BGR image using OpenCV QRCodeDetector.
    Falls back to contrast-enhanced and upscaled variants if raw detection misses.
    """
    if image_bgr is None or image_bgr.size == 0:
        return []

    detector = cv2.QRCodeDetector()
    detections = _extract_from_detector(detector, image_bgr, scale=1.0)

    if not detections:
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        detections = _extract_from_detector(detector, enhanced, scale=1.0)

    if not detections:
        h, w = image_bgr.shape[:2]
        if max(h, w) < 1200:
            scale = 1.5
            upscaled = cv2.resize(
                image_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC
            )
            detections = _extract_from_detector(detector, upscaled, scale=scale)

    # Deduplicate overlapping detections with identical content
    unique = []
    for det in detections:
        cx = det["bbox"][0] + det["bbox"][2] / 2.0
        cy = det["bbox"][1] + det["bbox"][3] / 2.0
        is_dup = False
        for existing in unique:
            ex = existing["bbox"][0] + existing["bbox"][2] / 2.0
            ey = existing["bbox"][1] + existing["bbox"][3] / 2.0
            dist = ((cx - ex) ** 2 + (cy - ey) ** 2) ** 0.5
            if existing["hash"] == det["hash"] and dist < max(20.0, existing["bbox"][2] * 0.35):
                is_dup = True
                break
        if not is_dup:
            unique.append(det)

    # Sort largest QR first
    unique.sort(key=lambda d: d["area"], reverse=True)
    return unique
