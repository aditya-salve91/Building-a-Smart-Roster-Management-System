from fastapi import APIRouter, Depends, Header, HTTPException, status
from jose import JWTError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, get_user_employee, log_audit, require_roles
from app.models.core import Role, User
from app.schemas import LoginRequest, RefreshRequest, RegisterRequest, Token, UserOut
from app.security import (
    SupabaseAuthUnavailable,
    SupabaseCredentialsRejected,
    create_access_token,
    hash_password,
    request_supabase_auth,
    verify_password,
    verify_supabase_token,
)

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


def _supabase_token(db: Session, session: dict) -> Token:
    access_token = session["access_token"]
    try:
        claims = verify_supabase_token(access_token)
    except SupabaseAuthUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable",
        ) from exc
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase returned an invalid access token",
        ) from exc

    user = db.scalar(
        select(User).where(func.lower(User.email) == claims["email"].lower())
    )
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active application account is linked to this Supabase user",
        )

    employee = get_user_employee(db, user)
    return Token(
        access_token=access_token,
        refresh_token=session.get("refresh_token"),
        expires_in=session.get("expires_in"),
        role=user.role.value,
        full_name=employee.full_name if employee else user.email.split("@")[0].replace(".", " ").title(),
        email=user.email,
        employee_id=employee.id if employee else None,
    )


def _request_supabase_session(grant_type: str, credentials: dict[str, str]) -> dict:
    try:
        return request_supabase_auth(grant_type, credentials)
    except SupabaseCredentialsRejected as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        ) from exc
    except SupabaseAuthUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase Auth is temporarily unavailable",
        ) from exc


@router.post("/login", response_model=Token)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    if get_settings().supabase_auth_enabled:
        session = _request_supabase_session(
            "password",
            {"email": str(payload.email), "password": payload.password},
        )
        result = _supabase_token(db, session)
        if not result.email:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Supabase returned a session without an email",
            )
        user = db.scalar(select(User).where(func.lower(User.email) == result.email.lower()))
        if not user:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No application account is linked to this Supabase user",
            )
        log_audit(db, user, "login", "user", user.id, f"User {user.email} logged in")
        db.commit()
        return result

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
def refresh(
    payload: RefreshRequest | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if get_settings().supabase_auth_enabled:
        if not payload or not payload.refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A Supabase refresh token is required",
            )
        session = _request_supabase_session(
            "refresh_token",
            {"refresh_token": payload.refresh_token},
        )
        return _supabase_token(db, session)

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    user = get_current_user(authorization[7:], db)
    emp = get_user_employee(db, user)
    full_name = emp.full_name if emp else user.email.split("@")[0].replace(".", " ").title()
    return Token(
        access_token=create_access_token(user.id),
        role=user.role.value,
        full_name=full_name,
        email=user.email,
        employee_id=emp.id if emp else None,
    )
