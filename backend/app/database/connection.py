
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Đường dẫn đến thư mục gốc project
ROOT = Path(__file__).resolve().parents[3]

# Đọc thông tin từ file .env
load_dotenv(ROOT / ".env")

# Kiểm tra cấu hình
required_keys = [
    "DB_USER",
    "DB_PASSWORD",
    "DB_NAME"
]

missing = [
    key for key in required_keys
    if not os.getenv(key)
]

if missing:
    raise RuntimeError(
        f"Thiếu cấu hình trong .env: {missing}"
    )

# Tạo URL kết nối MySQL
DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "3306")),
    database=os.getenv("DB_NAME"),
    query={"charset": "utf8mb4"}
)

# Khởi tạo kết nối
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False
)

# Base cho các model
class Base(DeclarativeBase):
    pass

# Cấp phiên kết nối cho FastAPI
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
