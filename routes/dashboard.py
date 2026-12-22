import os
from flask import Blueprint, render_template, redirect, url_for, send_file, abort
from flask_login import login_required, current_user
from models import RegisteredSign, ScanRecord
from utils import resolve_upload_path

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.overview"))
    return redirect(url_for("auth.login"))


@dashboard_bp.route("/dashboard")
@login_required
def overview():
    total_signs = RegisteredSign.query.filter_by(user_id=current_user.id).count()
    user_scans = ScanRecord.query.filter_by(user_id=current_user.id)

    total_scans = user_scans.count()
    successful_matches = user_scans.filter_by(result="MATCH").count()
    tampering_alerts = user_scans.filter_by(result="POSSIBLE TAMPERING").count()
    retake_count = user_scans.filter_by(result="RETAKE PHOTO").count()

    recent_scans = (
        user_scans.order_by(ScanRecord.created_at.desc()).limit(8).all()
    )

    return render_template(
        "dashboard.html",
        total_signs=total_signs,
        total_scans=total_scans,
        successful_matches=successful_matches,
        tampering_alerts=tampering_alerts,
        retake_count=retake_count,
        recent_scans=recent_scans,
    )


@dashboard_bp.route("/media/<path:rel_path>")
@login_required
def protected_media(rel_path: str):
    """
    Serve uploaded images ONLY to the authenticated owner who owns the
    associated RegisteredSign or ScanRecord. Prevents unauthorized access
    and path traversal.
    """
    cleaned = rel_path.replace("\\", "/").lstrip("/")

    # Check ownership in RegisteredSign or ScanRecord
    owns_sign = RegisteredSign.query.filter_by(
        user_id=current_user.id, reference_image_path=cleaned
    ).first()

    owns_scan = None
    if not owns_sign:
        owns_scan = ScanRecord.query.filter(
            ScanRecord.user_id == current_user.id,
            (
                (ScanRecord.current_image_path == cleaned)
                | (ScanRecord.aligned_image_path == cleaned)
                | (ScanRecord.difference_image_path == cleaned)
                | (ScanRecord.annotated_image_path == cleaned)
            ),
        ).first()

    # Also allow temporary pending registration preview stored in session
    from flask import session
    pending = session.get("pending_registration")
    owns_pending = bool(
        pending
        and pending.get("user_id") == current_user.id
        and cleaned in (pending.get("ref_rel"), pending.get("preview_rel"))
    )

    if not (owns_sign or owns_scan or owns_pending):
        abort(403)

    try:
        abs_path = resolve_upload_path(cleaned)
    except ValueError:
        abort(404)

    if not os.path.isfile(abs_path):
        abort(404)

    response = send_file(abs_path)
    response.headers["Cache-Control"] = "private, no-store, max-age=0"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
