"""Cập nhật hồ sơ và xử lý email trùng cho cả đăng ký lẫn đổi email."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.utils import verify_password
from app.exceptions import AppError, ConflictError
from app.users.models import User
from app.users.schemas import ProfileUpdate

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


def check_email_conflict(db: Session, exc: IntegrityError, email: str) -> None:
    """Chỉ chuyển lỗi trùng email thành 409 sau khi đã rollback."""
    is_duplicate_email = _classify_duplicate_email(db, exc)
    if is_duplicate_email is True:
        raise ConflictError("EMAIL_EXISTS", "Email đã được sử dụng.") from None
    if is_duplicate_email is False:
        return
    try:
        exists = db.scalar(select(User.id).where(User.email == email)) is not None
    except SQLAlchemyError:
        db.rollback()
        raise
    db.rollback()
    if exists:
        raise ConflictError("EMAIL_EXISTS", "Email đã được sử dụng.") from None


def update_profile(db: Session, user_id: int, payload: ProfileUpdate) -> User:
    new_email = None
    try:
        user = db.get(User, user_id, with_for_update=True, populate_existing=True)
        if user is None:
            raise AppError("UNAUTHENTICATED", "Vui lòng đăng nhập lại.", 401)
        if payload.email is not None and payload.email != user.email:
            if not payload.current_password or not verify_password(
                payload.current_password, user.hashed_password
            ):
                raise AppError("INVALID_PASSWORD", "Mật khẩu hiện tại không đúng.", 403)
            new_email = payload.email
            user.email = new_email
        if payload.full_name is not None:
            user.full_name = payload.full_name
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if new_email is not None:
            check_email_conflict(db, exc, new_email)
        raise
    except (AppError, SQLAlchemyError):
        db.rollback()
        raise
    return user
