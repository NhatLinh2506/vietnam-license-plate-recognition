
import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import logging
from typing import Annotated, Literal
from uuid import uuid4

import cv2
import jwt

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.security import ALGORITHM, SECRET_KEY, get_current_user
from backend.app.database.connection import get_db
from backend.app.models.tables import RecognitionHistory, User, Vehicle
from backend.app.services.parking_service import close_parking_session, open_parking_session, serialize_session
from backend.app.services.plate_service import decode_image, recognize_plate
from backend.app.services.plate_text import normalize_plate
from backend.app.services.recognition_images import ROOT, recognition_image_path, save_recognition_image, validate_image_upload


router = APIRouter(
    prefix="/api/camera",
    tags=["Camera"],
    dependencies=[Depends(get_current_user)]
)

MAX_IMAGE_SIZE = 5 * 1024 * 1024
CONFIRMATION_AUDIENCE = "camera-parking-confirmation"
logger = logging.getLogger(__name__)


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


def read_camera_upload(file):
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

    return image_bytes


@router.post("/preview")
def preview_camera(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    operator: User = Depends(get_current_user),
):
    image_bytes = read_camera_upload(file)

    validate_image_upload(image_bytes, file.content_type)

    # Gọi YOLO + EasyOCR hiện có
    try:
        image = decode_image(image_bytes)
        result = recognize_plate(image_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        ) from exc

    plates = []
    seen = set()
    frame = {
        "aud": CONFIRMATION_AUDIENCE,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        "operator_id": operator.id,
        "frame_sha256": sha256(image_bytes).hexdigest(),
        "content_type": file.content_type,
    }

    for item in result.get("plates", []):
        number = normalize_plate(str(item.get("plate_number") or ""))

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

        confidence = float(item.get("confidence") or 0)
        token = jwt.encode({
            **frame, "jti": uuid4().hex, "plate_number": number, "confidence": confidence,
        }, SECRET_KEY, algorithm=ALGORITHM)
        plates.append({
            "plate_number": number,
            "confidence": confidence,
            "registered": vehicle_id is not None,
            "bounding_box": bbox,
            "plate_image": plate_image,
            "confirmation_token": token,
        })

    return {
        "success": True,
        "total_plates": result.get(
            "total_plates", 0
        ),
        "valid_plates": len(plates),
        "plates": plates
    }


@dataclass(frozen=True)
class CameraCapture:
    image: bytes
    content_type: str
    image_id: str
    plate: str
    confidence: float


def read_camera_capture(
    confirmation_token: Annotated[str, Form(max_length=2048)],
    file: UploadFile = File(...),
    operator: User = Depends(get_current_user),
):
    image_bytes = read_camera_upload(file)
    try:
        proof = jwt.decode(
            confirmation_token, SECRET_KEY, algorithms=[ALGORITHM], audience=CONFIRMATION_AUDIENCE,
            options={"require": ["exp", "jti", "operator_id", "frame_sha256", "content_type", "plate_number", "confidence"]},
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=400, detail="Lượt nhận diện hết hạn hoặc không hợp lệ. Quét lại biển số.") from exc

    if (
        proof["operator_id"] != operator.id
        or proof["content_type"] != file.content_type
        or proof["frame_sha256"] != sha256(image_bytes).hexdigest()
    ):
        raise HTTPException(status_code=400, detail="Ảnh không khớp với lượt nhận diện của tài khoản này.")

    return CameraCapture(image_bytes, file.content_type, proof["jti"], proof["plate_number"], proof["confidence"])


def persist_camera_capture(db, capture, direction=None):
    path = recognition_image_path(capture.content_type, capture.image_id)
    saved_path = None
    try:
        history_id = db.scalar(select(RecognitionHistory.id).where(RecognitionHistory.image_path == path.as_posix()))
        history = db.get(RecognitionHistory, history_id, with_for_update=bool(direction)) if history_id else None
        if history is not None:
            if direction is None:
                return {"history_id": history.id}
            if history.direction != "UNKNOWN":
                raise HTTPException(status_code=409, detail="Lượt nhận diện này đã được ghi nhận vào/ra.")

        if direction == "IN":
            session = open_parking_session(db, capture.plate)
            try:
                db.flush()
            except IntegrityError as exc:
                raise HTTPException(status_code=409, detail="Xe đang ở trong bãi hoặc lượt vào bị trùng.") from exc
        elif direction == "OUT":
            session = close_parking_session(db, capture.plate)
        else:
            session = None

        vehicle_id = session.vehicle_id if session is not None else db.scalar(
            select(Vehicle.id).where(Vehicle.plate_number == capture.plate)
        )
        if history is None:
            saved_path = save_recognition_image(
                capture.image, capture.content_type, root=ROOT, image_id=capture.image_id,
            )
            history = RecognitionHistory(
                vehicle_id=vehicle_id, plate_number=capture.plate, confidence=capture.confidence,
                image_path=saved_path.as_posix(), direction=direction or "UNKNOWN",
            )
            db.add(history)
        else:
            history.direction = direction
            history.vehicle_id = vehicle_id
        db.flush()
        result = {"history_id": history.id}
        if session is not None:
            result["session"] = serialize_session(session)
        db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except FileExistsError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Lượt nhận diện này đã được ghi nhận.") from exc
    except (OSError, SQLAlchemyError) as exc:
        db.rollback()
        if saved_path:
            try:
                (ROOT / saved_path).unlink(missing_ok=True)
            except OSError:
                logger.exception("Failed to clean up a camera frame after rollback")
        detail = "Không thể lưu lượt xe vào/ra." if direction else "Không thể lưu lịch sử nhận diện."
        raise HTTPException(status_code=500, detail=detail) from exc


@router.post("/log", status_code=201)
def log_camera(
    capture: Annotated[CameraCapture, Depends(read_camera_capture)],
    db: Session = Depends(get_db),
):
    return persist_camera_capture(db, capture)


@router.post("/confirm", status_code=201)
def confirm_camera(
    direction: Annotated[Literal["IN", "OUT"], Form()],
    capture: Annotated[CameraCapture, Depends(read_camera_capture)],
    db: Session = Depends(get_db),
):
    return persist_camera_capture(db, capture, direction)
