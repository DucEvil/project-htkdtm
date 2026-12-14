"""Import the reviewed ViFoodRec selection from the pinned foods.csv."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.menu.models import CanonicalDish
from app.menu.schemas import CanonicalDishCreate, Choice, SpiceLevel

REGIONS = {"north": "Bắc", "central": "Trung", "south": "Nam"}
MEALS = {"breakfast": "Bữa sáng", "lunch": "Bữa trưa", "dinner": "Bữa tối", "snack": "Ăn vặt"}
REQUIRED = {"food_id", "dish_name", "ingredients", "cooking_method"}


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    food_id: StrictInt = Field(ge=0)
    canonical_dish_id: str | None = Field(pattern=r"^CANON_[0-9]+$")
    region: Literal["north", "central", "south"] | None
    spice_level: SpiceLevel
    method: str = Field(min_length=1, max_length=40)
    ingredients: list[Choice] = Field(min_length=1, max_length=100)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_dataset: Literal["ViFoodRec"]
    version_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    source_file: Literal["Data/Clean Dataset/foods.csv"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    total_mapped_dishes: StrictInt = Field(gt=0)
    mappings: list[Selection]


def _clean(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).split())


def _key(value: str) -> str:
    return _clean(value).casefold()


def _contains(text: str, term: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(_key(term)) + r"(?!\w)", _key(text)))


def _dish(entry: Selection, row: dict[str, str], seeds: dict) -> CanonicalDishCreate:
    name = _clean(row["dish_name"])
    if not _contains(row["cooking_method"], entry.method) or any(
        not _contains(row["ingredients"], ingredient) for ingredient in entry.ingredients
    ):
        raise ValueError(f"food_id={entry.food_id} không khớp nguyên liệu hoặc cách chế biến.")
    labels = ["Độ cay tham khảo"]
    if entry.canonical_dish_id:
        seed = seeds.get(entry.canonical_dish_id)
        if (
            not seed
            or _key(seed["name"]) != _key(name)
            or seed["region"] != entry.region
            or seed["spiciness_level"] != entry.spice_level
        ):
            raise ValueError(f"Liên kết {entry.canonical_dish_id} không khớp danh mục mẫu.")
        name = seed["name"]
        labels.extend(MEALS[meal] for meal in seed["meal_times"])
    return CanonicalDishCreate(
        name=name,
        region=REGIONS[entry.region] if entry.region else "Chưa xác minh",
        method=entry.method,
        spice_level=entry.spice_level,
        ingredients=entry.ingredients,
        labels=labels,
        source_id=f"vifoodrec:{entry.food_id}",
    )


def prepare(source: Path, data_dir: Path) -> tuple[list[CanonicalDishCreate], dict]:
    """Validate the complete input before opening a write transaction."""
    manifest = Manifest.model_validate_json((data_dir / "vifoodrec/mapping.json").read_bytes())
    selection = {item.food_id: item for item in manifest.mappings}
    if len(selection) != len(manifest.mappings) or len(selection) != manifest.total_mapped_dishes:
        raise ValueError("Trùng food_id hoặc sai số món trong mapping.json.")
    seed_data = json.loads((data_dir / "seed/canonical_dishes.json").read_bytes())
    seeds = {item["id"]: item for item in seed_data["canonical_dishes"]}
    if len(seeds) != len(seed_data["canonical_dishes"]):
        raise ValueError("Danh mục mẫu có mã món trùng.")

    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != manifest.sha256:
        raise ValueError("SHA-256 khác mapping.json. Kiểm tra phiên bản và xuống dòng của CSV.")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    fields = reader.fieldnames or []
    if len(set(fields)) != len(fields) or not REQUIRED.issubset(fields):
        raise ValueError("CSV thiếu cột bắt buộc hoặc có tiêu đề trùng.")
    seen_ids: set[int] = set()
    names: Counter[str] = Counter()
    dishes: dict[str, CanonicalDishCreate] = {}
    for row in reader:
        if None in row or None in row.values() or any(not row[key].strip() for key in REQUIRED):
            raise ValueError(f"Dòng CSV {reader.line_num} thiếu dữ liệu hoặc thừa cột.")
        if not re.fullmatch(r"0|[1-9][0-9]*", row["food_id"]):
            raise ValueError(f"food_id không hợp lệ tại dòng CSV {reader.line_num}.")
        food_id = int(row["food_id"])
        if food_id in seen_ids:
            raise ValueError(f"Trùng food_id={food_id} trong CSV.")
        seen_ids.add(food_id)
        key = _key(row["dish_name"])
        names[key] += 1
        if food_id in selection:
            if key in dishes:
                raise ValueError(f"Nhiều công thức được chọn cho cùng tên món: {key}.")
            dishes[key] = _dish(selection[food_id], row, seeds)

    missing = selection.keys() - seen_ids
    if missing:
        raise ValueError(f"CSV thiếu food_id đã chọn: {sorted(missing)}.")
    return list(dishes.values()), {
        "version_commit": manifest.version_commit,
        "sha256": digest,
        "input_rows": len(seen_ids),
        "unique_names": len(names),
        "duplicate_name_groups": sum(n > 1 for n in names.values()),
        "selected": len(dishes),
        "not_selected": len(seen_ids) - len(dishes),
        "unknown_region": sum(item.region is None for item in selection.values()),
    }


def import_records(db: Session, records: list[CanonicalDishCreate], *, dry_run: bool) -> dict:
    """Insert only new dishes. The caller owns the transaction."""
    existing = db.scalars(select(CanonicalDish)).all()
    by_source = {dish.source_id: dish for dish in existing if dish.source_id}
    by_name = {_key(dish.name) for dish in existing}
    new = []
    for record in records:
        if not record.source_id:
            raise ValueError("Thiếu mã nguồn ViFoodRec.")
        current = by_source.get(record.source_id)
        values = record.model_dump()
        if current:
            if current.is_simulated or any(getattr(current, k) != v for k, v in values.items()):
                raise ValueError(f"{record.source_id} đã thay đổi. Cần đối chiếu thủ công.")
            continue
        if _key(record.name) in by_name:
            raise ValueError(f"Tên món đã có mã nguồn khác: {record.name}.")
        dish = CanonicalDish(**values, is_simulated=False)
        new.append(dish)
        by_source[record.source_id] = dish
        by_name.add(_key(record.name))
    if not dry_run:
        db.add_all(new)
        db.flush()
    return {
        "dry_run": dry_run,
        "new": len(new),
        "created": 0 if dry_run else len(new),
        "unchanged": len(records) - len(new),
        "canonical_ids": {r.source_id: by_source[r.source_id].id for r in records},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nạp danh mục ViFoodRec đã đối chiếu")
    parser.add_argument("input", type=Path, help="Đường dẫn đến foods.csv")
    parser.add_argument("--dry-run", action="store_true", help="Kiểm tra, không ghi cơ sở dữ liệu")
    args = parser.parse_args(argv)
    try:
        records, report = prepare(args.input, settings.DATA_DIR)
        with SessionLocal.begin() as db:
            report.update(import_records(db, records, dry_run=args.dry_run))
    except ValidationError as exc:
        print(f"Dữ liệu không hợp lệ: {exc.errors(include_input=False)[0]}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        print(f"Không thể nhập ViFoodRec: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Không ghi được danh mục. Kiểm tra kết nối, migration và mã trùng.", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
