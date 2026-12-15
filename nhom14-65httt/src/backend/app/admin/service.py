"""Quản trị quán, danh mục món chuẩn/nguyên liệu, người dùng và báo cáo chất lượng dữ liệu."""

import logging
import re
import sqlite3
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.admin.schemas import (
    AdminCanonicalDishPage,
    AdminIngredientPage,
    AdminRestaurantPage,
    AdminUser,
    AdminUserPage,
    DataQualityReport,
    KpiItem,
    QualityItem,
    ReconciliationItem,
    UserRoleUpdate,
)
from app.etl.fact_builders import reconcile
from app.etl.kpi import compute_kpis
from app.etl.validation import run_quality_checks
from app.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from app.menu import service as menu
from app.menu.models import CanonicalDish, Ingredient
from app.menu.schemas import CanonicalDishCreate, CanonicalDishUpdate, IngredientInput
from app.orders.models import Order
from app.orders.state_machine import TRANSITIONS
from app.restaurants import service as restaurants
from app.restaurants.models import Restaurant, RestaurantMembership, RestaurantStatus
from app.users.models import User, UserRole


def list_restaurants(
    db: Session, *, offset: int, limit: int, status: RestaurantStatus | None
) -> AdminRestaurantPage:
    rows, total = restaurants.list_restaurants(
        db, offset=offset, limit=limit, public=False, status=status
    )
    now = restaurants.utcnow()
    return AdminRestaurantPage(
        items=[restaurants.detail_data(row, now) for row in rows],
        total=total,
        offset=offset,
        limit=limit,
    )


def approve(db: Session, restaurant_id: int) -> Restaurant:
    return restaurants.set_status(db, restaurant_id, RestaurantStatus.APPROVED)


def suspend(db: Session, restaurant_id: int) -> Restaurant:
    return restaurants.set_status(db, restaurant_id, RestaurantStatus.SUSPENDED)


def canonical_dishes(db: Session, *, offset: int, limit: int) -> AdminCanonicalDishPage:
    rows, total = menu.catalog(db, CanonicalDish, offset=offset, limit=limit)
    return AdminCanonicalDishPage(items=rows, total=total, offset=offset, limit=limit)


def save_dish(
    db: Session, payload: CanonicalDishCreate | CanonicalDishUpdate, entry_id: int | None = None
) -> CanonicalDish:
    return menu.save_canonical(db, payload, entry_id)


def delete_dish(db: Session, entry_id: int) -> None:
    menu.delete_catalog_entry(db, CanonicalDish, entry_id)


def ingredients(db: Session, *, offset: int, limit: int) -> AdminIngredientPage:
    rows, total = menu.catalog(db, Ingredient, offset=offset, limit=limit)
    return AdminIngredientPage(items=rows, total=total, offset=offset, limit=limit)


def save_ingredient(
    db: Session, payload: IngredientInput, entry_id: int | None = None
) -> Ingredient:
    return menu.save_ingredient(db, payload, entry_id)


def delete_ingredient(db: Session, entry_id: int) -> None:
    menu.delete_catalog_entry(db, Ingredient, entry_id)


