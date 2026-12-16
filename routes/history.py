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
    from datetime import datetime, timedelta

    user_signs = RegisteredSign.query.filter_by(user_id=current_user.id).all()
    period = request.args.get("period", "all")
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    # Scan timestamps are stored in UTC. Use half-open UTC ranges so the
    # selected end date is included for the entire day.
    now = datetime.utcnow()
    start_at = end_at = None
    if date_from or date_to:
        period = "custom"
        try:
            if date_from:
                start_at = datetime.strptime(date_from, "%Y-%m-%d")
            if date_to:
                end_at = datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
            if start_at and end_at and start_at >= end_at:
                date_error = "Start date must be on or before end date."
                start_at = end_at = None
                period = "all"
            else:
                date_error = None
        except ValueError:
            date_error = "Please enter valid dates."
            start_at = end_at = None
            period = "all"
    else:
        date_error = None
        if period == "today":
            start_at = datetime(now.year, now.month, now.day)
        elif period == "7d":
            start_at = datetime(now.year, now.month, now.day) - timedelta(days=6)
        elif period == "30d":
            start_at = datetime(now.year, now.month, now.day) - timedelta(days=29)
        else:
            period = "all"

    scans_query = ScanRecord.query.filter_by(user_id=current_user.id)
    if start_at:
        scans_query = scans_query.filter(ScanRecord.created_at >= start_at)
    if end_at:
        scans_query = scans_query.filter(ScanRecord.created_at < end_at)
    user_scans = scans_query.order_by(ScanRecord.created_at.desc()).all()

    total_scans = len(user_scans)
    matches = sum(1 for s in user_scans if s.result == "MATCH")
    tampering = sum(1 for s in user_scans if s.result == "POSSIBLE TAMPERING")
    retakes = sum(1 for s in user_scans if s.result == "RETAKE PHOTO")

    match_rate = round((matches / total_scans) * 100, 1) if total_scans > 0 else 0.0
    tamper_rate = round((tampering / total_scans) * 100, 1) if total_scans > 0 else 0.0
    retake_rate = round((retakes / total_scans) * 100, 1) if total_scans > 0 else 0.0

    # Per-sign breakdown uses the same filtered scan set as the summary cards.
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
        period=period,
        date_from=date_from,
        date_to=date_to,
        date_error=date_error,
    )
