"""
seed.py – Nạp dữ liệu khởi tạo (ingredients, canonical_dishes, restaurants, menu_items)
vào PostgreSQL theo đúng thứ tự khóa ngoại, hỗ trợ chạy lặp lại an toàn (upsert-safe).

Cách chạy (từ thư mục src/backend):
    python -m scripts.seed
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

# Đảm bảo import được `app.*` khi chạy trực tiếp `python scripts/seed.py`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.restaurants.models import Restaurant, RestaurantStatus

SEED_DIR = BACKEND_DIR.parent / "database" / "seed"


def _load_json(filename: str) -> dict:
    path = SEED_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _infer_method(dish: dict) -> str:
    """Suy ra phương pháp chế biến (1..40 ký tự) cho cột CanonicalDish.method."""
    name = dish.get("name", "").lower()
    keywords = [
        ("phở", "nuoc"),
        ("bún", "nuoc"),
        ("mì", "nuoc"),
        ("hủ tiếu", "nuoc"),
        ("cháo", "ham"),
        ("lẩu", "lau"),
        ("cơm", "com"),
        ("xôi", "hap"),
        ("bánh mì", "nuong"),
        ("gỏi", "tron"),
        ("nộm", "tron"),
        ("cuốn", "cuon"),
        ("nướng", "nuong"),
        ("chiên", "chien"),
        ("rán", "chien"),
        ("xào", "xao"),
        ("kho", "kho"),
        ("hấp", "hap"),
        ("luộc", "luoc"),
        ("chè", "trang_mieng"),
    ]
    for kw, method in keywords:
        if kw in name:
            return method
    return "khac"


def seed_ingredients(db: Session, ing_data: dict) -> Dict[str, Ingredient]:
    """Nạp danh mục nguyên liệu chuẩn; trả về map {ing_code: Ingredient}."""
    code_to_obj: Dict[str, Ingredient] = {}
    existing_by_name = {
        ing.name.lower(): ing for ing in db.scalars(select(Ingredient)).all()
    }

    for item in ing_data.get("common_ingredients", []):
        norm_name = item["name"].strip().lower()
        obj = existing_by_name.get(norm_name)
        if obj is None:
            obj = Ingredient(name=norm_name, is_simulated=False)
            db.add(obj)
            db.flush()
            existing_by_name[norm_name] = obj
        code_to_obj[item["id"]] = obj

    return code_to_obj


def seed_canonical_dishes(
    db: Session,
    dishes_data: dict,
    code_to_ing: Dict[str, Ingredient],
) -> Dict[str, CanonicalDish]:
    """Nạp 100 món Việt chuẩn hóa; trả về map {CANON_xxx: CanonicalDish}."""
    canon_map: Dict[str, CanonicalDish] = {}
    existing_by_name = {
        d.name: d for d in db.scalars(select(CanonicalDish)).all()
    }

    for dish in dishes_data.get("canonical_dishes", []):
        name = dish["name"].strip()
        obj = existing_by_name.get(name)
        if obj is None:
            ing_names: List[str] = []
            for code in dish.get("ingredients", []):
                ing_obj = code_to_ing.get(code)
                ing_names.append(ing_obj.name if ing_obj else code)

            labels = list(
                dict.fromkeys(
                    dish.get("meal_times", [])
                    + dish.get("dietary", [])
                    + dish.get("allergens", [])
                )
            )
            obj = CanonicalDish(
                name=name,
                region=dish["region"],
                spice_level=int(dish.get("spiciness_level", 0)),
                method=_infer_method(dish),
                ingredients=ing_names,
                labels=labels,
                source_id=dish.get("vifoodrec_id") or dish["id"],
                is_simulated=False,
            )
            db.add(obj)
            db.flush()
            existing_by_name[name] = obj
        canon_map[dish["id"]] = obj

    return canon_map


def seed_restaurants(db: Session, rest_data: dict) -> Dict[str, Restaurant]:
    """Nạp 20 quán ăn mô phỏng; trả về map {REST_xxx: Restaurant}."""
    rest_map: Dict[str, Restaurant] = {}
    existing_by_name = {
        r.name: r for r in db.scalars(select(Restaurant)).all()
    }

    for item in rest_data.get("restaurants", []):
        name = item["name"].strip()
        obj = existing_by_name.get(name)
        if obj is None:
            obj = Restaurant(
                name=name,
                address=item["address"].strip(),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                delivery_radius_km=float(item.get("delivery_radius_km", 5.0)),
                opens_at=item.get("opening_time", "07:00"),
                closes_at=item.get("closing_time", "22:00"),
                accepting_orders=bool(item.get("is_accepting_orders", True)),
                status=RestaurantStatus(item.get("status", "approved")),
                is_simulated=bool(item.get("is_simulated", True)),
            )
            db.add(obj)
            db.flush()
            existing_by_name[name] = obj
        rest_map[item["id"]] = obj

    return rest_map


def seed_menu_items(
    db: Session,
    menu_data: dict,
    dishes_data: dict,
    rest_map: Dict[str, Restaurant],
    canon_map: Dict[str, CanonicalDish],
    code_to_ing: Dict[str, Ingredient],
) -> int:
    """Nạp 200 món bán mô phỏng + liên kết MenuItemIngredient; trả về số món mới."""
    dish_ing_codes = {
        d["id"]: d.get("ingredients", [])
        for d in dishes_data.get("canonical_dishes", [])
    }

    existing_keys = {
        (mi.restaurant_id, mi.canonical_dish_id, mi.name)
        for mi in db.scalars(select(MenuItem)).all()
    }

    inserted = 0
    for item in menu_data.get("menu_items", []):
        rest = rest_map.get(item["restaurant_id"])
        canon = canon_map.get(item["canonical_dish_id"])
        if rest is None or canon is None:
            continue

        name = item["name"].strip()
        key = (rest.id, canon.id, name)
        if key in existing_keys:
            continue

        mi = MenuItem(
            restaurant_id=rest.id,
            canonical_dish_id=canon.id,
            name=name,
            price=int(item["price"]),
            is_available=bool(item.get("is_available", True)),
            ingredients_verified=True,
            is_simulated=bool(item.get("is_simulated", True)),
        )
        db.add(mi)
        db.flush()
        existing_keys.add(key)

        for ing_code in dish_ing_codes.get(item["canonical_dish_id"], []):
            ing_obj = code_to_ing.get(ing_code)
            if ing_obj is not None:
                db.add(MenuItemIngredient(menu_item_id=mi.id, ingredient_id=ing_obj.id))

        inserted += 1

    return inserted


def run_seed(db: Session) -> dict:
    """Chạy toàn bộ quy trình seed theo đúng thứ tự FK."""
    ing_data = _load_json("ingredients.json")
    dishes_data = _load_json("canonical_dishes.json")
    rest_data = _load_json("sample_restaurants.json")
    menu_data = _load_json("sample_menu_items.json")

    code_to_ing = seed_ingredients(db, ing_data)
    canon_map = seed_canonical_dishes(db, dishes_data, code_to_ing)
    rest_map = seed_restaurants(db, rest_data)
    inserted_items = seed_menu_items(
        db, menu_data, dishes_data, rest_map, canon_map, code_to_ing
    )

    db.commit()
    return {
        "ingredients": len(code_to_ing),
        "canonical_dishes": len(canon_map),
        "restaurants": len(rest_map),
        "menu_items_inserted": inserted_items,
    }


def main() -> None:
    with SessionLocal() as db:
        summary = run_seed(db)
    print("Seed hoàn tất:", summary)


if __name__ == "__main__":
    main()
