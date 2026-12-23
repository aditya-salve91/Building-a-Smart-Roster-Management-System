import os

from sqlalchemy import select

from app.database import SessionLocal
from app.models.core import Role, User
from app.security import hash_password


def main() -> None:
    email = os.environ.get("INITIAL_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("INITIAL_ADMIN_PASSWORD", "")
    if not email or not password:
        raise RuntimeError("INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD are required")
    if len(password.encode("utf-8")) < 14:
        raise RuntimeError("INITIAL_ADMIN_PASSWORD must be at least 14 bytes")
    if len(password.encode("utf-8")) > 72:
        raise RuntimeError("INITIAL_ADMIN_PASSWORD must not exceed 72 bytes")

    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing:
            if existing.role != Role.admin:
                raise RuntimeError("The initial administrator email is already used by a non-admin account")
            print("Initial administrator already exists; preserving the existing account.")
            return

        db.add(User(
            email=email,
            password_hash=hash_password(password),
            role=Role.admin,
            is_active=True,
        ))
        db.commit()
        print("Initial administrator account created.")


if __name__ == "__main__":
    main()
