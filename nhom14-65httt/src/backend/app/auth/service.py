"""Nghiệp vụ tài khoản; vai trò thực tế luôn được đọc lại từ DB."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.auth.utils import (
    DUMMY_PASSWORD_HASH,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.config import settings
from app.exceptions import AppError, ConflictError
from app.users.models import User

USERS_EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"
POSTGRES_UNIQUE_VIOLATION = "23505"


def _is_postgresql_session(db: Session) -> bool:
    try:
        bind = db.get_bind()
    except SQLAlchemyError:
        return False
    return (
        bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql"
    )


def _classify_duplicate_email(db: Session, exc: IntegrityError) -> bool | None:
    """Classify whether an IntegrityError is specifically `uq_users_email`.

    Returns:
    - True: confirmed PostgreSQL 23505 on `uq_users_email`.
    - False: confirmed unrelated PostgreSQL error (or missing metadata on PostgreSQL).
    - None: non-PostgreSQL dialect without SQLSTATE metadata (allow SQLite fallback lookup).
    """
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None)
    if pgcode is not None:
        diag = getattr(orig, "diag", None)
        constraint_name = getattr(diag, "constraint_name", None)
        return pgcode == POSTGRES_UNIQUE_VIOLATION and (
            constraint_name == USERS_EMAIL_UNIQUE_CONSTRAINT
        )
    if _is_postgresql_session(db):
        return False
    return None


def register(db: Session, payload: RegisterRequest) -> User:
    try:
        if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
            db.rollback()
            raise ConflictError("EMAIL_EXISTS", "Email đã được sử dụng.")
        user = User(
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            role=payload.role,
        )
        db.add(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        is_duplicate_email = _classify_duplicate_email(db, exc)
        if is_duplicate_email is True:
            raise ConflictError("EMAIL_EXISTS", "Email đã được sử dụng.") from None
        if is_duplicate_email is False:
            raise
        try:
            exists = db.scalar(select(User.id).where(User.email == payload.email)) is not None
        except SQLAlchemyError:
            db.rollback()
            raise
        db.rollback()
        if exists:
            raise ConflictError("EMAIL_EXISTS", "Email đã được sử dụng.") from None
        raise
    except SQLAlchemyError:
        db.rollback()
        raise

    # Post-commit refresh: transaction is already committed; rollback only cleans read state.
    try:
        db.refresh(user)
    except SQLAlchemyError:
        db.rollback()
        raise
    return user


def _tokens(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_token(user.id, "access"),
        refresh_token=create_token(user.id, "refresh"),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


def login(db: Session, payload: LoginRequest) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    valid_password = verify_password(
        payload.password, user.hashed_password if user else DUMMY_PASSWORD_HASH
    )
    if user is None or not valid_password:
        raise AppError("INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng.", 401)
    return _tokens(user)


def refresh(db: Session, token: str) -> TokenResponse:
    user = db.get(User, decode_token(token, "refresh"), populate_existing=True)
    if user is None:
        raise AppError("UNAUTHENTICATED", "Vui lòng đăng nhập lại.", 401)
    return _tokens(user)
