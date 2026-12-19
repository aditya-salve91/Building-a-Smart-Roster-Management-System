from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_user_employee, log_audit, require_roles
from app.models.core import Role, User
from app.schemas import LoginRequest, RegisterRequest, Token, UserOut
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _user_out(db: Session, user: User) -> UserOut:
    emp = get_user_employee(db, user)
    full_name = emp.full_name if emp else user.email.split("@")[0].replace(".", " ").title()
    return UserOut(
        id=user.id,
        email=user.email,
        role=user.role.value,
        is_active=user.is_active,
        full_name=full_name,
        employee_id=emp.id if emp else None,
    )


@router.post("/login", response_model=Token)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(payload.email)))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")
    emp = get_user_employee(db, user)
    full_name = emp.full_name if emp else str(payload.email).split("@")[0].replace(".", " ").title()
    log_audit(db, user, "login", "user", user.id, f"User {user.email} logged in")
    db.commit()
    return Token(
        access_token=create_access_token(user.id),
        role=user.role.value,
        full_name=full_name,
        email=user.email,
        employee_id=emp.id if emp else None,
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_out(db, user)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    existing = db.scalar(select(User).where(User.email == str(payload.email)))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        role=Role(payload.role),
        is_active=True,
    )
    db.add(user)
    db.flush()
    log_audit(db, admin, "register_user", "user", user.id, f"Created user {user.email} ({user.role.value})")
    db.commit()
    db.refresh(user)
    return _user_out(db, user)


@router.post("/refresh", response_model=Token)
def refresh(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = get_user_employee(db, user)
    full_name = emp.full_name if emp else user.email.split("@")[0].replace(".", " ").title()
    return Token(
        access_token=create_access_token(user.id),
        role=user.role.value,
        full_name=full_name,
        email=user.email,
        employee_id=emp.id if emp else None,
    )
