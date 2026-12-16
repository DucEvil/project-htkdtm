"""Bảo toàn dữ liệu ngoài bộ cũ và không tái sử dụng ID của JWT/giỏ cũ."""

import json
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.menu.models import CanonicalDish, MenuItem
from app.orders.models import Order, OrderItem, OrderStatusHistory
from app.restaurants.models import Restaurant
from app.users.models import User
from scripts.hanoi_recipes import RECIPES
from scripts.seed import seed_demo
from scripts.seed_hanoi import DATA, purge_legacy, seed_hanoi


@pytest.fixture
def seeded_db():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_fk(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                User(id=1, email="keep@example.vn", full_name="Khách", hashed_password="keep"),
                User(
                    id=2,
                    email="admin@viviet.local",
                    full_name="Admin",
                    role="admin",
                    hashed_password="keep-admin",
                    is_simulated=True,
                ),
            ]
        )
        db.add(Restaurant(id=1, name="Quán giữ lại", address="Hà Nội", latitude=21, longitude=105))
        seed_demo(db, "legacy-test-password")
        db.commit()
        yield db
    engine.dispose()


def test_replace_preserves_users_admin_and_does_not_reuse_ids(seeded_db):
    db = seeded_db
    records = json.loads(DATA.read_text(encoding="utf-8"))["restaurants"][:2]
    old_menu = db.scalar(select(MenuItem).order_by(MenuItem.id))
    order = Order(
        user_id=1,
        restaurant_id=old_menu.restaurant_id,
        total=old_menu.price,
        delivery_address="Địa chỉ giao thử nghiệm",
        latitude=21,
        longitude=105,
        session_id=uuid4(),
        idempotency_key=uuid4(),
        payload_hash="a" * 64,
        is_simulated=False,
    )
    order.items = [
        OrderItem(
            menu_item_id=old_menu.id,
            quantity=1,
            snapshot_name=old_menu.name,
            snapshot_price=old_menu.price,
        )
    ]
    db.add(order)
    db.flush()
    db.add(OrderStatusHistory(order_id=order.id, status="pending", actor_id=1))
    db.commit()
    floors = {
        model.__tablename__: db.scalar(select(func.max(model.id))) or 0
        for model in (User, Restaurant, CanonicalDish, MenuItem)
    }
    db.commit()
    with db.begin():
        removed = purge_legacy(db)
        created, accounts = seed_hanoi(db, records, floors)
    assert removed["orders"] == 1 and removed["restaurants"] == 20
    assert removed["users"] == 20 and removed["menu_items"] == 200
    assert created["restaurants"] == created["users"] == 2
    assert created["menu_items"] == 16 and len(accounts) == 2
    assert db.get(User, 1).hashed_password == "keep"
    assert db.get(User, 2).hashed_password == "keep-admin"
    assert db.get(Restaurant, 1).name == "Quán giữ lại"
    assert not db.scalar(select(User).where(User.email.like("demo.vendor%@viviet.local")))
    assert all(
        uid > floors["users"]
        for uid in db.scalars(select(User.id).where(User.email.like("hanoi.vendor%@viviet.local")))
    )
    new_item = db.scalar(select(MenuItem).order_by(MenuItem.id))
    assert new_item.id > floors["menu_items"] and not new_item.ingredients_verified
    new_item.name = "Tên đã sửa"
    new_item.price = 87000
    db.commit()
    created, accounts = seed_hanoi(db, records)
    db.commit()
    assert not any(created.values()) and accounts == []
    assert new_item.name == "Tên đã sửa" and new_item.price == 87000


def test_seed_ingredients_cover_both_sizes_and_preserve_changes(seeded_db, monkeypatch):
    db = seeded_db
    records = json.loads(DATA.read_text(encoding="utf-8"))["restaurants"]
    monkeypatch.setattr("scripts.seed_hanoi.hash_password", lambda _: "test")
    created, _ = seed_hanoi(db, records)
    db.commit()
    assert created["menu_items"] == 116
    dishes = db.scalars(
        select(CanonicalDish).where(CanonicalDish.source_id.startswith("local:hanoi:v1:"))
    ).all()
    assert len(dishes) == len(RECIPES) == 58
    for dish in dishes:
        recipe = RECIPES[dish.name.split(" · local ")[0]]
        assert dish.method == recipe.method
        assert dish.region == recipe.region
        assert dish.spice_level == recipe.spice_level
        assert len(dish.menu_items) == 2
        for item in dish.menu_items:
            assert item.is_simulated and not item.ingredients_verified
            assert {link.ingredient.name for link in item.ingredient_links} == set(recipe.names)
            assert 0 < len(item.ingredient_links) == len(recipe.names)
    item = dishes[0].menu_items[0]
    item.ingredient_links = item.ingredient_links[:1]
    item.ingredients_verified = True
    db.commit()
    created, _ = seed_hanoi(db, records)
    db.commit()
    assert not any(created.values())
    assert len(item.ingredient_links) == 1 and item.ingredients_verified


def test_collision_rolls_back_purge(seeded_db):
    db = seeded_db
    db.add(
        User(
            email="hanoi.vendor001@viviet.local",
            full_name="Existing",
            hashed_password="keep",
            is_simulated=False,
        )
    )
    db.commit()
    records = json.loads(DATA.read_text(encoding="utf-8"))["restaurants"][:1]
    with pytest.raises(ValueError), db.begin():
        purge_legacy(db)
        seed_hanoi(db, records)
    assert db.scalar(select(func.count()).select_from(Restaurant)) == 21
    assert db.scalar(select(func.count()).select_from(MenuItem)) == 200
