"""Bổ sung ảnh minh họa cho món local đang thiếu ảnh, giữ ảnh đã được người dùng thêm."""

import sqlite3
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import SessionLocal, engine
from app.menu.images import illustration_for
from app.menu.models import CanonicalDish, MenuItem
from scripts.seed_hanoi import ROOT


def assign_images(db: Session) -> int:
    items = db.scalars(
        select(MenuItem)
        .join(MenuItem.canonical_dish)
        .where(
            MenuItem.is_simulated.is_(True),
            CanonicalDish.source_id.like("local:hanoi:v1:%"),
            or_(MenuItem.image_url.is_(None), MenuItem.image_url == ""),
        )
    ).all()
    for item in items:
        item.image_url = illustration_for(item.name)
    return len(items)


def main():
    if engine.url.get_backend_name() != "sqlite" or engine.url.database in (None, ":memory:"):
        raise ValueError("Chỉ bổ sung ảnh vào SQLite local.")
    folder = ROOT / ".runtime/local"
    folder.mkdir(parents=True, exist_ok=True)
    backup = folder / f"before-menu-images-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    with sqlite3.connect(engine.url.database) as original, sqlite3.connect(backup) as copy:
        original.backup(copy)
    with SessionLocal.begin() as db:
        count = assign_images(db)
    print("Illustration images assigned:", count)
    print("Database backup:", backup)


if __name__ == "__main__":
    main()
