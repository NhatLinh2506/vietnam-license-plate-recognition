
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)
from fastapi.security import OAuth2PasswordRequestForm

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database.connection import get_db
from backend.app.models.tables import User

from backend.app.core.security import (
    get_current_user,
    require_admin,
    hash_password,
    verify_password,
    create_access_token,
    dummy_password_hash,
    ACCESS_TOKEN_EXPIRE_MINUTES
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)


# ======================================
# 1. ĐĂNG NHẬP
# ======================================

@router.post("/login")
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    user = db.scalar(
        select(User).where(
            User.username == form.username
        )
    )

    valid_password = verify_password(
        form.password, user.password_hash if user is not None else dummy_password_hash()
    )
    if user is None or not valid_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sai tên đăng nhập hoặc mật khẩu",
            headers={
                "WWW-Authenticate": "Bearer"
            }
        )

    token = create_access_token(user.id)

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": (
            ACCESS_TOKEN_EXPIRE_MINUTES * 60
        ),
        "username": user.username,
        "role": user.role
    }


# ======================================
# 2. XEM THÔNG TIN ĐĂNG NHẬP
# ======================================

@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user)
):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "role": current_user.role
    }


# ======================================
# 3. ADMIN TẠO TÀI KHOẢN NHÂN VIÊN
# ======================================

class StaffCreate(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=50,
        pattern=r"^[A-Za-z0-9_.-]+$"
    )

    password: str = Field(
        min_length=12,
        max_length=128
    )


@router.post(
    "/users",
    status_code=status.HTTP_201_CREATED
)
def create_staff(
    data: StaffCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):

    new_user = User(
        username=data.username,
        password_hash=hash_password(data.password),
        role="staff"
    )

    db.add(new_user)

    try:
        db.commit()
        db.refresh(new_user)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Tên đăng nhập đã tồn tại"
        ) from exc

    return {
        "id": new_user.id,
        "username": new_user.username,
        "role": new_user.role
    }


# ======================================
# 4. ADMIN XEM DANH SÁCH TÀI KHOẢN
# ======================================

@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):

    users = db.scalars(
        select(User).order_by(User.id)
    ).all()

    return [
        {
            "id": user.id,
            "username": user.username,
            "role": user.role
        }
        for user in users
    ]
