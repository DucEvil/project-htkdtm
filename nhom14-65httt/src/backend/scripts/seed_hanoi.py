"""Bộ local lấy tên/địa chỉ từ khảo sát; tài khoản/vị trí/biến thể là mô phỏng."""

import argparse
import json
import random
import secrets
import sqlite3
from datetime import datetime, time
from pathlib import Path

from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app.auth.utils import hash_password
from app.config import settings
from app.database import SessionLocal, engine
from app.menu.images import illustration_for
from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.orders.models import Order, OrderItem, OrderStatusHistory
from app.preferences.models import Preference
from app.restaurants.models import Restaurant, RestaurantMembership, RestaurantStatus
from app.reviews.models import Review
from app.tracking.models import (
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)
from app.users.models import User, UserRole
from scripts.hanoi_recipes import RECIPES, Recipe

# Cục bộ: thư mục repo; trong Docker (/app/scripts) không có đủ 3 cấp cha nên dùng /app.
_PARENTS = Path(__file__).resolve().parents
ROOT = _PARENTS[3] if len(_PARENTS) > 3 else _PARENTS[1]
DATA = Path(settings.DATA_DIR) / "seed/manual_restaurants_thuy_loi.json"
CENTER = (21.0100, 105.8255)


def purge_legacy(db: Session) -> dict[str, int]:
    """Chỉ xóa namespace demo cũ; FK chặn xóa nếu còn tham chiếu ngoài phạm vi."""
    restaurants = list(
        db.scalars(
            select(Restaurant.id).where(
                Restaurant.is_simulated.is_(True),
                Restaurant.name.startswith("[Demo] "),
            )
        )
    )
    owners = list(
        db.scalars(
            select(User.id).where(
                User.is_simulated.is_(True),
                User.role == UserRole.VENDOR,
                User.email.like("demo.vendor%@viviet.local"),
            )
        )
    )
    menus = list(db.scalars(select(MenuItem.id).where(MenuItem.restaurant_id.in_(restaurants))))
    orders = list(db.scalars(select(Order.id).where(Order.restaurant_id.in_(restaurants))))
    requests = list(
        db.scalars(
            select(RecommendationRequest.id).where(
                RecommendationRequest.user_id.in_(owners),
            )
        )
    )
    removed = {}
    for model, condition in [
        (Review, Review.order_id.in_(orders) | Review.menu_item_id.in_(menus)),
        (OrderStatusHistory, OrderStatusHistory.order_id.in_(orders)),
        (OrderItem, OrderItem.order_id.in_(orders)),
        (Order, Order.id.in_(orders)),
        (
            InteractionEvent,
            InteractionEvent.menu_item_id.in_(menus)
            | InteractionEvent.user_id.in_(owners)
            | InteractionEvent.request_id.in_(requests),
        ),
        (
            RecommendationImpression,
            RecommendationImpression.menu_item_id.in_(menus)
            | RecommendationImpression.request_id.in_(requests),
        ),
        (RecommendationRequest, RecommendationRequest.id.in_(requests)),
        (MenuItemIngredient, MenuItemIngredient.menu_item_id.in_(menus)),
        (MenuItem, MenuItem.id.in_(menus)),
        (RestaurantMembership, RestaurantMembership.restaurant_id.in_(restaurants)),
        (Restaurant, Restaurant.id.in_(restaurants)),
        (Preference, Preference.user_id.in_(owners)),
        (User, User.id.in_(owners)),
    ]:
        removed[model.__tablename__] = db.execute(delete(model).where(condition)).rowcount
    removed["canonical_dishes"] = db.execute(
        delete(CanonicalDish).where(
            CanonicalDish.is_simulated.is_(True),
            CanonicalDish.source_id.like("demo:v1:dish:%"),
            ~exists().where(MenuItem.canonical_dish_id == CanonicalDish.id),
        )
    ).rowcount
    removed["ingredients"] = db.execute(
        delete(Ingredient).where(
            Ingredient.is_simulated.is_(True),
            ~exists().where(MenuItemIngredient.ingredient_id == Ingredient.id),
        )
    ).rowcount
    return removed


def apply_recipe(dish: CanonicalDish, recipe: Recipe) -> None:
    """Mô tả món của bộ local, tách khỏi xác nhận thành phần của từng phần bán."""
    dish.region = recipe.region
    dish.method = recipe.method
    dish.spice_level = recipe.spice_level
    dish.ingredients = recipe.names
    dish.labels = ["Thử nghiệm local"]


def recipe_links(recipe: Recipe, ingredients: dict[str, Ingredient]) -> list[MenuItemIngredient]:
    links = []
    for name in recipe.names:
        if name not in ingredients:
            ingredients[name] = Ingredient(name=name, is_simulated=True)
        links.append(MenuItemIngredient(ingredient=ingredients[name]))
    return links


