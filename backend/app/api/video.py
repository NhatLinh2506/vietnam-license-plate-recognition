
import math
import tempfile
from pathlib import Path

import cv2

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
from backend.app.services.plate_text import normalize_plate
from backend.app.services.recognition_images import MAX_IMAGE_PIXELS


# ======================================
# 1. CẤU HÌNH
# ======================================

router = APIRouter(
    prefix="/api/video",
    tags=["Video"],
    dependencies=[Depends(get_current_user)]
)

MAX_VIDEO_SIZE = 100 * 1024 * 1024
MAX_DURATION = 60
MAX_SAMPLES = 8


# ======================================
# 2. API NHẬN DIỆN VIDEO
# ======================================

@router.post("/recognize")
def recognize_video(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):

    # Kiểm tra định dạng file
    filename = (file.filename or "").lower()

    if (
        not filename.endswith(".mp4")
        or file.content_type not in (
            "video/mp4",
            "application/octet-stream"
        )
    ):
        raise HTTPException(
            status_code=415,
            detail="Chỉ hỗ trợ video MP4"
        )

    video_path = None
    capture = None

    try:
        # ==================================
        # 3. LƯU VIDEO TẠM THỜI
        # ==================================

        with tempfile.NamedTemporaryFile(
            suffix=".mp4",
            delete=False
        ) as temporary:

            video_path = Path(temporary.name)
            total_size = 0

            while True:
                chunk = file.file.read(1024 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_VIDEO_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Video không được vượt quá 100 MB"
                    )

                temporary.write(chunk)

        # ==================================
        # 4. ĐỌC VIDEO BẰNG OPENCV
        # ==================================

        capture = cv2.VideoCapture(
            str(video_path)
        )

        if not capture.isOpened():
            raise HTTPException(
                status_code=400,
                detail="Không thể mở video. Kiểm tra codec MP4."
            )

        fps = float(
            capture.get(cv2.CAP_PROP_FPS)
        )

        frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)

        if not (
            0 < fps <= 240
            and math.isfinite(frame_count)
            and frame_count >= 1
        ):
            raise HTTPException(
                status_code=400,
                detail="Không đọc được FPS hoặc số khung hình"
            )

        total_frames = int(frame_count)
        duration = total_frames / fps

        if duration > MAX_DURATION:
            raise HTTPException(
                status_code=400,
                detail="Video thử nghiệm tối đa 60 giây"
            )

        # ==================================
        # 5. LẤY MẪU KHUNG HÌNH
        # ==================================

        width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if width * height > MAX_IMAGE_PIXELS:
            raise HTTPException(status_code=413, detail="Kích thước khung hình video quá lớn.")

        sample_count = min(
            MAX_SAMPLES,
            max(1, math.ceil(duration / 5))
        )

        # Lấy khung hình phân bố đều trong video
        frame_indices = sorted(set(
            min(
                total_frames - 1,
                int(
                    (i + 0.5) *
                    total_frames / sample_count
                )
            )
            for i in range(sample_count)
        ))

        events_by_plate = {}
        processed_frames = 0

        # ==================================
        # 6. NHẬN DIỆN TỪNG KHUNG HÌNH
        # ==================================

        for frame_index in frame_indices:

            if not capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index):
                continue

            success, frame = capture.read()

            if not success or frame is None:
                continue

            if frame.shape[0] * frame.shape[1] > MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Kích thước khung hình video quá lớn.")

            # Mã hóa frame thành JPEG
            encoded, buffer = cv2.imencode(
                ".jpg",
                frame
            )

            if not encoded:
                continue

            # Tái sử dụng mô hình YOLO + OCR
            result = recognize_plate(
                buffer.tobytes()
            )
            processed_frames += 1

            timestamp = round(
                frame_index / fps, 2
            )

            for plate in result.get("plates", []):

                plate_number = normalize_plate(plate.get("plate_number") or "")

                # Bỏ qua OCR không đọc được
                if not plate_number:
                    continue

                confidence = float(
                    plate.get("confidence", 0)
                )

                event = {
                    "plate_number": plate_number,
                    "confidence": confidence,
                    "timestamp_seconds": timestamp,
                    "result_image": result.get(
                        "result_image"
                    )
                }

                # Chống trùng theo chuỗi biển số
                old = events_by_plate.get(
                    plate_number
                )

                if (
                    old is None
                    or confidence > old["confidence"]
                ):
                    events_by_plate[
                        plate_number
                    ] = event

        # ==================================
        # 7. TRẢ KẾT QUẢ
        # ==================================

        if processed_frames == 0:
            raise HTTPException(status_code=400, detail="Không đọc được khung hình nào từ video.")

        registered = set()
        if events_by_plate:
            registered = set(db.scalars(
                select(Vehicle.plate_number).where(Vehicle.plate_number.in_(events_by_plate))
            ).all())
        for event in events_by_plate.values():
            event["registered"] = event["plate_number"] in registered

        events = sorted(
            events_by_plate.values(),
            key=lambda item: item[
                "timestamp_seconds"
            ]
        )

        return {
            "success": True,
            "duration_seconds": round(duration, 2),
            "sampled_frames": processed_frames,
            "failed_frames": len(frame_indices) - processed_frames,
            "unique_plates": len(events),
            "events": events
        }

    finally:
        # Giải phóng video và file tạm
        if capture is not None:
            capture.release()

        if video_path is not None:
            video_path.unlink(
                missing_ok=True
            )
