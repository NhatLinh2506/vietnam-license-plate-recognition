
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import jwt
from jwt.exceptions import InvalidTokenError
from dotenv import load_dotenv
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from backend.app.database.connection import get_db
from backend.app.models.tables import User


# ======================================
# 1. CẤU HÌNH BẢO MẬT
# ======================================

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")

SECRET_KEY = os.getenv("JWT_SECRET_KEY")

if not SECRET_KEY or len(SECRET_KEY) < 32:
    raise RuntimeError(
        "Thiếu JWT_SECRET_KEY hợp lệ trong file .env"
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

password_hash = PasswordHash.recommended()

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login"
)


# ======================================
# 2. BĂM VÀ KIỂM TRA MẬT KHẨU
# ======================================

def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    try:
        return password_hash.verify(plain_password, hashed_password)
    except (UnknownHashError, HashVerificationError):
        return False


@lru_cache(maxsize=1)
def dummy_password_hash():
    return hash_password(os.urandom(32).hex())


# ======================================
# 3. TẠO JWT
# ======================================

def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        )
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


# ======================================
# 4. KIỂM TRA NGƯỜI ĐANG ĐĂNG NHẬP
# ======================================

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:

    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token không hợp lệ hoặc đã hết hạn",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={
                "require": ["sub", "exp"]
            }
        )

        user_id = int(payload["sub"])

    except (InvalidTokenError, ValueError, TypeError):
        raise credentials_error

    user = db.get(User, user_id)

    if user is None:
        raise credentials_error

    return user


# ======================================
# 5. PHÂN QUYỀN ADMIN
# ======================================

def require_admin(
    user: User = Depends(get_current_user)
) -> User:

    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Chỉ Admin mới có quyền thực hiện"
        )

    return user
