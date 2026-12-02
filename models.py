from datetime import datetime, timezone
import json
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    """Business owner account."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    business_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(40), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    signs = db.relationship(
        "RegisteredSign",
        back_populates="owner",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )
    scans = db.relationship(
        "ScanRecord",
        back_populates="owner",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<User {self.id} {self.email}>"


class RegisteredSign(db.Model):
    """Genuine payment QR sign registered by a business owner."""

    __tablename__ = "registered_signs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sign_name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(300), nullable=True)
    reference_image_path = db.Column(db.String(255), nullable=False)
    reference_qr_content = db.Column(db.Text, nullable=False)
    reference_qr_hash = db.Column(db.String(64), nullable=False, index=True)
    qr_coordinates = db.Column(db.Text, nullable=False)  # JSON list of 4 [x, y] corners
    image_metadata = db.Column(db.Text, nullable=False)  # JSON width, height, bbox, etc.
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    owner = db.relationship("User", back_populates="signs")
    scans = db.relationship(
        "ScanRecord",
        back_populates="sign",
        cascade="all, delete-orphan",
        order_by="desc(ScanRecord.created_at)",
    )

    def get_qr_coordinates(self):
        return json.loads(self.qr_coordinates) if self.qr_coordinates else []

    def get_image_metadata(self):
        return json.loads(self.image_metadata) if self.image_metadata else {}

    @property
    def last_scan(self):
        return self.scans[0] if self.scans else None

    def __repr__(self) -> str:
        return f"<RegisteredSign {self.id} {self.sign_name}>"


class ScanRecord(db.Model):
    """Verification scan attempt and tamper analysis result."""

    __tablename__ = "scan_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sign_id = db.Column(
        db.Integer,
        db.ForeignKey("registered_signs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    current_image_path = db.Column(db.String(255), nullable=False)
    aligned_image_path = db.Column(db.String(255), nullable=True)
    difference_image_path = db.Column(db.String(255), nullable=True)
    annotated_image_path = db.Column(db.String(255), nullable=True)
    result = db.Column(
        db.String(32), nullable=False, index=True
    )  # MATCH | POSSIBLE TAMPERING | RETAKE PHOTO
    similarity_score = db.Column(db.Float, nullable=True)
    qr_match = db.Column(db.Boolean, nullable=True)
    alignment_quality = db.Column(db.Float, nullable=True)
    reasons = db.Column(db.Text, nullable=False, default="[]")  # JSON list of reason strings
    metrics_json = db.Column(db.Text, nullable=False, default="{}")  # JSON full metrics
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    owner = db.relationship("User", back_populates="scans")
    sign = db.relationship("RegisteredSign", back_populates="scans")

    def get_reasons(self):
        try:
            return json.loads(self.reasons) if self.reasons else []
        except (ValueError, TypeError):
            return [self.reasons] if self.reasons else []

    def get_metrics(self):
        try:
            return json.loads(self.metrics_json) if self.metrics_json else {}
        except (ValueError, TypeError):
            return {}

    def __repr__(self) -> str:
        return f"<ScanRecord {self.id} {self.result}>"