def seed_hanoi(
    db: Session, records: list[dict], id_floors: dict | None = None
) -> tuple[dict, list[dict]]:
    created = dict(users=0, restaurants=0, dishes=0, menu_items=0)
    accounts = []
    ingredients = {i.name: i for i in db.scalars(select(Ingredient))}

    def next_id(model):
        # SQLite không AUTOINCREMENT có thể tái sử dụng ID vừa xóa, kể cả user
        # còn JWT cũ. Luôn cấp ID cao hơn mức trước khi dọn dữ liệu.
        floor = (id_floors or {}).get(model.__tablename__, 0)
        return max(floor, db.scalar(select(func.max(model.id))) or 0) + 1

    for row in records:
        if not row.get("address") or not row.get("menu"):
            continue
        number = row["id"].rsplit("_", 1)[1]
        email = f"hanoi.vendor{number}@viviet.local"
        owner = db.scalar(select(User).where(User.email == email))
        if owner is None:
            password = secrets.token_urlsafe(15)
            owner = User(
                id=next_id(User),
                email=email,
                full_name=f"Quản lý local - {row['name']}"[:120],
                role=UserRole.VENDOR,
                is_simulated=True,
                hashed_password=hash_password(password),
            )
            db.add(owner)
            db.flush()
            accounts.append(
                dict(email=email, password=password, restaurant=row["name"], source_id=row["id"])
            )
            created["users"] += 1
        elif not owner.is_simulated or owner.role != UserRole.VENDOR:
            raise ValueError(f"Tài khoản {email} đã được sử dụng ngoài bộ local.")
        membership = db.get(RestaurantMembership, owner.id)
        restaurant = db.get(Restaurant, membership.restaurant_id) if membership else None
        if restaurant is None:
            rng = random.Random(row["id"])
            restaurant = Restaurant(
                id=next_id(Restaurant),
                name=row["name"],
                address=row["address"],
                latitude=CENTER[0] + rng.uniform(-0.006, 0.006),
                longitude=CENTER[1] + rng.uniform(-0.006, 0.006),
                opens_at=time(0),
                closes_at=time(0),
                delivery_radius_km=5,
                accepting_orders=True,
                status=RestaurantStatus.APPROVED,
                is_simulated=True,
            )
            db.add(restaurant)
            db.flush()
            db.add(RestaurantMembership(user_id=owner.id, restaurant_id=restaurant.id))
            created["restaurants"] += 1
        elif not restaurant.is_simulated:
            raise ValueError(f"Không sửa quán ngoài bộ local của {email}.")
        for index, entry in enumerate(row["menu"]):
            source_id = f"local:hanoi:v1:{row['id']}:{index}"
            recipe = RECIPES.get(entry["name"])
            dish = db.scalar(select(CanonicalDish).where(CanonicalDish.source_id == source_id))
            if dish is None:
                dish = CanonicalDish(
                    id=next_id(CanonicalDish),
                    name=f"{entry['name']} · local {number}-{index + 1}",
                    region="Chưa xác minh",
                    method="Chưa xác minh",
                    spice_level=0,
                    ingredients=[],
                    labels=["Thử nghiệm local", "Chưa xác minh khẩu vị"],
                    source_id=source_id,
                    is_simulated=True,
                )
                if recipe:
                    apply_recipe(dish, recipe)
                db.add(dish)
                db.flush()
                created["dishes"] += 1
            elif not dish.is_simulated:
                raise ValueError(f"Mã món {source_id} không còn thuộc bộ thử nghiệm.")
            price = entry.get("price_vnd") or 60000
            if (
                db.scalar(
                    select(MenuItem.id)
                    .where(
                        MenuItem.restaurant_id == restaurant.id,
                        MenuItem.canonical_dish_id == dish.id,
                    )
                    .limit(1)
                )
                is not None
            ):
                continue
            for suffix, increment in [("", 0), (" - phần lớn", 15000)]:
                name = entry["name"] + suffix
                db.add(
                    MenuItem(
                        id=next_id(MenuItem),
                        restaurant_id=restaurant.id,
                        canonical_dish_id=dish.id,
                        name=name,
                        image_url=illustration_for(entry["name"]),
                        price=price + increment,
                        is_available=True,
                        ingredients_verified=False,
                        ingredient_links=recipe_links(recipe, ingredients) if recipe else [],
                        is_simulated=True,
                    )
                )
                db.flush()
                created["menu_items"] += 1
    return created, accounts


def run(replace_legacy: bool = False):
    # Công cụ này chỉ dành cho SQLite local của dự án, không chạy trên DB triển khai.
    if engine.url.get_backend_name() != "sqlite" or engine.url.database in (None, ":memory:"):
        raise ValueError("Chỉ chạy bộ dữ liệu thử nghiệm này trên SQLite local.")
    folder = ROOT / ".runtime/local"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = folder / f"before-hanoi-{stamp}.db"
    with sqlite3.connect(engine.url.database) as original, sqlite3.connect(backup) as copy:
        original.backup(copy)
    records = json.loads(DATA.read_text(encoding="utf-8"))["restaurants"]
    receipt = folder / f"hanoi-accounts-{stamp}.json"
    with SessionLocal.begin() as db:
        floors = {
            model.__tablename__: db.scalar(select(func.max(model.id))) or 0
            for model in (User, Restaurant, CanonicalDish, MenuItem)
        }
        removed = purge_legacy(db) if replace_legacy else {}
        created, accounts = seed_hanoi(db, records, floors)
        receipt.write_text(
            json.dumps(
                dict(
                    data_kind="local_test_accounts_not_restaurant_owned",
                    backup=str(backup),
                    removed=removed,
                    created=created,
                    accounts=accounts,
                    warning="Dữ liệu thử local, chưa có xác nhận của quán.",
                ),
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    print("Removed:", removed)
    print("Created:", created)
    print("Local credentials:", receipt)
    print("Test search coordinates:", CENTER)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replace-legacy",
        action="store_true",
        help="Xóa bộ [Demo] cũ và các đơn liên quan trước khi nạp bộ mới.",
    )
    run(parser.parse_args().replace_legacy)


if __name__ == "__main__":
    main()
