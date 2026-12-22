import os
from flask import Flask, render_template, jsonify, request
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from models import db
from auth import login_manager, auth_bp
from routes.dashboard import dashboard_bp
from routes.registration import registration_bp
from routes.verification import verification_bp
from routes.history import history_bp

csrf = CSRFProtect()


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)
    if app.config.get("ENVIRONMENT") == "production" and not os.environ.get("SIGNSENTRY_SECRET_KEY"):
        raise RuntimeError("SIGNSENTRY_SECRET_KEY must be set when SIGNSENTRY_ENV=production.")
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.config["PREFERRED_URL_SCHEME"] = "https" if app.config.get("SESSION_COOKIE_SECURE") else "http"

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    # Ensure required directories exist
    os.makedirs(os.path.join(app.root_path, "instance"), exist_ok=True)
    for folder in (
        app.config["UPLOAD_FOLDER"],
        app.config["REFERENCE_FOLDER"],
        app.config["SCANS_FOLDER"],
        app.config["RESULTS_FOLDER"],
    ):
        os.makedirs(folder, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(registration_bp)
    app.register_blueprint(verification_bp)
    app.register_blueprint(history_bp)

    @app.get("/health")
    def health():
        """Small unauthenticated endpoint for checking local/LAN connectivity."""
        return jsonify({"status": "ok", "app": "SignSentry"})

    @app.errorhandler(413)
    def file_too_large(_err):
        message = "The uploaded image exceeds the 10 MB maximum file size limit."
        # The verification page expects JSON from fetch(), not an HTML error page.
        if request.path == "/api/verify":
            return jsonify({"error": message}), 413
        return (
            render_template(
                "error.html",
                code=413,
                title="File Too Large",
                message=message,
            ),
            413,
        )

    @app.errorhandler(403)
    def forbidden(_err):
        return (
            render_template(
                "error.html",
                code=403,
                title="Access Denied",
                message="You do not have permission to access this resource.",
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(_err):
        return (
            render_template(
                "error.html",
                code=404,
                title="Not Found",
                message="The requested page or record could not be found.",
            ),
            404,
        )

    with app.app_context():
        db.create_all()

    return app


if __name__ == "__main__":
    application = create_app()
    host = os.environ.get("SIGNSENTRY_HOST", "127.0.0.1")
    port = int(os.environ.get("SIGNSENTRY_PORT", "5000"))
    debug = os.environ.get("SIGNSENTRY_DEBUG", "0").strip().lower() in {"1", "true", "yes"}
    # Keep the interactive debugger off by default, especially when LAN access is enabled.
    application.run(host=host, port=port, debug=debug, use_reloader=False)
