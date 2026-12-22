import io
import os
import shutil
import tempfile
import cv2
import numpy as np
import pytest
import qrcode

from app import create_app
from config import TestConfig
from models import db, User, RegisteredSign, ScanRecord
from computer_vision.qr_detection import detect_qr_codes
from computer_vision.pipeline import run_verification_pipeline, select_primary_qr
from computer_vision.tamper_detection import classify_result


def make_payment_sign_image(
    qr_payload: str = "upi://pay?pa=cafe@bank&pn=BlueMoonCafe&am=0",
    merchant_title: str = "BLUE MOON CAFE",
    subtitle: str = "SCAN & PAY HERE",
    width: int = 720,
    height: int = 900,
) -> np.ndarray:
    """
    Generate a realistic synthetic physical payment sign with borders,
    header banner, merchant logo shapes, text, and a crisp QR code.
    """
    img = np.full((height, width, 3), (242, 244, 248), dtype=np.uint8)

    # Outer decorative card border
    cv2.rectangle(img, (24, 24), (width - 24, height - 24), (30, 41, 59), 6)
    cv2.rectangle(img, (40, 40), (width - 40, height - 40), (148, 163, 184), 2)

    # Header banner
    cv2.rectangle(img, (40, 40), (width - 40, 170), (20, 184, 166), -1)

    # Simple geometric logo icon on left of header
    cv2.circle(img, (110, 105), 36, (15, 23, 42), -1)
    cv2.circle(img, (110, 105), 22, (255, 255, 255), 3)
    cv2.line(img, (95, 105), (125, 105), (20, 184, 166), 4)

    # Merchant name
    cv2.putText(
        img,
        merchant_title,
        (170, 112),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.15,
        (15, 23, 42),
        3,
        cv2.LINE_AA,
    )

    # Subtitle
    cv2.putText(
        img,
        subtitle,
        (185, 225),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.95,
        (30, 41, 59),
        2,
        cv2.LINE_AA,
    )

    # Generate QR code
    qr = qrcode.QRCode(version=2, box_size=10, border=4)
    qr.add_data(qr_payload)
    qr.make(fit=True)
    qr_pil = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_np = cv2.cvtColor(np.array(qr_pil), cv2.COLOR_RGB2BGR)
    qr_size = 380
    qr_resized = cv2.resize(qr_np, (qr_size, qr_size), interpolation=cv2.INTER_NEAREST)

    x_off = (width - qr_size) // 2
    y_off = 260
    img[y_off : y_off + qr_size, x_off : x_off + qr_size] = qr_resized
    cv2.rectangle(img, (x_off - 6, y_off - 6), (x_off + qr_size + 6, y_off + qr_size + 6), (51, 65, 85), 2)

    # Footer details (provides rich ORB features around the sign)
    cv2.putText(
        img,
        "MERCHANT ID: BMC-9042-POS",
        (135, 720),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (51, 65, 85),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        img,
        "VERIFIED COUNTER TERMINAL #1",
        (125, 775),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (71, 85, 105),
        2,
        cv2.LINE_AA,
    )
    # Corner fiducial accents
    for cx, cy in [(75, 825), (width - 75, 825)]:
        cv2.rectangle(img, (cx - 18, cy - 12), (cx + 18, cy + 12), (20, 184, 166), -1)

    return img


def encode_jpg_bytes(img_bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])
    assert ok
    return buf.tobytes()


@pytest.fixture
def temp_env():
    tmp_dir = tempfile.mkdtemp(prefix="signsentry_test_")

    class LocalTestConfig(TestConfig):
        UPLOAD_FOLDER = os.path.join(tmp_dir, "uploads")
        REFERENCE_FOLDER = os.path.join(UPLOAD_FOLDER, "reference")
        SCANS_FOLDER = os.path.join(UPLOAD_FOLDER, "scans")
        RESULTS_FOLDER = os.path.join(UPLOAD_FOLDER, "results")

    app = create_app(LocalTestConfig)
    yield app, tmp_dir
    shutil.rmtree(tmp_dir, ignore_errors=True)


