import os
import uuid
from PIL import Image
from flask import current_app
from werkzeug.utils import secure_filename


def allowed_file(filename: str) -> bool:
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


def validate_and_save_upload(file_storage, subfolder: str, prefix: str = "img") -> str:
    """
    Validate an uploaded image file (extension + actual image decoding via Pillow),
    generate a unique safe filename, save it under uploads/<subfolder>/,
    and return the relative path '<subfolder>/<filename>'.
    Raises ValueError on invalid file.
    """
    if not file_storage or not file_storage.filename:
        raise ValueError("No image file was provided.")

    if not allowed_file(file_storage.filename):
        raise ValueError("Unsupported file format. Please upload a PNG, JPG, JPEG, or WEBP image.")

    # Verify the file is a genuine readable image and not a spoofed extension
    try:
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream)
        img.verify()
        file_storage.stream.seek(0)
    except Exception:
        raise ValueError("The uploaded file is corrupted or not a valid image.")

    orig = secure_filename(file_storage.filename)
    ext = orig.rsplit(".", 1)[1].lower() if "." in orig else "jpg"
    unique_name = f"{prefix}_{uuid.uuid4().hex}.{ext}"

    target_dir = os.path.join(current_app.config["UPLOAD_FOLDER"], subfolder)
    os.makedirs(target_dir, exist_ok=True)
    abs_path = os.path.join(target_dir, unique_name)

    # Normalize EXIF orientation so camera photos from phones are upright
    try:
        from PIL import ImageOps
        pil_img = Image.open(file_storage.stream)
        pil_img = ImageOps.exif_transpose(pil_img)
        if pil_img.mode in ("RGBA", "P") and ext in ("jpg", "jpeg"):
            pil_img = pil_img.convert("RGB")
        pil_img.save(abs_path)
    except Exception:
        file_storage.stream.seek(0)
        file_storage.save(abs_path)

    return f"{subfolder}/{unique_name}"


def resolve_upload_path(rel_path: str) -> str:
    """
    Safely resolve a relative upload path (e.g. 'reference/abc.jpg') to an absolute path
    within UPLOAD_FOLDER, preventing path traversal.
    """
    if not rel_path:
        raise ValueError("Empty path.")
    upload_root = os.path.abspath(current_app.config["UPLOAD_FOLDER"])
    cleaned = rel_path.replace("\\", "/").lstrip("/")
    abs_target = os.path.abspath(os.path.join(upload_root, cleaned))
    if not (abs_target == upload_root or abs_target.startswith(upload_root + os.sep)):
        raise ValueError("Invalid file path.")
    return abs_target


def delete_upload_file(rel_path: str) -> bool:
    """Delete an uploaded file and report whether it was removed."""
    if not rel_path:
        return True
    try:
        abs_path = resolve_upload_path(rel_path)
        if not os.path.isfile(abs_path):
            return True
        os.remove(abs_path)
        return True
    except (OSError, ValueError):
        return False
