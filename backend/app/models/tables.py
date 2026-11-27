
from datetime import datetime

from sqlalchemy import (
    String,
    Float,
    DateTime,
    ForeignKey,
    func
)

from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.connection import Base


# ======================================
# BẢNG 1: QUẢN LÝ TÀI KHOẢN
# ======================================

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True
    )

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(20),
        default="staff"
    )


# ======================================
# BẢNG 2: QUẢN LÝ PHƯƠNG TIỆN
# ======================================

class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True
    )

    plate_number: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        index=True,
        nullable=False
    )

    vehicle_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    owner_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )


# ======================================
# BẢNG 3: LỊCH SỬ NHẬN DIỆN
# ======================================

class RecognitionHistory(Base):
    __tablename__ = "recognition_history"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True
    )

    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "vehicles.id",
            ondelete="SET NULL"
        ),
        nullable=True
    )

    plate_number: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    confidence: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    image_path: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    direction: Mapped[str] = mapped_column(
        String(10),
        default="UNKNOWN"
    )

    recognized_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )

# ============================================
# BẢNG QUẢN LÝ LƯỢT XE VÀO/RA
# ============================================

from datetime import datetime
from sqlalchemy import String, DateTime, ForeignKey, Boolean, func
from sqlalchemy.orm import Mapped, mapped_column


class ParkingSession(Base):
    __tablename__ = "parking_sessions"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True
    )

    plate_number: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True
    )

    # Chỉ có giá trị khi xe đang ở trong bãi.
    # UNIQUE ngăn cùng biển số check-in trùng.
    # Khi xe ra, giá trị được chuyển về NULL.
    active_plate: Mapped[str | None] = mapped_column(
        String(20),
        unique=True,
        nullable=True
    )

    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "vehicles.id",
            ondelete="SET NULL"
        ),
        nullable=True
    )

    was_registered: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False
    )

    check_in_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    check_out_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )
