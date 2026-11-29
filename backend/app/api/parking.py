
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query
)

from pydantic import BaseModel, field_validator

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database.connection import get_db
from backend.app.core.security import get_current_user

from backend.app.models.tables import ParkingSession
from backend.app.services.parking_service import (
    close_parking_session,
    open_parking_session,
    serialize_session,
)
from backend.app.services.plate_text import normalize_plate as canonical_plate


# ========================================
# 1. KHỞI TẠO ROUTER
# ========================================

router = APIRouter(
    prefix="/api/parking",
    tags=["Parking"],
    dependencies=[Depends(get_current_user)]
)


# ========================================
# 2. CHUẨN HÓA BIỂN SỐ
# ========================================

class PlateInput(BaseModel):
    plate_number: str

    @field_validator("plate_number")
    @classmethod
    def normalize_plate(cls, value):
        plate = canonical_plate(value)

        if not 5 <= len(plate) <= 12:
            raise ValueError(
                "Biển số phải có 5-12 ký tự chữ/số"
            )

        return plate


# ========================================
# 4. CHECK-IN: XE VÀO BÃI
# ========================================

@router.post("/check-in", status_code=201)
def check_in(
    data: PlateInput,
    db: Session = Depends(get_db)
):
    session = open_parking_session(db, data.plate_number)

    try:
        db.commit()
        db.refresh(session)

    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "Xe đang ở trong bãi hoặc "
                "dữ liệu check-in bị trùng"
            )
        ) from exc

    return {
        "message": "Check-in thành công",
        "session": serialize_session(session)
    }


# ========================================
# 5. CHECK-OUT: XE RA BÃI
# ========================================

@router.post("/check-out")
def check_out(
    data: PlateInput,
    db: Session = Depends(get_db)
):
    session = close_parking_session(db, data.plate_number)

    db.commit()
    db.refresh(session)

    return {
        "message": "Check-out thành công",
        "session": serialize_session(session)
    }


# ========================================
# 6. THỐNG KÊ BÃI XE
# ========================================

@router.get("/summary")
def get_parking_summary(
    db: Session = Depends(get_db)
):
    inside = db.scalar(
        select(func.count(ParkingSession.id))
        .where(
            ParkingSession.active_plate.is_not(None)
        )
    ) or 0

    total = db.scalar(
        select(func.count(ParkingSession.id))
    ) or 0

    completed = db.scalar(
        select(func.count(ParkingSession.id))
        .where(
            ParkingSession.check_out_at.is_not(None)
        )
    ) or 0

    return {
        "vehicles_inside": inside,
        "total_sessions": total,
        "completed_sessions": completed
    }


# ========================================
# 7. DANH SÁCH LƯỢT XE VÀO/RA
# ========================================

@router.get("/sessions")
def get_parking_sessions(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):
    statement = (
        select(ParkingSession)
        .order_by(ParkingSession.id.desc())
        .limit(limit)
    )

    records = db.scalars(statement).all()

    return [
        serialize_session(row)
        for row in records
    ]
