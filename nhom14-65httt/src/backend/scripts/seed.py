"""Nạp 20 quán/200 món demo; giữ nguyên dữ liệu đã có và không tạo đơn giả."""

from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.utils import hash_password
from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.restaurants.models import Restaurant, RestaurantMembership, RestaurantStatus
from app.users.models import User, UserRole
from scripts.demo_data import CENTER, DISHES, RESTAURANTS


def seed_demo(db: Session, password: str) -> dict[str, int]:
    """Caller quản lý transaction; chỉ tạo phần thiếu, không sửa bản ghi cũ."""
    if not 8 <= len(password) <= 128 or not password.strip():
        raise ValueError("Mật khẩu demo phải dài từ 8 đến 128 ký tự.")
    created = dict(users=0, restaurants=0, dishes=0, ingredients=0, menu_items=0)
    ingredients = {}
    for name in sorted({name.strip().lower() for *_, names in DISHES for name in names}):
        entry = db.scalar(select(Ingredient).where(Ingredient.name == name))
        if entry is None:
            entry = Ingredient(name=name, is_simulated=True)
            db.add(entry)
            db.flush()
            created["ingredients"] += 1
        ingredients[name] = entry
    dishes = []
    for index, (name, region, method, spice, _price, names) in enumerate(DISHES):
        source = f"demo:v1:dish:{index + 1:02d}"
        entry = db.scalar(select(CanonicalDish).where(CanonicalDish.source_id == source))
        if entry is None:
            entry = CanonicalDish(
                name=f"{name} (demo)",
                region=region,
                method=method,
                spice_level=spice,
                ingredients=names,
                labels=["Mô phỏng"],
                source_id=source,
                is_simulated=True,
            )
            db.add(entry)
            db.flush()
            created["dishes"] += 1
        elif not entry.is_simulated:
            raise ValueError(f"Mã {source} đang thuộc dữ liệu thật; không thay đổi.")
        dishes.append(entry)
    for index, name in enumerate(RESTAURANTS):
        email = f"demo.vendor{index + 1:02d}@viviet.local"
        owner = db.scalar(select(User).where(User.email == email))
        if owner is None:
            owner = User(
                email=email,
                full_name=f"Chủ quán demo {index + 1:02d}",
                hashed_password=hash_password(password),
                role=UserRole.VENDOR,
                is_simulated=True,
            )
            db.add(owner)
            db.flush()
            created["users"] += 1
        elif not owner.is_simulated or owner.role != UserRole.VENDOR:
            raise ValueError(f"Tài khoản {email} không thuộc bộ demo; không thay đổi.")
        membership = db.get(RestaurantMembership, owner.id)
        restaurant = db.get(Restaurant, membership.restaurant_id) if membership else None
        if restaurant is None:
            restaurant = Restaurant(
                name=f"[Demo] {name}",
                address=f"Điểm demo {index + 1:02d}, Hà Nội (địa điểm mô phỏng)",
                latitude=CENTER[0] + (index % 5 - 2) * 0.002,
                longitude=CENTER[1] + (index // 5 - 1.5) * 0.002,
                delivery_radius_km=5,
                opens_at=time(0, 0),
                closes_at=time(0, 0),
                status=RestaurantStatus.APPROVED,
                accepting_orders=True,
                is_simulated=True,
            )
            db.add(restaurant)
            db.flush()
            db.add(RestaurantMembership(user_id=owner.id, restaurant_id=restaurant.id))
            created["restaurants"] += 1
        elif not restaurant.is_simulated:
            raise ValueError(f"Tài khoản {email} đang liên kết quán thật; không thay đổi.")
        # 10 món/quán, luân phiên để có đủ cả 20 loại món và giá khác nhau theo quán.
        for offset in range(10):
            dish_index = (index * 3 + offset) % len(DISHES)
            dish = dishes[dish_index]
            existing = db.scalar(
                select(MenuItem.id).where(
                    MenuItem.restaurant_id == restaurant.id,
                    MenuItem.canonical_dish_id == dish.id,
                )
            )
            if existing is not None:
                continue
            dish_name, _, _, _, price, names = DISHES[dish_index]
            item = MenuItem(
                restaurant_id=restaurant.id,
                canonical_dish_id=dish.id,
                name=dish_name,
                price=price + (index % 4) * 2000,
                is_available=True,
                ingredients_verified=True,
                is_simulated=True,
            )
            item.ingredient_links = [
                MenuItemIngredient(ingredient_id=ingredients[name.strip().lower()].id)
                for name in names
            ]
            db.add(item)
            db.flush()
            created["menu_items"] += 1
    return created


def main():
    # CLI mặc định dùng bộ mới; helper seed_demo chỉ giữ cho hồi quy dữ liệu cũ.
    from scripts.seed_hanoi import run

    run()


if __name__ == "__main__":
    main()