def _register_and_login(client, email="owner@example.com", business="Blue Moon Cafe"):
    client.post(
        "/signup",
        data={
            "full_name": "Alex Owner",
            "business_name": business,
            "email": email,
            "phone": "555-0100",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "agree_terms": "1",
        },
        follow_redirects=True,
    )


def test_cv_pipeline_five_core_scenarios(temp_env):
    app, tmp_dir = temp_env
    results_dir = os.path.join(tmp_dir, "results")
    os.makedirs(results_dir, exist_ok=True)

    ref_img = make_payment_sign_image()
    ref_path = os.path.join(tmp_dir, "ref.jpg")
    cv2.imwrite(ref_path, ref_img)

    dets = detect_qr_codes(ref_img)
    assert len(dets) == 1
    ref_det = dets[0]

    # Test 1: Original sign under similar conditions -> MATCH
    same_path = os.path.join(tmp_dir, "same.jpg")
    cv2.imwrite(same_path, ref_img)
    res1 = run_verification_pipeline(
        ref_path, same_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res1["result"] == "MATCH", f"Expected MATCH, got {res1}"
    assert res1["qr_match"] is True

    # Test 2: Different QR sticker -> POSSIBLE TAMPERING
    tampered_qr_img = make_payment_sign_image(qr_payload="upi://pay?pa=fraudster@evil&pn=Fake")
    tampered_qr_path = os.path.join(tmp_dir, "tampered_qr.jpg")
    cv2.imwrite(tampered_qr_path, tampered_qr_img)
    res2 = run_verification_pipeline(
        ref_path, tampered_qr_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res2["result"] == "POSSIBLE TAMPERING", f"Expected POSSIBLE TAMPERING, got {res2}"
    assert res2["qr_match"] is False

    # Test 3: Partially covered sign (occluding printed merchant header/footer) -> POSSIBLE TAMPERING
    covered_img = ref_img.copy()
    cv2.rectangle(covered_img, (150, 680), (590, 810), (220, 40, 40), -1)  # Red sticker covering footer text
    covered_path = os.path.join(tmp_dir, "covered.jpg")
    cv2.imwrite(covered_path, covered_img)
    res3 = run_verification_pipeline(
        ref_path, covered_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res3["result"] == "POSSIBLE TAMPERING"

    # Test 4: Different camera angle (perspective warp) -> MATCH
    h, w = ref_img.shape[:2]
    src_pts = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst_pts = np.float32([[45, 30], [w - 30, 55], [w - 50, h - 25], [25, h - 45]])
    M = cv2.getPerspectiveTransform(src_pts, dst_pts)
    angled_img = cv2.warpPerspective(ref_img, M, (w, h), borderValue=(200, 200, 200))
    angled_path = os.path.join(tmp_dir, "angled.jpg")
    cv2.imwrite(angled_path, angled_img)
    res4 = run_verification_pipeline(
        ref_path, angled_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res4["result"] == "MATCH", f"Expected MATCH for angled view, got {res4}"

    # Test 5: Different lighting (darker + warmer + contrast shift) -> MATCH
    lit_img = np.clip(ref_img.astype(np.float32) * 0.68 + np.array([0, 8, 16]), 0, 255).astype(np.uint8)
    lit_path = os.path.join(tmp_dir, "lighting.jpg")
    cv2.imwrite(lit_path, lit_img)
    res5 = run_verification_pipeline(
        ref_path, lit_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res5["result"] == "MATCH", f"Expected MATCH for lighting shift, got {res5}"


def test_quality_and_edge_cases(temp_env):
    app, tmp_dir = temp_env
    results_dir = os.path.join(tmp_dir, "results")
    os.makedirs(results_dir, exist_ok=True)

    ref_img = make_payment_sign_image()
    ref_path = os.path.join(tmp_dir, "ref.jpg")
    cv2.imwrite(ref_path, ref_img)
    ref_det = detect_qr_codes(ref_img)[0]

    # Blurry photo -> RETAKE PHOTO
    blurry = cv2.GaussianBlur(ref_img, (31, 31), 12)
    blur_path = os.path.join(tmp_dir, "blur.jpg")
    cv2.imwrite(blur_path, blurry)
    res_blur = run_verification_pipeline(
        ref_path, blur_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res_blur["result"] == "RETAKE PHOTO"

    # Extremely dark image -> RETAKE PHOTO
    dark = (ref_img.astype(np.float32) * 0.08).astype(np.uint8)
    dark_path = os.path.join(tmp_dir, "dark.jpg")
    cv2.imwrite(dark_path, dark)
    res_dark = run_verification_pipeline(
        ref_path, dark_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res_dark["result"] == "RETAKE PHOTO"

    # Missing QR code -> RETAKE PHOTO
    no_qr = np.full((600, 600, 3), 210, dtype=np.uint8)
    cv2.putText(no_qr, "NO QR HERE", (150, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (20, 20, 20), 3)
    no_qr_path = os.path.join(tmp_dir, "no_qr.jpg")
    cv2.imwrite(no_qr_path, no_qr)
    res_no_qr = run_verification_pipeline(
        ref_path, no_qr_path, ref_det["content"], ref_det["hash"], ref_det["corners"], results_dir
    )
    assert res_no_qr["result"] == "RETAKE PHOTO"


def test_occlusion_and_sticker_classification():
    comparison = {
        "qr_ssim": 0.9,
        "global_ssim": 0.9,
        "surrounding_ssim": 0.9,
        "anomalous_area_ratio": 0.2,
    }

    result, reasons = classify_result(
        qr_match=True,
        comparison_res=comparison,
        sticker_res={
            "occlusion_detected": True,
            "sticker_boundary_detected": False,
        },
    )
    assert result == "POSSIBLE TAMPERING"
    assert any("occluded" in reason.lower() for reason in reasons)

    result, reasons = classify_result(
        qr_match=True,
        comparison_res=comparison,
        sticker_res={
            "occlusion_detected": False,
            "sticker_boundary_detected": True,
        },
    )
    assert result == "POSSIBLE TAMPERING"
    assert any("sticker" in reason.lower() for reason in reasons)


def test_primary_qr_selection_prefers_registered_hash():
    registered = {
        "hash": "registered",
        "corners": [[100, 100], [300, 100], [300, 300], [100, 300]],
    }
    larger_other = {
        "hash": "other",
        "corners": [[500, 100], [900, 100], [900, 500], [500, 500]],
    }

    selected = select_primary_qr(
        [larger_other, registered],
        ref_qr_hash="registered",
        ref_qr_corners=[[100, 100], [300, 100], [300, 300], [100, 300]],
    )
    assert selected is registered

    nearest = select_primary_qr(
        [larger_other, registered],
        ref_qr_hash="missing",
        ref_qr_corners=[[110, 110], [310, 110], [310, 310], [110, 310]],
    )
    assert nearest is registered


def test_multiple_qr_detection():
    canvas = np.full((600, 900, 3), 245, dtype=np.uint8)
    for idx, x_off in enumerate([60, 500]):
        qr = qrcode.QRCode(version=2, box_size=8, border=4)
        qr.add_data(f"https://pay.example.com/sign/{idx+1}")
        qr.make(fit=True)
        q_img = cv2.cvtColor(np.array(qr.make_image(fill_color="black", back_color="white").convert("RGB")), cv2.COLOR_RGB2BGR)
        q_resized = cv2.resize(q_img, (320, 320), interpolation=cv2.INTER_NEAREST)
        canvas[140:460, x_off : x_off + 320] = q_resized

    dets = detect_qr_codes(canvas)
    assert len(dets) == 2


def test_auth_isolation_and_routes(temp_env):
    app, _ = temp_env
    client_a = app.test_client()
    client_b = app.test_client()

    # Empty dashboard for User A
    _register_and_login(client_a, email="a@example.com", business="Shop A")
    resp = client_a.get("/dashboard")
    assert resp.status_code == 200
    assert b"No Payment QR Signs Registered Yet" in resp.data

    # Invalid file format rejected
    bad_resp = client_a.post(
        "/signs/register",
        data={
            "sign_name": "Bad Upload",
            "image": (io.BytesIO(b"not an image"), "fake.txt"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Unsupported file format" in bad_resp.data

    # Register valid sign for User A
    sign_bytes = encode_jpg_bytes(make_payment_sign_image())
    reg_resp = client_a.post(
        "/signs/register",
        data={
            "sign_name": "Main Counter",
            "description": "Front desk",
            "image": (io.BytesIO(sign_bytes), "sign.jpg"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert reg_resp.status_code == 200
    assert b"successfully registered" in reg_resp.data

    with app.app_context():
        sign = RegisteredSign.query.first()
        assert sign is not None
        sign_id = sign.id
        ref_rel = sign.reference_image_path

    # User A verifies sign via /api/verify
    ver_resp = client_a.post(
        "/api/verify",
        data={
            "sign_id": str(sign_id),
            "image": (io.BytesIO(sign_bytes), "scan.jpg"),
        },
        content_type="multipart/form-data",
    )
    assert ver_resp.status_code == 200
    ver_json = ver_resp.get_json()
    assert ver_json["result"] == "MATCH"
    scan_id = ver_json["scan_id"]

    resolve_resp = client_a.post(
        "/api/resolve-qr",
        data={"payload": "upi://pay?pa=cafe@bank&pn=BlueMoonCafe&am=0"},
    )
    assert resolve_resp.status_code == 200
    assert resolve_resp.get_json()["sign_id"] == sign_id

    unknown_resp = client_a.post(
        "/api/resolve-qr",
        data={"payload": "upi://pay?pa=unknown@example&pn=Unknown"},
    )
    assert unknown_resp.status_code == 404

    image_resolve_resp = client_a.post(
        "/api/resolve-qr-image",
        data={"image": (io.BytesIO(sign_bytes), "qr-frame.jpg")},
        content_type="multipart/form-data",
    )
    assert image_resolve_resp.status_code == 200
    assert image_resolve_resp.get_json()["sign_id"] == sign_id

    # User B signs up and tries to access User A's sign, scan, and media -> blocked!
    _register_and_login(client_b, email="b@example.com", business="Shop B")
    assert client_b.get(f"/signs/{sign_id}").status_code == 404
    assert client_b.get(f"/scans/{scan_id}").status_code == 404
    assert client_b.get(f"/media/{ref_rel}").status_code == 403

    # User A deletes sign -> cascades and removes scan records
    del_resp = client_a.post(f"/signs/{sign_id}/delete", follow_redirects=True)
    assert del_resp.status_code == 200
    with app.app_context():
        assert RegisteredSign.query.count() == 0
        assert ScanRecord.query.count() == 0



def test_health_endpoint(temp_env):
    app, _ = temp_env
    response = app.test_client().get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "app": "SignSentry"}


def test_security_headers_and_secure_cookies(temp_env):
    _, tmp_dir = temp_env

    class SecureTestConfig(TestConfig):
        UPLOAD_FOLDER = os.path.join(tmp_dir, "secure-uploads")
        REFERENCE_FOLDER = os.path.join(UPLOAD_FOLDER, "reference")
        SCANS_FOLDER = os.path.join(UPLOAD_FOLDER, "scans")
        RESULTS_FOLDER = os.path.join(UPLOAD_FOLDER, "results")
        SESSION_COOKIE_SECURE = True
        REMEMBER_COOKIE_SECURE = True

    secure_app = create_app(SecureTestConfig)
    secure_app.config.update(TESTING=False)
    secure_client = secure_app.test_client()
    response = secure_client.get("/health")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert secure_app.config["SESSION_COOKIE_SECURE"] is True
    assert secure_app.config["REMEMBER_COOKIE_SECURE"] is True


def test_login_rejects_external_and_protocol_relative_next_urls(temp_env):
    app, _ = temp_env
    client = app.test_client()
    _register_and_login(client, email="redirect@example.com", business="Redirect Shop")
    client.post("/logout")

    # A local path may be used as a post-login destination.
    safe = client.post(
        "/login?next=/history",
        data={"email": "redirect@example.com", "password": "Password123!"},
    )
    assert safe.status_code == 302
    assert safe.headers["Location"].endswith("/history")

    client.post("/logout")
    unsafe = client.post(
        "/login?next=//example.com",
        data={"email": "redirect@example.com", "password": "Password123!"},
    )
    assert unsafe.status_code == 302
    assert unsafe.headers["Location"].endswith("/dashboard")
