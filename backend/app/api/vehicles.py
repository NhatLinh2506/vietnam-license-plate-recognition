
from typing import Annotated, Literal
from backend.app.core.security import require_admin
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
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
from backend.app.services.plate_text import normalize_plate as canonical_plate


# ======================================
# 1. KHỞI TẠO ROUTER
# ======================================

router = APIRouter(
    prefix="/api/vehicles",
    tags=["Vehicles"]
)

VehicleId = Annotated[int, Path(description="Dùng trường id kiểu số từ GET /api/vehicles/.")]
VEHICLE_ADMIN_ERRORS = {
    401: {"description": "Thiếu JWT hoặc JWT hết hạn/không hợp lệ."},
    403: {"description": "Thao tác yêu cầu tài khoản Admin."},
    404: {"description": "Không tìm thấy phương tiện theo id."},
}


# ======================================
# 2. KIỂM TRA DỮ LIỆU ĐẦU VÀO
# ======================================

class VehicleInput(BaseModel):
    model_config = ConfigDict(json_schema_extra={
        "examples": [{"plate_number": "51A-123.45", "vehicle_type": "car", "owner_name": None}],
    })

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
        normalized = canonical_plate(value)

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
    keyword = canonical_plate(search)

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
    dependencies=[Depends(require_admin)],
    description="Cần JWT của Admin. Gửi plate_number và vehicle_type trong JSON. owner_name là tùy chọn.",
    responses={**VEHICLE_ADMIN_ERRORS, 409: {"description": "Biển số đã thuộc phương tiện khác."}},
)
def update_vehicle(
    vehicle_id: VehicleId,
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
    dependencies=[Depends(require_admin)],
    description="Cần JWT của Admin. Khi xóa thành công, API trả 204 với body rỗng.",
    responses=VEHICLE_ADMIN_ERRORS,
)

def delete_vehicle(
    vehicle_id: VehicleId,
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
