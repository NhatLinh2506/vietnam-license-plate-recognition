
import re
from backend.app.api.parking import router as parking_router
from backend.app.api.auth import router as auth_router
from backend.app.api.dashboard import router as dashboard_router
from datetime import date, datetime, time
from fastapi.responses import FileResponse
from pathlib import Path
from uuid import uuid4
from backend.app.api.vehicles import router as vehicles_router
from backend.app.api.video import router as video_router
from backend.app.api.camera import router as camera_router
from fastapi import (
    FastAPI,
    UploadFile,
    File,
    Depends,
    HTTPException,
    Query
)
from backend.app.core.security import (
    get_current_user,
    require_admin
)
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

# Kết nối MySQL
from backend.app.database.connection import get_db

# Model bảng lịch sử
from backend.app.models.tables import (
    RecognitionHistory,
    Vehicle
)

# AI nhận diện biển số
from backend.app.services.plate_service import recognize_plate


# ======================================
# 1. KHỞI TẠO FASTAPI
# ======================================

app = FastAPI(
    title="Vietnamese License Plate Recognition API",
    version="1.1.0",
    description="Hệ thống nhận diện biển số xe bằng AI"
)
app.include_router(camera_router)
app.include_router(parking_router)
app.include_router(video_router)
app.include_router(auth_router)
app.include_router(
    vehicles_router,
    dependencies=[Depends(get_current_user)]
)

app.include_router(
    dashboard_router,
    dependencies=[Depends(get_current_user)]
)
# Cho phép React kết nối đến Backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ======================================
# 2. THƯ MỤC LƯU ẢNH
# ======================================

ROOT = Path(__file__).resolve().parents[2]

UPLOAD_DIR = ROOT / "data" / "uploads"


# ======================================
# 3. API KIỂM TRA SERVER
# ======================================

@app.get("/")
def home():
    return {
        "message": "License Plate Recognition API"
    }


@app.get("/api/health")
def health():
    return {
        "status": "ok"
    }


# ======================================
# 4. API NHẬN DIỆN VÀ LƯU MYSQL
# ======================================

@app.post(
    "/api/recognize",
    dependencies=[Depends(get_current_user)]
)
def recognize(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):

    # Kiểm tra định dạng
    if file.content_type not in [
        "image/jpeg",
        "image/png"
    ]:
        raise HTTPException(
            status_code=415,
            detail="Chỉ hỗ trợ ảnh JPG hoặc PNG"
        )

    # Giới hạn file 10MB
    max_size = 10 * 1024 * 1024

    image_bytes = file.file.read(max_size + 1)

    if len(image_bytes) > max_size:
        raise HTTPException(
            status_code=413,
            detail="Ảnh không được vượt quá 10MB"
        )

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="File ảnh trống"
        )

    # ==================================
    # BƯỚC A: NHẬN DIỆN BẰNG AI
    # ==================================

    try:
        result = recognize_plate(image_bytes)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        ) from exc

    # ==================================
    # BƯỚC B: LƯU LỊCH SỬ
    # ==================================

    plates = result["plates"]

    # Không phát hiện biển số thì không lưu
    if not plates:
        return result

    # Tạo thư mục lưu ảnh nếu chưa có
    try:
        UPLOAD_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        # Tên file ngẫu nhiên để tránh trùng
        extension = (
            ".png"
            if file.content_type == "image/png"
            else ".jpg"
        )

        filename = f"{uuid4().hex}{extension}"

        relative_path = (
            Path("data") / "uploads" / filename
        )

        full_path = ROOT / relative_path

        # Lưu ảnh gốc vào máy
        full_path.write_bytes(image_bytes)

    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Không thể lưu ảnh lên máy"
        ) from exc

    # ==================================
    # BƯỚC C: GHI DỮ LIỆU MYSQL
    # ==================================

    try:
        
        for plate in plates:

            plate_number = (
                plate.get("plate_number") or ""
            ).upper()

            # Tìm biển số trong danh sách đã đăng ký
            vehicle = None

            if plate_number:
                vehicle = db.scalar(
                    select(Vehicle).where(
                        Vehicle.plate_number == plate_number
                    )
                )

            # Gửi trạng thái về Frontend
            plate["registered"] = vehicle is not None

            # Lưu lịch sử nhận diện
            history = RecognitionHistory(
                vehicle_id=(
                    vehicle.id if vehicle else None
                ),
                plate_number=(
                    plate_number or "UNKNOWN"
                ),
                confidence=plate["confidence"],
                image_path=relative_path.as_posix(),
                direction="UNKNOWN"
            )

            db.add(history)


        # Lưu toàn bộ bản ghi xuống MySQL
        db.commit()

        print("Đã lưu lịch sử vào MySQL!")

    except SQLAlchemyError as exc:

        db.rollback()

        # Xóa ảnh nếu ghi database thất bại
        full_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Không thể lưu lịch sử vào MySQL"
        ) from exc

    # Trả kết quả cho React
    return result


