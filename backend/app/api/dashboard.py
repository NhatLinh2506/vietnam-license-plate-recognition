
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from backend.app.database.connection import get_db
from backend.app.models.tables import (
    Vehicle,
    RecognitionHistory
)


# ========================================
# 1. KHỞI TẠO DASHBOARD ROUTER
# ========================================

router = APIRouter(
    prefix="/api/dashboard",
    tags=["Dashboard"]
)


# ========================================
# 2. API THỐNG KÊ TỔNG QUAN
# ========================================

@router.get("/stats")
def get_dashboard_stats(
    db: Session = Depends(get_db)
):

    today = date.today()
    tomorrow = today + timedelta(days=1)

    today_start = datetime.combine(
        today, time.min
    )
    tomorrow_start = datetime.combine(
        tomorrow, time.min
    )

    # ------------------------------------
    # A. TỔNG SỐ XE ĐÃ ĐĂNG KÝ
    # ------------------------------------

    total_vehicles = db.scalar(
        select(func.count(Vehicle.id))
    ) or 0

    # ------------------------------------
    # B. TỔNG LƯỢT NHẬN DIỆN
    # ------------------------------------

    total_recognitions = db.scalar(
        select(func.count(RecognitionHistory.id))
    ) or 0

    # ------------------------------------
    # C. SỐ LƯỢT NHẬN DIỆN HÔM NAY
    # ------------------------------------

    today_recognitions = db.scalar(
        select(func.count(RecognitionHistory.id))
        .where(
            RecognitionHistory.recognized_at
            >= today_start,
            RecognitionHistory.recognized_at
            < tomorrow_start
        )
    ) or 0

    # ------------------------------------
    # D. KẾT QUẢ CẦN KIỂM TRA
    # ------------------------------------

    review_needed = db.scalar(
        select(func.count(RecognitionHistory.id))
        .where(
            or_(
                RecognitionHistory.confidence < 0.5,
                RecognitionHistory.plate_number
                .in_(["UNKNOWN", ""])
            )
        )
    ) or 0

    # ------------------------------------
    # E. THỐNG KÊ 7 NGÀY GẦN NHẤT
    # ------------------------------------

    start_day = today - timedelta(days=6)

    start_datetime = datetime.combine(
        start_day, time.min
    )

    day_expression = func.date(
        RecognitionHistory.recognized_at
    )

    statement = (
        select(
            day_expression.label("day"),
            func.count(RecognitionHistory.id)
        )
        .where(
            RecognitionHistory.recognized_at
            >= start_datetime
        )
        .group_by(day_expression)
        .order_by(day_expression)
    )

    rows = db.execute(statement).all()

    daily_counts = {
        str(day): int(count)
        for day, count in rows
    }

    by_day = []

    for i in range(7):
        current_day = start_day + timedelta(days=i)

        by_day.append({
            "date": current_day.isoformat(),
            "count": daily_counts.get(
                current_day.isoformat(), 0
            )
        })

    # ------------------------------------
    # F. 5 LẦN NHẬN DIỆN MỚI NHẤT
    # ------------------------------------

    recent_records = db.scalars(
        select(RecognitionHistory)
        .order_by(
            RecognitionHistory.id.desc()
        )
        .limit(5)
    ).all()

    recent = []

    for record in recent_records:
        recent.append({
            "id": record.id,
            "plate_number": record.plate_number,
            "confidence": record.confidence,
            "recognized_at": (
                record.recognized_at.isoformat()
                if record.recognized_at
                else None
            ),
            "linked_vehicle": (
                record.vehicle_id is not None
            )
        })

    # ------------------------------------
    # G. TRẢ KẾT QUẢ CHO REACT
    # ------------------------------------

    return {
        "total_vehicles": total_vehicles,
        "total_recognitions": total_recognitions,
        "today_recognitions": today_recognitions,
        "review_needed": review_needed,
        "by_day": by_day,
        "recent": recent
    }
