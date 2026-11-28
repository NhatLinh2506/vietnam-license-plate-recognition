
import base64
import re

import cv2
import numpy as np

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import get_current_user
from backend.app.database.connection import get_db
from backend.app.models.tables import Vehicle
from backend.app.services.plate_service import recognize_plate


router = APIRouter(
    prefix="/api/camera",
    tags=["Camera"],
    dependencies=[Depends(get_current_user)]
)

MAX_IMAGE_SIZE = 5 * 1024 * 1024


def crop_plate_image(image, bounding_box):
    """Cắt ảnh biển số từ tọa độ YOLO."""

    if (
        not isinstance(bounding_box, (list, tuple))
        or len(bounding_box) != 4
    ):
        return None

    try:
        x1, y1, x2, y2 = map(int, bounding_box)
    except (ValueError, TypeError, OverflowError):
        return None

    height, width = image.shape[:2]

    # Mở rộng vùng cắt một chút
    margin_x = max(4, int((x2 - x1) * 0.05))
    margin_y = max(4, int((y2 - y1) * 0.05))

    x1 = max(0, x1 - margin_x)
    y1 = max(0, y1 - margin_y)
    x2 = min(width, x2 + margin_x)
    y2 = min(height, y2 + margin_y)

    if x2 <= x1 or y2 <= y1:
        return None

    crop = image[y1:y2, x1:x2]

    if crop.size == 0:
        return None

    success, buffer = cv2.imencode(
        ".jpg",
        crop,
        [cv2.IMWRITE_JPEG_QUALITY, 85]
    )

    if not success:
        return None

    encoded = base64.b64encode(
        buffer.tobytes()
    ).decode("ascii")

    return f"data:image/jpeg;base64,{encoded}"


@router.post("/preview")
def preview_camera(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    if file.content_type not in (
        "image/jpeg",
        "image/png"
    ):
        raise HTTPException(
            status_code=415,
            detail="Chỉ hỗ trợ JPG hoặc PNG"
        )

    image_bytes = file.file.read(
        MAX_IMAGE_SIZE + 1
    )

    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Ảnh vượt quá 5 MB"
        )

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Ảnh không hợp lệ"
        )

    # Đọc ảnh gốc bằng OpenCV
    image = cv2.imdecode(
        np.frombuffer(
            image_bytes,
            dtype=np.uint8
        ),
        cv2.IMREAD_COLOR
    )

    if image is None:
        raise HTTPException(
            status_code=400,
            detail="Không thể đọc ảnh"
        )

    if image.shape[0] * image.shape[1] > 16000000:
        raise HTTPException(
            status_code=413,
            detail="Kích thước ảnh quá lớn"
        )

    # Gọi YOLO + EasyOCR hiện có
    try:
        result = recognize_plate(image_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        ) from exc

    plates = []
    seen = set()

    for item in result.get("plates", []):
        number = re.sub(
            r"[^A-Z0-9]",
            "",
            str(
                item.get("plate_number") or ""
            ).upper()
        )

        if not 5 <= len(number) <= 12:
            continue

        if number in seen:
            continue

        seen.add(number)

        vehicle_id = db.scalar(
            select(Vehicle.id).where(
                Vehicle.plate_number == number
            )
        )

        # Tọa độ bbox phải do plate_service trả về
        bbox = item.get("bounding_box")

        plate_image = crop_plate_image(
            image,
            bbox
        )

        plates.append({
            "plate_number": number,
            "confidence": float(
                item.get("confidence") or 0
            ),
            "registered": vehicle_id is not None,
            "bounding_box": bbox,
            "plate_image": plate_image
        })

    return {
        "success": True,
        "total_plates": result.get(
            "total_plates", 0
        ),
        "valid_plates": len(plates),
        "plates": plates
    }
