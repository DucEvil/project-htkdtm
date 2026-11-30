"""Tài nguyên ảnh đóng gói và việc cập nhật không ghi đè ảnh đã chọn."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.menu.images import ILLUSTRATION_URLS, illustration_for
from app.menu.models import CanonicalDish, MenuItem
from app.menu.schemas import MenuItemCreate
from app.restaurants.models import Restaurant
from scripts.assign_menu_images import assign_images


def test_packaged_illustration_paths_are_accepted():
    assert len(ILLUSTRATION_URLS) == 8
    for url in ILLUSTRATION_URLS:
        value = MenuItemCreate(canonical_dish_id=1, name="Món", price=10000, image_url=url)
        assert value.image_url == url


@pytest.mark.parametrize(
    "url",
    [
        "/images/dishes/../private.jpg",
        "//evil.example/image.jpg",
        "/images/dishes/rice-illustration.jpg?redirect=evil",
        "/other/image.jpg",
    ],
)
def test_arbitrary_relative_paths_are_not_accepted(url):
    with pytest.raises(ValueError):
        MenuItemCreate(canonical_dish_id=1, name="Món", price=10000, image_url=url)


def test_assignment_preserves_existing_images_and_nonlocal_records():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Restaurant(id=1, name="Quán", address="Hà Nội", latitude=21, longitude=105))
        db.add_all(
            [
                CanonicalDish(
                    id=1,
                    name="Local",
                    region="Bắc",
                    method="Nấu",
                    source_id="local:hanoi:v1:test",
                    is_simulated=True,
                ),
                CanonicalDish(id=2, name="Other", region="Bắc", method="Nấu"),
            ]
        )
        db.flush()
        for item_id, dish, simulated, image in [
            (1, 1, True, None),
            (2, 1, True, "https://example.vn/custom.jpg"),
            (3, 1, False, None),
            (4, 2, True, None),
        ]:
            db.add(
                MenuItem(
                    id=item_id,
                    name="Bún chả",
                    price=40000,
                    restaurant_id=1,
                    canonical_dish_id=dish,
                    is_simulated=simulated,
                    image_url=image,
                )
            )
        db.commit()
        assert assign_images(db) == 1
        db.commit()
        assert db.get(MenuItem, 1).image_url == illustration_for("Bún chả")
        assert db.get(MenuItem, 2).image_url == "https://example.vn/custom.jpg"
        assert db.get(MenuItem, 3).image_url is None
        assert db.get(MenuItem, 4).image_url is None
        assert assign_images(db) == 0
    engine.dispose()