# ======================================
# 5. API XEM LỊCH SỬ NHẬN DIỆN
# ======================================


# ======================================
# API LẤY LỊCH SỬ NHẬN DIỆN
# ======================================

@app.get(
    "/api/history",
    dependencies=[Depends(get_current_user)]
)
def get_history(
    search: str = Query(default="", max_length=30),
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db)
):
    # Kiểm tra khoảng ngày
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="Ngày bắt đầu không được lớn hơn ngày kết thúc"
        )

    statement = select(RecognitionHistory)

    # Tìm biển số: 51A-005.30 -> 51A00530
    keyword = re.sub(
        r"[^A-Z0-9]",
        "",
        search.upper()
    )

    if keyword:
        statement = statement.where(
            RecognitionHistory.plate_number.contains(
                keyword,
                autoescape=True
            )
        )

    # Lọc từ ngày
    if start_date:
        statement = statement.where(
            RecognitionHistory.recognized_at >=
            datetime.combine(start_date, time.min)
        )

    # Lọc đến hết ngày
    if end_date:
        statement = statement.where(
            RecognitionHistory.recognized_at <=
            datetime.combine(end_date, time.max)
        )

    # Lấy các bản ghi mới nhất
    statement = (
        statement
        .order_by(RecognitionHistory.id.desc())
        .limit(limit)
    )

    records = db.scalars(statement).all()

    return [
        {
            "id": row.id,
            "plate_number": row.plate_number,
            "confidence": row.confidence,
            "direction": row.direction,
            "recognized_at": (
                row.recognized_at.isoformat()
                if row.recognized_at
                else None
            ),
            "image_url": (
                f"/api/history/{row.id}/image"
                if row.image_path
                else None
            )
        }
        for row in records
    ]


# ======================================
# API XEM LẠI ẢNH PHƯƠNG TIỆN
# ======================================

@app.get(
    "/api/history/{history_id}/image",
    dependencies=[Depends(get_current_user)]
)
def get_history_image(
    history_id: int,
    db: Session = Depends(get_db)
):
    record = db.get(
        RecognitionHistory,
        history_id
    )

    if record is None or not record.image_path:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy ảnh"
        )

    # Chỉ cho phép lấy ảnh trong data/uploads
    upload_root = UPLOAD_DIR.resolve()

    image_path = (
        ROOT / record.image_path
    ).resolve()

    if not image_path.is_relative_to(upload_root):
        raise HTTPException(
            status_code=403,
            detail="Đường dẫn ảnh không hợp lệ"
        )

    if not image_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="File ảnh không còn tồn tại"
        )

    media_type = (
        "image/png"
        if image_path.suffix.lower() == ".png"
        else "image/jpeg"
    )

    return FileResponse(
        path=str(image_path),
        media_type=media_type
    )
