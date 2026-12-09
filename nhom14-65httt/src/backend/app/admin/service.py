"""Quản trị quán, danh mục món chuẩn/nguyên liệu, người dùng và báo cáo chất lượng dữ liệu."""

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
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
)
from app.etl.fact_builders import reconcile
from app.etl.kpi import compute_kpis
from app.etl.validation import run_quality_checks
from app.menu import service as menu
from app.menu.models import CanonicalDish, Ingredient
from app.menu.schemas import CanonicalDishCreate, CanonicalDishUpdate, IngredientInput
from app.orders.models import Order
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


def data_quality_report(db: Session, include_simulated: bool = False) -> DataQualityReport:
    """Same reconciliation, quality checks and KPIs as `python -m app.etl.run_etl`."""
    result = reconcile(db)
    checks = run_quality_checks(db)
    kpis = compute_kpis(db, include_simulated=include_simulated)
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
