
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database.connection import Base, engine
from backend.app.models import tables


def init_database():
    print("Đang kết nối MySQL...")

    try:
        # Kiểm tra kết nối
        with engine.connect() as conn:
            db_name = conn.execute(
                text("SELECT DATABASE()")
            ).scalar_one()

            print(f"Đã kết nối database: {db_name}")

        # Tạo các bảng chưa tồn tại
        Base.metadata.create_all(bind=engine)

        print("\nCác bảng đã sẵn sàng:")

        for table_name in Base.metadata.tables:
            print(f"- {table_name}")

        print("\nHOÀN THÀNH!")

    except SQLAlchemyError as exc:
        print(f"Lỗi kết nối hoặc tạo bảng: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    init_database()
