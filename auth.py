import re
from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from models import db, User

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to access your SignSentry dashboard."
login_manager.login_message_category = "warning"

auth_bp = Blueprint("auth", __name__)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (ValueError, TypeError):
        return None


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.overview"))

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        business_name = (request.form.get("business_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        phone = (request.form.get("phone") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""
        agree_terms = request.form.get("agree_terms")

        errors = []
        if len(full_name) < 2:
            errors.append("Full name is required (at least 2 characters).")
        if len(business_name) < 2:
            errors.append("Business name is required (at least 2 characters).")
        if not EMAIL_REGEX.match(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Password and confirmation do not match.")
        if not agree_terms:
            errors.append("You must agree to the Terms of Service and Privacy Policy.")

        if not errors and User.query.filter_by(email=email).first():
            errors.append("An account with that email address already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "signup.html",
                form_data={
                    "full_name": full_name,
                    "business_name": business_name,
                    "email": email,
                    "phone": phone,
                },
            )

        user = User(
            full_name=full_name,
            business_name=business_name,
            email=email,
            phone=phone or None,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        login_user(user)
        flash(f"Welcome to SignSentry, {user.full_name}! Your business account is ready.", "success")
        return redirect(url_for("dashboard.overview"))

    return render_template("signup.html", form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.overview"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        remember = bool(request.form.get("remember"))

        user = User.query.filter_by(email=email).first()
        if user is None or not user.check_password(password):
            flash("Invalid email address or password.", "danger")
            return render_template("login.html", email=email)

        login_user(user, remember=remember)
        next_page = request.args.get("next")
        # Accept local paths only; reject //host and backslash-based variants.
        if next_page and next_page.startswith("/") and not next_page.startswith("//") and "\\" not in next_page:
            return redirect(next_page)
        return redirect(url_for("dashboard.overview"))

    return render_template("login.html", email="")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        action = request.form.get("action")

        if action == "update_profile":
            full_name = (request.form.get("full_name") or "").strip()
            business_name = (request.form.get("business_name") or "").strip()
            phone = (request.form.get("phone") or "").strip()

            if len(full_name) < 2 or len(business_name) < 2:
                flash("Full name and business name must each be at least 2 characters.", "danger")
            else:
                current_user.full_name = full_name
                current_user.business_name = business_name
                current_user.phone = phone or None
                db.session.commit()
                flash("Business profile updated successfully.", "success")

        elif action == "change_password":
            current_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""

            if not current_user.check_password(current_pw):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 8:
                flash("New password must be at least 8 characters long.", "danger")
            elif new_pw != confirm_pw:
                flash("New password and confirmation do not match.", "danger")
            else:
                current_user.set_password(new_pw)
                db.session.commit()
                flash("Password changed successfully.", "success")

        return redirect(url_for("auth.settings"))

    return render_template("settings.html")
