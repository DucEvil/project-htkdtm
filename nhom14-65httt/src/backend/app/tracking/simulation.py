"""Xác định nguồn mô phỏng từ DB, không nhận cờ do client tự khai báo."""

from collections.abc import Iterable

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.menu.models import CanonicalDish, MenuItem
from app.restaurants.models import Restaurant


def simulated_menu_ids(db: Session, menu_item_ids: Iterable[int]) -> set[int]:
    ids = set(menu_item_ids)
    if not ids:
        return set()
    return set(
        db.scalars(
            select(MenuItem.id)
            .join(MenuItem.restaurant)
            .join(MenuItem.canonical_dish)
            .where(
                MenuItem.id.in_(ids),
                or_(
                    MenuItem.is_simulated.is_(True),
                    Restaurant.is_simulated.is_(True),
                    CanonicalDish.is_simulated.is_(True),
                ),
            )
        )
    )
