from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError


ROOT = Path(__file__).resolve().parents[3]
UPLOAD_PATH = Path("data") / "uploads"
UPLOAD_DIR = ROOT / UPLOAD_PATH
MAX_IMAGE_PIXELS = 16_000_000


def validate_image_upload(content, content_type):
    """Read dimensions before OpenCV allocates the decoded frame."""
    try:
        with Image.open(BytesIO(content), formats=("JPEG", "PNG")) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Kích thước ảnh quá lớn.")
            actual_content_type = Image.MIME[image.format]
    except Image.DecompressionBombError as exc:
        raise HTTPException(status_code=413, detail="Kích thước ảnh quá lớn.") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="File không phải ảnh JPG hoặc PNG hợp lệ.") from exc

    if actual_content_type != content_type:
        raise HTTPException(status_code=415, detail="Định dạng ảnh không khớp với loại tệp được gửi.")


def recognition_image_path(content_type, image_id):
    extension = ".png" if content_type == "image/png" else ".jpg"
    return UPLOAD_PATH / f"{image_id}{extension}"


def save_recognition_image(content, content_type, *, root=ROOT, image_id=None):
    relative_path = recognition_image_path(content_type, image_id or uuid4().hex)
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("xb")
    try:
        with handle:
            handle.write(content)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return relative_path
