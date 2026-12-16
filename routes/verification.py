import json
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    current_app,
    jsonify,
    abort,
)
from flask_login import login_required, current_user

from models import db, RegisteredSign, ScanRecord
from utils import validate_and_save_upload, resolve_upload_path, delete_upload_file
from computer_vision.pipeline import run_verification_pipeline

verification_bp = Blueprint("verification", __name__)


@verification_bp.route("/scan")
@verification_bp.route("/scan/<int:sign_id>")
@login_required
def scan_page(sign_id: int | None = None):
    signs = (
        RegisteredSign.query.filter_by(user_id=current_user.id)
        .order_by(RegisteredSign.created_at.desc())
        .all()
    )
    selected_sign_id = sign_id
    if selected_sign_id is not None:
        owned = RegisteredSign.query.filter_by(id=selected_sign_id, user_id=current_user.id).first()
        if owned is None:
            abort(404)
    elif signs:
        selected_sign_id = signs[0].id

    return render_template("scan.html", signs=signs, selected_sign_id=selected_sign_id)


def _execute_scan(sign: RegisteredSign, image_file) -> ScanRecord:
    cur_rel = validate_and_save_upload(image_file, "scans", prefix=f"u{current_user.id}_s{sign.id}")
    ref_abs = resolve_upload_path(sign.reference_image_path)
    cur_abs = resolve_upload_path(cur_rel)

    try:
        res = run_verification_pipeline(
            ref_image_abs=ref_abs,
            cur_image_abs=cur_abs,
            ref_qr_content=sign.reference_qr_content,
            ref_qr_hash=sign.reference_qr_hash,
            ref_qr_corners=sign.get_qr_coordinates(),
            results_dir_abs=current_app.config["RESULTS_FOLDER"],
        )
    except Exception:
        delete_upload_file(cur_rel)
        raise

    record = ScanRecord(
        user_id=current_user.id,
        sign_id=sign.id,
        current_image_path=cur_rel,
        aligned_image_path=res["aligned_rel"],
        difference_image_path=res["diff_rel"],
        annotated_image_path=res["annotated_rel"],
        result=res["result"],
        similarity_score=res["similarity_score"],
        qr_match=res["qr_match"],
        alignment_quality=res["alignment_quality"],
        reasons=json.dumps(res["reasons"]),
        metrics_json=json.dumps(res["metrics"]),
    )
    try:
        db.session.add(record)
        db.session.commit()
    except Exception:
        db.session.rollback()
        delete_upload_file(cur_rel)
        delete_upload_file(res["aligned_rel"])
        delete_upload_file(res["diff_rel"])
        delete_upload_file(res["annotated_rel"])
        raise
    return record


@verification_bp.route("/api/verify", methods=["POST"])
@login_required
def api_verify():
    sign_id = request.form.get("sign_id", type=int)
    if not sign_id:
        return jsonify({"error": "Please select a registered sign."}), 400

    sign = RegisteredSign.query.filter_by(id=sign_id, user_id=current_user.id).first()
    if sign is None:
        return jsonify({"error": "Registered sign not found or access denied."}), 404

    image_file = request.files.get("image")
    try:
        record = _execute_scan(sign, image_file)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        current_app.logger.exception("Verification pipeline error")
        return jsonify({"error": "An internal error occurred while processing the photograph."}), 500

    return jsonify(
        {
            "scan_id": record.id,
            "result": record.result,
            "redirect_url": url_for("verification.scan_result", scan_id=record.id),
        }
    )


@verification_bp.route("/scan/submit", methods=["POST"])
@login_required
def submit_scan():
    sign_id = request.form.get("sign_id", type=int)
    sign = RegisteredSign.query.filter_by(id=sign_id, user_id=current_user.id).first() if sign_id else None
    if sign is None:
        flash("Please select a valid registered sign.", "danger")
        return redirect(url_for("verification.scan_page"))

    image_file = request.files.get("image")
    try:
        record = _execute_scan(sign, image_file)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("verification.scan_page", sign_id=sign.id))
    except Exception:
        current_app.logger.exception("Verification pipeline error")
        flash("An internal error occurred while processing the photograph.", "danger")
        return redirect(url_for("verification.scan_page", sign_id=sign.id))

    return redirect(url_for("verification.scan_result", scan_id=record.id))


@verification_bp.route("/scans/<int:scan_id>")
@login_required
def scan_result(scan_id: int):
    record = ScanRecord.query.filter_by(id=scan_id, user_id=current_user.id).first()
    if record is None:
        abort(404)
    return render_template(
        "result.html",
        scan=record,
        sign=record.sign,
        reasons=record.get_reasons(),
        metrics=record.get_metrics(),
    )
