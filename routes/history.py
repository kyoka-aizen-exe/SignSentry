from flask import Blueprint, render_template, request
from flask_login import login_required, current_user
from models import RegisteredSign, ScanRecord

history_bp = Blueprint("history", __name__)


@history_bp.route("/history")
@login_required
def scan_history():
    result_filter = request.args.get("result", "ALL")
    sign_filter = request.args.get("sign_id", type=int)

    query = ScanRecord.query.filter_by(user_id=current_user.id)
    if result_filter in ("MATCH", "POSSIBLE TAMPERING", "RETAKE PHOTO"):
        query = query.filter_by(result=result_filter)
    else:
        result_filter = "ALL"

    if sign_filter:
        query = query.filter_by(sign_id=sign_filter)

    scans = query.order_by(ScanRecord.created_at.desc()).all()
    signs = (
        RegisteredSign.query.filter_by(user_id=current_user.id)
        .order_by(RegisteredSign.sign_name.asc())
        .all()
    )

    return render_template(
        "history.html",
        scans=scans,
        signs=signs,
        result_filter=result_filter,
        sign_filter=sign_filter,
    )


@history_bp.route("/reports")
@login_required
def security_reports():
    user_signs = RegisteredSign.query.filter_by(user_id=current_user.id).all()
    user_scans = ScanRecord.query.filter_by(user_id=current_user.id).order_by(
        ScanRecord.created_at.desc()
    ).all()

    total_scans = len(user_scans)
    matches = sum(1 for s in user_scans if s.result == "MATCH")
    tampering = sum(1 for s in user_scans if s.result == "POSSIBLE TAMPERING")
    retakes = sum(1 for s in user_scans if s.result == "RETAKE PHOTO")

    match_rate = round((matches / total_scans) * 100, 1) if total_scans > 0 else 0.0
    tamper_rate = round((tampering / total_scans) * 100, 1) if total_scans > 0 else 0.0
    retake_rate = round((retakes / total_scans) * 100, 1) if total_scans > 0 else 0.0

    # Per-sign breakdown
    sign_stats = []
    for sign in user_signs:
        s_scans = [sc for sc in user_scans if sc.sign_id == sign.id]
        sign_stats.append(
            {
                "sign": sign,
                "total": len(s_scans),
                "matches": sum(1 for sc in s_scans if sc.result == "MATCH"),
                "tampering": sum(1 for sc in s_scans if sc.result == "POSSIBLE TAMPERING"),
                "retakes": sum(1 for sc in s_scans if sc.result == "RETAKE PHOTO"),
                "last_scan": s_scans[0] if s_scans else None,
            }
        )

    recent_alerts = [s for s in user_scans if s.result == "POSSIBLE TAMPERING"][:10]

    return render_template(
        "reports.html",
        total_signs=len(user_signs),
        total_scans=total_scans,
        matches=matches,
        tampering=tampering,
        retakes=retakes,
        match_rate=match_rate,
        tamper_rate=tamper_rate,
        retake_rate=retake_rate,
        sign_stats=sign_stats,
        recent_alerts=recent_alerts,
    )