def list_users(
    db: Session, *, offset: int, limit: int, role: UserRole | None, q: str | None
) -> AdminUserPage:
    filters = []
    if role is not None:
        filters.append(User.role == role)
    search_term = q.strip().lower() if q is not None else ""
    if search_term:
        # Tìm chuỗi ký tự thông thường (literal substring), tự động escape %, _ và ký tự escape.
        filters.append(
            or_(
                func.lower(User.email).contains(search_term, autoescape=True),
                func.lower(User.full_name).contains(search_term, autoescape=True),
            )
        )
    restaurants_count = (
        select(func.count())
        .where(RestaurantMembership.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    orders_count = (
        select(func.count()).where(Order.user_id == User.id).correlate(User).scalar_subquery()
    )
    total = db.scalar(select(func.count()).select_from(User).where(*filters)) or 0
    rows = db.execute(
        select(User, restaurants_count, orders_count)
        .where(*filters)
        .order_by(User.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    role_counts = {r.value: 0 for r in UserRole}
    for value, count in db.execute(select(User.role, func.count()).group_by(User.role)).all():
        role_counts[UserRole(value).value] = count
    return AdminUserPage(
        items=[
            AdminUser(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=user.role,
                is_simulated=user.is_simulated,
                created_at=user.created_at,
                restaurant_count=restaurant_count,
                order_count=order_count,
            )
            for user, restaurant_count, order_count in rows
        ],
        total=total,
        offset=offset,
        limit=limit,
        role_counts=role_counts,
    )


def update_user_role(db: Session, admin_id: int, user_id: int, payload: UserRoleUpdate) -> User:
    if admin_id == user_id:
        raise ConflictError("SELF_ROLE_CHANGE", "Bạn không thể tự đổi vai trò của mình.")
    try:
        # Khóa theo thứ tự cố định khi hai quản trị viên cùng thay đổi quyền.
        users = {
            u.id: u
            for u in db.scalars(
                select(User)
                .where(User.id.in_([admin_id, user_id]))
                .order_by(User.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        }
        if admin_id not in users or users[admin_id].role != UserRole.ADMIN:
            raise ForbiddenError()
        target = users.get(user_id)
        if target is None:
            raise NotFoundError("Không tìm thấy tài khoản.")
        if payload.expected_role is not None and target.role != payload.expected_role:
            raise ConflictError("ROLE_CHANGED", "Vai trò đã thay đổi. Vui lòng tải lại danh sách.")
        if target.role != payload.role:
            if db.get(RestaurantMembership, user_id) is not None:
                raise ConflictError(
                    "USER_HAS_RESTAURANT", "Tài khoản đang quản lý quán nên chưa thể đổi vai trò."
                )
            if (
                db.scalar(
                    select(Order.id)
                    .where(Order.user_id == user_id, Order.status.in_(list(TRANSITIONS)))
                    .limit(1)
                )
                is not None
            ):
                raise ConflictError(
                    "USER_HAS_ACTIVE_ORDER",
                    "Vui lòng chờ xử lý xong đơn hàng trước khi đổi vai trò.",
                )
            # SQLite không có FOR UPDATE. Kiểm tra lại cả hai vai trò ngay khi ghi.
            still_admin = select(User.id).where(User.id == admin_id, User.role == UserRole.ADMIN)
            result = db.execute(
                update(User)
                .where(User.id == user_id, User.role == target.role, still_admin.exists())
                .values(role=payload.role)
                .execution_options(synchronize_session=False)
            )
            if result.rowcount != 1:
                raise ConflictError(
                    "ROLE_CHANGED", "Quyền đã thay đổi. Vui lòng tải lại danh sách."
                )
        db.commit()
        db.refresh(target)
        return target
    except (AppError, SQLAlchemyError):
        db.rollback()
        raise


logger = logging.getLogger("viviet")

BI_UNAVAILABLE_CODE = "BI_UNAVAILABLE"
BI_UNAVAILABLE_MESSAGE = (
    "Dữ liệu BI chưa sẵn sàng hoặc tạm thời không khả dụng. Vui lòng thử lại sau."
)
_REQUIRED_BI_FACT_VIEWS = frozenset(
    {"fact_order_item", "fact_rec_impression", "fact_session", "fact_review"}
)
_PG_SHUTDOWN_SQLSTATES = frozenset({"57P01", "57P02", "57P03"})
_PG_UNDEFINED_RELATION_RE = re.compile(
    r'relation\s+"?(?:[a-zA-Z_][a-zA-Z0-9_]*\.)?([a-zA-Z_][a-zA-Z0-9_]*)"?\s+does not exist',
    re.IGNORECASE,
)
_SQLITE_NO_SUCH_TABLE_RE = re.compile(
    r"no such table:\s*(?:[a-zA-Z_][a-zA-Z0-9_]*\.)?([a-zA-Z_][a-zA-Z0-9_]*)",
    re.IGNORECASE,
)


def _extract_sqlstate(orig: BaseException | None) -> str | None:
    if orig is None:
        return None
    for attr in ("pgcode", "sqlstate"):
        value = getattr(orig, attr, None)
        if isinstance(value, str) and value.strip():
            return value.strip().upper()
    return None


def _extract_missing_pg_relation(orig: BaseException) -> str | None:
    diag = getattr(orig, "diag", None)
    table_name = getattr(diag, "table_name", None)
    if isinstance(table_name, str) and table_name.strip():
        return table_name.strip().lower()
    message_primary = getattr(diag, "message_primary", None)
    text_source = message_primary if isinstance(message_primary, str) else str(orig)
    match = _PG_UNDEFINED_RELATION_RE.search(text_source)
    return match.group(1).lower() if match else None


def _is_bi_unavailable_error(exc: SQLAlchemyError) -> tuple[bool, str | None]:
    """Phân loại hẹp lỗi mất kết nối hoặc thiếu view BI bắt buộc từ metadata driver."""
    if isinstance(exc, DBAPIError) and getattr(exc, "connection_invalidated", False):
        return True, "connection_invalidated"

    orig = getattr(exc, "orig", None)
    sqlstate = _extract_sqlstate(orig)
    if sqlstate is not None:
        if sqlstate.startswith("08") or sqlstate in _PG_SHUTDOWN_SQLSTATES:
            return True, f"pg_sqlstate:{sqlstate}"
        if sqlstate == "42P01" and orig is not None:
            relation = _extract_missing_pg_relation(orig)
            if relation in _REQUIRED_BI_FACT_VIEWS:
                return True, f"pg_missing_bi_view:{relation}"
        return False, None

    if isinstance(orig, sqlite3.OperationalError):
        match = _SQLITE_NO_SUCH_TABLE_RE.search(str(orig))
        if match and match.group(1).lower() in _REQUIRED_BI_FACT_VIEWS:
            return True, f"sqlite_missing_bi_view:{match.group(1).lower()}"

    return False, None


def data_quality_report(db: Session, include_simulated: bool = False) -> DataQualityReport:
    """Same reconciliation, quality checks and KPIs as `python -m app.etl.run_etl`."""
    stage = "reconcile"
    try:
        result = reconcile(db)
        stage = "quality_checks"
        checks = run_quality_checks(db)
        stage = "kpis"
        kpis = compute_kpis(db, include_simulated=include_simulated)
    except SQLAlchemyError as exc:
        try:
            db.rollback()
        except SQLAlchemyError:
            logger.warning(
                "Admin data quality rollback failed after error at stage=%s.",
                stage,
            )
            raise exc
        is_unavailable, reason = _is_bi_unavailable_error(exc)
        if is_unavailable:
            logger.warning(
                "Admin data quality unavailable at stage=%s (%s).",
                stage,
                reason,
            )
            raise AppError(
                code=BI_UNAVAILABLE_CODE,
                message=BI_UNAVAILABLE_MESSAGE,
                status_code=503,
            ) from exc
        raise
    return DataQualityReport(
        generated_at=datetime.now(UTC),
        include_simulated=include_simulated,
        passed=result.passed and all(c.passed for c in checks if c.severity == "error"),
        reconciliation=[
            ReconciliationItem(
                name=c.name,
                description=c.description,
                source=float(c.source),
                fact=float(c.fact),
                passed=c.passed,
            )
            for c in result.checks
        ],
        quality_checks=[
            QualityItem(
                name=c.name,
                description=c.description,
                severity=c.severity,
                violations=c.violations,
                passed=c.passed,
            )
            for c in checks
        ],
        kpis=[KpiItem(name=k.name, description=k.description, value=k.value) for k in kpis],
    )
