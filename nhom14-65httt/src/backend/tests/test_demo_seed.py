"""Seed phải có thể chạy lại và bảo toàn dữ liệu người dùng đã sửa."""

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.menu.models import CanonicalDish, MenuItem, MenuItemIngredient
from app.restaurants.models import Restaurant, RestaurantMembership
from app.users.models import User
from scripts.seed import seed_demo


def test_seed_counts_rerun_preserves_edits_and_admin():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        admin = User(
            email="admin@viviet.local",
            full_name="Admin",
            role="admin",
            hashed_password="existing-hash",
            is_simulated=False,
        )
        db.add(admin)
        db.commit()
        first = seed_demo(db, "test-demo-password")
        db.commit()
        assert first["restaurants"] == first["users"] == first["dishes"] == 20
        assert first["menu_items"] == 200
        assert db.scalar(select(func.count()).select_from(RestaurantMembership)) == 20
        for restaurant in db.scalars(select(Restaurant)):
            assert restaurant.is_simulated and restaurant.status == "approved"
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(MenuItem)
                    .where(MenuItem.restaurant_id == restaurant.id)
                )
                == 10
            )
        assert db.scalar(select(func.count()).select_from(MenuItemIngredient)) >= 800
        edited = db.scalar(select(MenuItem).order_by(MenuItem.id))
        edited.price = 67000
        edited.image_url = "https://example.vn/photo.jpg"
        owner = db.scalar(select(User).where(User.email == "demo.vendor01@viviet.local"))
        owner.hashed_password = "changed-by-user"
        db.commit()
        assert not any(seed_demo(db, "different-demo-password").values())
        db.commit()
        assert edited.price == 67000 and edited.image_url == "https://example.vn/photo.jpg"
        assert owner.hashed_password == "changed-by-user"
        assert admin.role == "admin" and admin.hashed_password == "existing-hash"
        assert db.scalar(select(func.count()).select_from(CanonicalDish)) == 20
    engine.dispose()


def test_seed_collision_rolls_back_without_promoting_existing_user():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(
            User(
                email="demo.vendor01@viviet.local",
                full_name="Existing",
                hashed_password="hash",
                is_simulated=False,
            )
        )
        db.commit()
        with pytest.raises(ValueError, match="không thuộc bộ demo"), db.begin():
            seed_demo(db, "test-demo-password")
        assert db.scalar(select(func.count()).select_from(CanonicalDish)) == 0
        assert db.scalar(select(func.count()).select_from(MenuItem)) == 0
        assert db.scalar(select(User.role)) == "customer"
    engine.dispose()
