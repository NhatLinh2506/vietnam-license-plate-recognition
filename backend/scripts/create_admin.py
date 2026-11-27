
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.database.connection import SessionLocal
from backend.app.models.tables import User
from backend.app.core.security import hash_password


def main():
    print("=== TẠO TÀI KHOẢN ADMIN ===")

    username = input("Tên đăng nhập: ").strip()

    if len(username) < 3:
        print("Tên đăng nhập quá ngắn.")
        return

    password = getpass("Mật khẩu: ")
    confirm = getpass("Nhập lại mật khẩu: ")

    if len(password) < 12:
        print("Mật khẩu phải có ít nhất 12 ký tự.")
        return

    if password != confirm:
        print("Hai mật khẩu không khớp.")
        return

    with SessionLocal() as db:
        existing = db.scalar(
            select(User).where(
                User.username == username
            )
        )

        if existing:
            print("Tên đăng nhập đã tồn tại.")
            return

        admin = User(
            username=username,
            password_hash=hash_password(password),
            role="admin"
        )

        db.add(admin)

        try:
            db.commit()
            print("Tạo Admin thành công!")

        except IntegrityError:
            db.rollback()
            print("Không thể tạo Admin.")


if __name__ == "__main__":
    main()
