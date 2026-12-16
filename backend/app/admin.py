from .config import ADMIN_EMAIL, ADMIN_PASSWORD
from .database import Base, SessionLocal, engine
from .models import User
from .auth import hash_password


def ensure_admin() -> None:
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == ADMIN_EMAIL).first()
        if admin is None:
            db.add(
                User(
                    email=ADMIN_EMAIL,
                    password_hash=hash_password(ADMIN_PASSWORD),
                    role="admin",
                )
            )
        elif admin.role != "admin":
            admin.role = "admin"
        db.commit()
    finally:
        db.close()