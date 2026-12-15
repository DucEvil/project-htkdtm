"""Nhập công thức tự nấu từ bản foods.csv đã chốt, độc lập với danh mục quán."""

import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.recipes.ingredients import clean, parse_ingredients
from app.recipes.models import Recipe

FIELDS = {"food_id", "dish_name", "ingredients", "cooking_method", "cooking_time", "serving_size"}
UNITS = {"muỗnguỗng": "muỗng", "muỗngl": "ml", "muỗngiếng": "miếng", "muỗnguông": "muỗng"}


def _units(value: str) -> str:
    return re.sub(
        r"(?:muỗnguỗng|muỗngl|muỗngiếng|muỗnguông)\b",
        lambda m: UNITS[m[0].lower()],
        value,
        flags=re.IGNORECASE,
    )


def read_recipes(path: Path, manifest: Path) -> list[Recipe]:
    digest = json.loads(manifest.read_bytes())["sha256"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("SHA-256 của foods.csv khác bản ViFoodRec đã chốt.")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if not FIELDS.issubset(reader.fieldnames or []):
        raise ValueError("CSV thiếu cột công thức.")
    recipes = []
    seen = set()
    for row in reader:
        food_id = int(row["food_id"])
        name = clean(row["dish_name"])
        minutes = int(row["cooking_time"])
        servings = int(row["serving_size"].split()[0])
        lines, terms = parse_ingredients(_units(row["ingredients"]))
        method = _units(row["cooking_method"])
        steps = [s.strip() for s in re.split(r"(?<=[.!?]),\s*|\n+", method) if s.strip()]
        if (
            food_id in seen
            or food_id < 0
            or not 0 < len(name) <= 180
            or minutes < 1
            or servings < 1
            or not terms
            or not steps
        ):
            raise ValueError(f"Công thức không hợp lệ tại food_id={food_id}.")
        seen.add(food_id)
        recipes.append(
            Recipe(
                food_id=food_id,
                name=name,
                minutes=minutes,
                servings=servings,
                ingredients=lines,
                terms=terms,
                steps=steps,
            )
        )
    return recipes


def import_recipes(db: Session, recipes: list[Recipe], *, dry_run: bool) -> dict:
    existing = set(db.scalars(select(Recipe.food_id)))
    pending = [row for row in recipes if row.food_id not in existing]
    if not dry_run:
        db.add_all(pending)
        db.flush()
    return {
        "recipes": len(recipes),
        "existing": len(recipes) - len(pending),
        "new": len(pending),
        "created": 0 if dry_run else len(pending),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        recipes = read_recipes(args.source, settings.DATA_DIR / "vifoodrec/mapping.json")
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
    with SessionLocal.begin() as db:
        result = import_recipes(db, recipes, dry_run=args.dry_run)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
