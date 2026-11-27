
import re
from typing import Literal
from backend.app.core.security import require_admin
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status
)
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database.connection import get_db
from backend.app.models.tables import Vehicle


# ======================================
# 1. KHỞI TẠO ROUTER
# ======================================

router = APIRouter(
    prefix="/api/vehicles",
    tags=["Vehicles"]
)


# ======================================
# 2. KIỂM TRA DỮ LIỆU ĐẦU VÀO
# ======================================

class VehicleInput(BaseModel):
    plate_number: str = Field(
        min_length=1,
        max_length=30
    )

    vehicle_type: Literal[
        "car",
        "motorbike",
        "other"
    ]

    owner_name: str | None = Field(
        default=None,
        max_length=100
    )

    @field_validator("plate_number")
    @classmethod
    def normalize_plate(cls, value: str):
        # 51A-005.30 -> 51A00530
        normalized = re.sub(
            r"[^A-Z0-9]",
            "",
            value.upper()
        )

        if not 5 <= len(normalized) <= 12:
            raise ValueError(
                "Biển số phải có từ 5 đến 12 ký tự chữ/số"
            )

        return normalized

    @field_validator("owner_name")
    @classmethod
    def normalize_owner(cls, value):
        if value is None:
            return None

        return value.strip() or None


class VehicleOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plate_number: str
    vehicle_type: str
    owner_name: str | None


# ======================================
# 3. LẤY DANH SÁCH PHƯƠNG TIỆN
# ======================================

@router.get("/", response_model=list[VehicleOutput])
def get_vehicles(
    search: str = Query(default="", max_length=30),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):
    statement = select(Vehicle)

    # Cho phép tìm kiếm biển số
    keyword = re.sub(
        r"[^A-Z0-9]",
        "",
        search.upper()
    )

    if keyword:
        statement = statement.where(
            Vehicle.plate_number.contains(
                keyword,
                autoescape=True
            )
        )

    statement = (
        statement
        .order_by(Vehicle.id.desc())
        .limit(limit)
    )

    return db.scalars(statement).all()


# ======================================
# 4. ĐĂNG KÝ PHƯƠNG TIỆN
# ======================================

# Tạo phương tiện: chỉ Admin
@router.post(
    "/",
    response_model=VehicleOutput,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)]
)

def create_vehicle(
    data: VehicleInput,
    db: Session = Depends(get_db)
):
    vehicle = Vehicle(
        plate_number=data.plate_number,
        vehicle_type=data.vehicle_type,
        owner_name=data.owner_name
    )

    db.add(vehicle)

    try:
        db.commit()
        db.refresh(vehicle)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Biển số đã được đăng ký"
        ) from exc

    return vehicle


# ======================================
# 5. CẬP NHẬT PHƯƠNG TIỆN
# ======================================

# Sửa phương tiện: chỉ Admin
@router.put(
    "/{vehicle_id}",
    response_model=VehicleOutput,
    dependencies=[Depends(require_admin)]
)
def update_vehicle(
    vehicle_id: int,
    data: VehicleInput,
    db: Session = Depends(get_db)
):
    vehicle = db.get(Vehicle, vehicle_id)

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy phương tiện"
        )

    vehicle.plate_number = data.plate_number
    vehicle.vehicle_type = data.vehicle_type
    vehicle.owner_name = data.owner_name

    try:
        db.commit()
        db.refresh(vehicle)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Biển số đã thuộc phương tiện khác"
        ) from exc

    return vehicle


# ======================================
# 6. XÓA PHƯƠNG TIỆN
# ======================================

# Xóa phương tiện: chỉ Admin
@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)]
)

def delete_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db)
):
    vehicle = db.get(Vehicle, vehicle_id)

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy phương tiện"
        )

    try:
        db.delete(vehicle)
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Không thể xóa phương tiện"
        ) from exc

    return None
