import os
import secrets
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load .env file if present (for local Supabase DATABASE_URL / secrets)
_env_path = os.path.join(BASE_DIR, ".env")
if os.path.isfile(_env_path):
    with open(_env_path, encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))


def _get_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        return f"sqlite:///{os.path.join(BASE_DIR, 'instance', 'signsentry.db')}"
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    """Base configuration for SignSentry."""

    SECRET_KEY = os.environ.get("SIGNSENTRY_SECRET_KEY") or secrets.token_hex(32)
    ENVIRONMENT = os.environ.get("SIGNSENTRY_ENV", "development").strip().lower()
    SQLALCHEMY_DATABASE_URI = _get_database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # File upload settings
    UPLOAD_FOLDER = os.environ.get("SIGNSENTRY_UPLOAD_FOLDER") or os.path.join(BASE_DIR, "uploads")
    UPLOAD_FOLDER = os.path.abspath(UPLOAD_FOLDER)
    REFERENCE_FOLDER = os.path.join(UPLOAD_FOLDER, "reference")
    SCANS_FOLDER = os.path.join(UPLOAD_FOLDER, "scans")
    RESULTS_FOLDER = os.path.join(UPLOAD_FOLDER, "results")
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB max upload size
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Security & session settings
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SIGNSENTRY_SESSION_SECURE", "0").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600


class TestConfig(Config):
    """Configuration for automated testing."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
