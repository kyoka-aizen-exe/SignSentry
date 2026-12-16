import json
import os
import uuid
import cv2
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    current_app,
    session,
    abort,
)
from flask_login import login_required, current_user

from models import db, RegisteredSign
from utils import validate_and_save_upload, resolve_upload_path, delete_upload_file
from computer_vision.qr_detection import detect_qr_codes

registration_bp = Blueprint("registration", __name__)


def _finalize_sign_registration(
    sign_name: str,
    description: str,
    ref_rel: str,
    qr_det: dict,
    img_w: int,
    img_h: int,
) -> RegisteredSign:
    metadata = {
        "width": int(img_w),
        "height": int(img_h),
        "bbox": qr_det["bbox"],
        "area": qr_det["area"],
    }
    sign = RegisteredSign(
        user_id=current_user.id,
        sign_name=sign_name,
        description=description or None,
        reference_image_path=ref_rel,
        reference_qr_content=qr_det["content"],
        reference_qr_hash=qr_det["hash"],
        qr_coordinates=json.dumps(qr_det["corners"]),
        image_metadata=json.dumps(metadata),
    )
    db.session.add(sign)
    db.session.commit()
    return sign


@registration_bp.route("/signs")
@login_required
def my_signs():
    signs = (
        RegisteredSign.query.filter_by(user_id=current_user.id)
        .order_by(RegisteredSign.created_at.desc())
        .all()
    )
    return render_template("my_signs.html", signs=signs)


@registration_bp.route("/signs/register", methods=["GET", "POST"])
@login_required
def register_sign():
    if request.method == "POST":
        # Handle selection from multiple detected QR codes
        if request.form.get("action") == "select_qr":
            pending = session.get("pending_registration")
            if not pending or pending.get("user_id") != current_user.id:
                flash("Registration session expired. Please upload the sign again.", "warning")
                return redirect(url_for("registration.register_sign"))

            try:
                idx = int(request.form.get("qr_index", -1))
                detections = pending["detections"]
                if idx < 0 or idx >= len(detections):
                    raise ValueError("Invalid selection")
            except (ValueError, TypeError):
                flash("Please select a valid QR code from the list.", "danger")
                return render_template("select_qr.html", pending=pending)

            chosen = detections[idx]
            delete_upload_file(pending.get("preview_rel"))

            sign = _finalize_sign_registration(
                sign_name=pending["sign_name"],
                description=pending["description"],
                ref_rel=pending["ref_rel"],
                qr_det=chosen,
                img_w=pending["width"],
                img_h=pending["height"],
            )
            session.pop("pending_registration", None)
            flash(f'"{sign.sign_name}" successfully registered.', "success")
            return redirect(url_for("registration.sign_detail", sign_id=sign.id, registered=1))

        # Normal registration submission
        sign_name = (request.form.get("sign_name") or "").strip()
        description = (request.form.get("description") or "").strip()
        image_file = request.files.get("image")

        if len(sign_name) < 2:
            flash("Please provide a descriptive sign name (at least 2 characters).", "danger")
            return render_template("register_sign.html", sign_name=sign_name, description=description)

        try:
            ref_rel = validate_and_save_upload(image_file, "reference", prefix=f"u{current_user.id}")
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template("register_sign.html", sign_name=sign_name, description=description)

        abs_path = resolve_upload_path(ref_rel)
        img_bgr = cv2.imread(abs_path)
        if img_bgr is None:
            delete_upload_file(ref_rel)
            flash("Could not read the uploaded image.", "danger")
            return render_template("register_sign.html", sign_name=sign_name, description=description)

        h, w = img_bgr.shape[:2]
        detections = detect_qr_codes(img_bgr)

        if len(detections) == 0:
            delete_upload_file(ref_rel)
            flash(
                "No readable QR code was detected in this photograph. "
                "Please ensure the entire payment sign is clearly visible, well-lit, and in focus.",
                "danger",
            )
            return render_template("register_sign.html", sign_name=sign_name, description=description)

        if len(detections) > 1:
            # Draw numbered boxes on a preview copy so user can pick the right QR
            preview = img_bgr.copy()
            for i, det in enumerate(detections):
                x, y, bw, bh = det["bbox"]
                cv2.rectangle(preview, (x, y), (x + bw, y + bh), (20, 184, 166), 3)
                cv2.rectangle(preview, (x, max(0, y - 28)), (x + 110, y), (20, 184, 166), -1)
                cv2.putText(
                    preview,
                    f"QR #{i + 1}",
                    (x + 6, max(18, y - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (255, 255, 255),
                    2,
                )
            preview_name = f"preview_{uuid.uuid4().hex}.jpg"
            preview_rel = f"reference/{preview_name}"
            cv2.imwrite(resolve_upload_path(preview_rel), preview)

            pending = {
                "user_id": current_user.id,
                "sign_name": sign_name,
                "description": description,
                "ref_rel": ref_rel,
                "preview_rel": preview_rel,
                "width": int(w),
                "height": int(h),
                "detections": detections,
            }
            session["pending_registration"] = pending
            return render_template("select_qr.html", pending=pending)

        sign = _finalize_sign_registration(
            sign_name=sign_name,
            description=description,
            ref_rel=ref_rel,
            qr_det=detections[0],
            img_w=w,
            img_h=h,
        )
        flash(f'"{sign.sign_name}" successfully registered.', "success")
        return redirect(url_for("registration.sign_detail", sign_id=sign.id, registered=1))

    return render_template("register_sign.html", sign_name="", description="")


@registration_bp.route("/signs/<int:sign_id>")
@login_required
def sign_detail(sign_id: int):
    sign = RegisteredSign.query.filter_by(id=sign_id, user_id=current_user.id).first()
    if sign is None:
        abort(404)
    just_registered = request.args.get("registered") == "1"
    return render_template("sign_detail.html", sign=sign, just_registered=just_registered)


@registration_bp.route("/signs/<int:sign_id>/rename", methods=["POST"])
@login_required
def rename_sign(sign_id: int):
    sign = RegisteredSign.query.filter_by(id=sign_id, user_id=current_user.id).first()
    if sign is None:
        abort(404)
    new_name = (request.form.get("sign_name") or "").strip()
    new_desc = (request.form.get("description") or "").strip()
    if len(new_name) < 2:
        flash("Sign name must be at least 2 characters.", "danger")
    else:
        sign.sign_name = new_name
        sign.description = new_desc or None
        db.session.commit()
        flash("Sign details updated.", "success")
    return redirect(url_for("registration.sign_detail", sign_id=sign.id))


@registration_bp.route("/signs/<int:sign_id>/delete", methods=["POST"])
@login_required
def delete_sign(sign_id: int):
    sign = RegisteredSign.query.filter_by(id=sign_id, user_id=current_user.id).first()
    if sign is None:
        abort(404)

    # Retention policy: delete reference image and all associated scan images + records
    deletion_failed = not delete_upload_file(sign.reference_image_path)
    for scan in sign.scans:
        if not delete_upload_file(scan.current_image_path):
            deletion_failed = True
        if not delete_upload_file(scan.aligned_image_path):
            deletion_failed = True
        if not delete_upload_file(scan.difference_image_path):
            deletion_failed = True
        if not delete_upload_file(scan.annotated_image_path):
            deletion_failed = True

    name = sign.sign_name
    db.session.delete(sign)
    db.session.commit()
    if deletion_failed:
        flash(
            f'"{name}" and its database records were deleted, but one or more image files could not be removed.',
            "warning",
        )
    else:
        flash(f'"{name}" and its associated scan records have been deleted.', "info")
    return redirect(url_for("registration.my_signs"))
