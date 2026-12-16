"""Sau khi nhập, API chỉ cần cơ sở dữ liệu để nhận diện thực đơn tham khảo."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.menu.models import CanonicalDish, MenuItem
from app.restaurants.models import Restaurant
from app.restaurants.public_menus import Catalog, read_catalog
from app.restaurants.service import is_open
from scripts.import_hanoi_menus import category_metadata, import_menus


def test_category_metadata_only_sets_known_attributes():
    assert category_metadata("  BÚN BÒ   Huế ") == ("Trung", "nấu")
    assert category_metadata("bánh mì trứng") == ("Chưa xác minh", "kẹp")
    assert category_metadata("món mới") == ("Chưa xác minh", "Chưa xác minh")


def test_menu_reference_survives_removing_input_file(restaurant_api, tmp_path):
    client, engine = restaurant_api
    source = "https://food.be.com.vn/ha-noi/quan-1"
    hours = ["09:30-14:45", "17:30-22:45"]
    data = Catalog(
        collected_on="2026-12-15",
        restaurants=[
            {
                "name": "Bếp thử nghiệm",
                "address": "Hà Nội",
                "latitude": 21.01,
                "longitude": 105.8255,
                "hours": hours,
                "source": source,
                "menu": [
                    {
                        "name": "Bánh mì trứng",
                        "category": "Bánh mì",
                        "price": 25000,
                        "ingredients": ["bánh mì", "trứng"],
                    }
                ],
            }
        ],
    )
    path = tmp_path / "input.json"
    path.write_text(data.model_dump_json(), encoding="utf-8")
    with Session(engine, autoflush=False) as db, db.begin():
        db.add(CanonicalDish(name="Bánh mì", method="Nướng", region="Bắc"))
        db.flush()
        counts = import_menus(db, read_catalog(path))
        assert counts == dict(restaurants=1, menu_items=1, ingredients=2, canonical_dishes=0)
        assert not any(import_menus(db, read_catalog(path)).values())
    path.unlink()

    with Session(engine) as db:
        restaurant = db.scalars(select(Restaurant).where(Restaurant.name == "Bếp thử nghiệm")).one()
        assert not restaurant.accepting_orders and not restaurant.is_simulated
        assert not restaurant.memberships
        assert not db.scalars(select(MenuItem)).one().ingredients_verified
        assert not is_open(restaurant, datetime(2026, 12, 15, 9, tzinfo=UTC))
        assert is_open(restaurant, datetime(2026, 12, 15, 12, tzinfo=UTC))

    for term in ("bánh mỳ", "banh mi", "BÁNH MÌ"):
        response = client.get(
            "/api/v1/search/dishes", params={"q": term, "lat": 21.01, "lng": 105.8255}
        )
        assert response.status_code == 200
        (dish,) = response.json()["items"]
        assert dish["price"] == 25000
        assert {i["name"] for i in dish["ingredients"]} == {"bánh mì", "trứng"}
        assert not dish["restaurant"]["can_receive_orders"]
        assert dish["restaurant"]["reference"] == {
            "source": source,
            "hours": hours,
            "collected_on": "2026-12-15",
        }

    with Session(engine) as db, db.begin():
        branch = db.scalars(select(Restaurant).where(Restaurant.name == "Bếp thử nghiệm")).one()
        branch.accepting_orders = True
        branch.opens_at = branch.closes_at = "00:00"
        assert is_open(branch, datetime(2026, 12, 15, 9, tzinfo=UTC))
        rid = branch.id

    visible = client.get(f"/api/v1/restaurants/{rid}").json()
    assert visible["can_receive_orders"]
    with Session(engine) as db:
        assert db.get(Restaurant, rid).menu_reference["source"] == source
