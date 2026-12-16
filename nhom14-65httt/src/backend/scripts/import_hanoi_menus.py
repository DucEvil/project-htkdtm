"""Nhập thực đơn công khai vào SQLite local, không sinh giao dịch hoặc chủ quán."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal, engine
from app.menu.images import illustration_for
from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.restaurants.models import Restaurant, RestaurantStatus
from app.restaurants.public_menus import PublishedRestaurant, read_catalog

# Đặc trưng của nhóm món, không dùng để suy ra thành phần của từng suất bán.
_METHODS = {
    "rang": ("cơm rang",),
    "nấu": (
        "bún cá",
        "sữa đậu nành",
        "bún thang",
        "bún mọc",
        "bún gà",
        "mì gà",
        "phở gà bò",
        "miến nước",
        "cháo thịt",
        "cháo gà",
        "bún bò huế",
        "canh khổ qua",
        "sữa ngô",
        "bún ngan",
        "bún chân giò",
        "mì mọc",
        "mì chân giò",
        "bún hải sản",
        "bánh đa hải sản",
        "bún chả giò",
        "bánh đa chả giò",
        "bánh đa cá",
        "cháo ếch",
        "cháo sườn",
        "cơm gà",
    ),
    "trộn": ("miến trộn", "mì trộn"),
    "luộc": ("gà luộc",),
    "xào": ("mì xào",),
    "pha": ("trà tắc", "trà chanh", "nước dâu tằm", "nước sấu"),
    "kẹp": (
        "bánh mì pa tê",
        "bánh mì gà",
        "bánh mì thịt",
        "bánh mì bơ",
        "bánh mì xúc xích",
        "bánh mì chả",
        "bánh mì trứng",
        "bánh mì giò",
        "bánh mì nem",
        "bánh mì que",
    ),
    "hấp": (
        "bánh dầy",
        "xôi trắng",
        "xôi nén",
        "bánh cuốn",
        "cơm tấm",
        "xôi mặn",
        "bánh khúc",
        "xôi lạc",
        "xôi ngô",
        "xôi gấc",
        "xôi gạo lứt đỗ đen",
        "xôi dừa",
        "xôi đỗ xanh",
    ),
    "hầm": ("gà tần", "bò sốt vang", "bún giả cầy"),
    "áp chảo": ("bánh mì chảo", "bò né"),
    "chiên": ("khoai tây lắc", "bún đậu mắm tôm"),
}
_CATEGORY_METHOD = {name: method for method, names in _METHODS.items() for name in names}
_CATEGORY_REGION = {
    "bún bò huế": "Trung",
    "bún thang": "Bắc",
    "bún đậu mắm tôm": "Bắc",
    "bánh khúc": "Bắc",
    "cơm tấm": "Nam",
}


def category_metadata(category: str) -> tuple[str, str]:
    key = " ".join(category.casefold().split())
    return _CATEGORY_REGION.get(key, "Chưa xác minh"), _CATEGORY_METHOD.get(key, "Chưa xác minh")


def import_menus(db: Session, entries: list[PublishedRestaurant]) -> dict[str, int]:
    """Chỉ thêm chi nhánh mới. Bên gọi quản lý transaction."""
    branches = {
        (name, address) for name, address in db.execute(select(Restaurant.name, Restaurant.address))
    }
    dishes = {row.name.casefold(): row for row in db.scalars(select(CanonicalDish))}
    ingredients = {row.name.casefold(): row for row in db.scalars(select(Ingredient))}
    counts = dict(restaurants=0, menu_items=0, ingredients=0, canonical_dishes=0)
    for entry in entries:
        key = (entry.name, entry.address)
        if key in branches:
            continue
        branches.add(key)
        opens_at, closes_at = entry.hours[0].split("-")
        restaurant = Restaurant(
            name=entry.name,
            address=entry.address,
            latitude=entry.latitude,
            longitude=entry.longitude,
            opens_at=opens_at,
            closes_at=closes_at,
            menu_reference=entry.reference_data(),
            status=RestaurantStatus.APPROVED,
            accepting_orders=False,
            is_simulated=False,
        )
        counts["restaurants"] += 1
        seen = set()
        for item in entry.menu:
            if item.name.casefold() in seen:
                raise ValueError(f"Trùng món tại {entry.name}: {item.name}")
            seen.add(item.name.casefold())
            # Ưu tiên món chuẩn có sẵn. Giữ tên gốc trống cho lần nhập ViFoodRec sau.
            label = f"{item.category} (thực đơn)"
            dish = dishes.get(item.category.casefold()) or dishes.get(label.casefold())
            if dish is None:
                region, method = category_metadata(item.category)
                dish = CanonicalDish(
                    name=label,
                    region=region,
                    method=method,
                    labels=["Chưa xác minh khẩu vị"],
                    is_simulated=False,
                )
                dishes[label.casefold()] = dish
                counts["canonical_dishes"] += 1
            if dish.is_simulated:
                raise ValueError(f"Món chuẩn đang dùng cho dữ liệu mô phỏng: {dish.name}")

            links = []
            for name in item.ingredients:
                ingredient = ingredients.get(name.casefold())
                if ingredient is None:
                    ingredient = Ingredient(name=name, is_simulated=False)
                    ingredients[name.casefold()] = ingredient
                    counts["ingredients"] += 1
                if ingredient.is_simulated:
                    raise ValueError(f"Nguyên liệu đang dùng cho dữ liệu mô phỏng: {name}")
                links.append(MenuItemIngredient(ingredient=ingredient))
            db.add(
                MenuItem(
                    restaurant=restaurant,
                    canonical_dish=dish,
                    name=item.name,
                    price=item.price,
                    image_url=illustration_for(item.name),
                    ingredient_links=links,
                    is_available=True,
                    ingredients_verified=False,
                    is_simulated=False,
                )
            )
            counts["menu_items"] += 1
    db.flush()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path, help="Đường dẫn tệp thực đơn cần nhập")
    args = parser.parse_args()
    url = engine.url
    if url.get_backend_name() != "sqlite" or not url.database or not Path(url.database).is_file():
        raise ValueError("Cần một tệp SQLite local đã chạy migration.")
    entries = read_catalog(args.catalog)
    folder = Path(__file__).resolve().parents[3] / ".runtime" / "local"
    folder.mkdir(parents=True, exist_ok=True)
    backup = folder / f"before-public-menus-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    with sqlite3.connect(url.database) as original, sqlite3.connect(backup) as copy:
        original.backup(copy)
    print("Bản sao lưu", backup)
    with SessionLocal.begin() as db:
        created = import_menus(db, entries)
    print("Đã thêm", created)


if __name__ == "__main__":
    main()
