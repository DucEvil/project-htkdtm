"""Đọc lại đánh giá: theo đơn của người mua và danh sách công khai theo món."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.orders.models import Order, OrderItem, OrderStatus
from app.reviews.models import Review
from app.users.models import User

ORDER = "/api/v1/orders/{}/reviews"
ITEM = "/api/v1/menu-items/{}/reviews"


def auth(uid):
    return {} if uid is None else {"Authorization": "Bearer " + create_token(uid, "access")}


@pytest.fixture
def read_api(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        db.add(
            User(
                id=10,
                email="other@example.vn",
                full_name="Khách khác",
                role="customer",
                hashed_password="fixture",
            )
        )
        orders = [
            (1, 1, OrderStatus.COMPLETED, [1, 2]),
            (2, 1, OrderStatus.PENDING, [1]),
            (3, 10, OrderStatus.COMPLETED, [1]),
            (4, 1, OrderStatus.COMPLETED, [5]),
        ]
        for oid, uid, status, _ in orders:
            db.add(
                Order(
                    id=oid,
                    user_id=uid,
                    restaurant_id=1,
                    total=40000,
                    delivery_address="Hà Nội",
                    latitude=21,
                    longitude=105,
                    session_id=uuid4(),
                    idempotency_key=uuid4(),
                    payload_hash="a" * 64,
                    status=status,
                )
            )
        db.flush()
        for oid, _, _, items in orders:
            db.add_all(
                OrderItem(
                    order_id=oid,
                    menu_item_id=mid,
                    quantity=1,
                    snapshot_price=35000 + mid,
                    snapshot_name=f"Món {mid} lúc mua",
                )
                for mid in items
            )
        db.flush()
        db.add_all(
            [
                Review(
                    id=1,
                    order_id=1,
                    menu_item_id=1,
                    user_id=1,
                    rating=4,
                    comment="Vừa miệng",
                    created_at=datetime(2026, 11, 20, 5, tzinfo=UTC),
                ),
                Review(
                    id=2,
                    order_id=1,
                    menu_item_id=2,
                    user_id=1,
                    rating=2,
                    created_at=datetime(2026, 11, 20, 5, tzinfo=UTC),
                ),
                Review(
                    id=3,
                    order_id=3,
                    menu_item_id=1,
                    user_id=10,
                    rating=5,
                    comment="Ngon",
                    is_simulated=True,
                    created_at=datetime(2026, 11, 22, 5, tzinfo=UTC),
                ),
                Review(id=4, order_id=4, menu_item_id=5, user_id=1, rating=3),
            ]
        )
        db.commit()
    yield client


@pytest.mark.parametrize("uid,expected", [(None, 401), (2, 403), (3, 403)])
def test_order_reviews_require_customer(read_api, uid, expected):
    assert read_api.get(ORDER.format(1), headers=auth(uid)).status_code == expected


def test_buyer_reads_own_order_reviews_with_snapshot(read_api):
    response = read_api.get(ORDER.format(1), headers=auth(1))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert [r["menu_item_id"] for r in body] == [1, 2]
    first = body[0]
    assert first["id"] == 1
    assert first["order_id"] == 1
    assert first["snapshot_name"] == "Món 1 lúc mua"
    assert first["snapshot_price"] == 35001
    assert (first["rating"], first["comment"]) == (4, "Vừa miệng")
    assert set(first) == {
        "id",
        "order_id",
        "menu_item_id",
        "snapshot_name",
        "snapshot_price",
        "rating",
        "comment",
        "created_at",
    }


def test_order_without_reviews_returns_empty_list(read_api):
    response = read_api.get(ORDER.format(2), headers=auth(1))
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("order_id", [3, 999])
def test_other_buyer_or_missing_order_is_same_404(read_api, order_id):
    response = read_api.get(ORDER.format(order_id), headers=auth(1))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_order_id_out_of_range_is_validation_error(read_api):
    assert read_api.get(ORDER.format(0), headers=auth(1)).status_code == 422


def test_public_menu_item_reviews_are_anonymous_and_newest_first(read_api):
    response = read_api.get(ITEM.format(1))
    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["offset"], body["limit"]) == (2, 0, 20)
    assert body["average_rating"] == 4.5
    assert [r["id"] for r in body["items"]] == [3, 1]
    assert body["items"][0]["comment"] == "Ngon"
    for review in body["items"]:
        assert set(review) == {"id", "rating", "comment", "created_at"}


def test_public_reviews_paginate_with_full_total(read_api):
    body = read_api.get(ITEM.format(1), params={"offset": 1, "limit": 1}).json()
    assert [r["id"] for r in body["items"]] == [1]
    assert body["total"] == 2
    assert body["average_rating"] == 4.5


def test_item_without_reviews_has_null_average(read_api):
    body = read_api.get(ITEM.format(6)).json()
    assert body == {"items": [], "total": 0, "offset": 0, "limit": 20, "average_rating": None}


@pytest.mark.parametrize("item_id", [2, 3, 999])
def test_hidden_or_missing_item_reviews_return_404(read_api, item_id):
    # Món 2 ngừng bán, món 3 thuộc quán pending: giống quy tắc chi tiết món công khai.
    assert read_api.get(ITEM.format(item_id)).status_code == 404


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_invalid_pagination_is_validation_error(read_api, params):
    assert read_api.get(ITEM.format(1), params=params).status_code == 422


def test_public_restaurants_menu_and_search_include_average_ratings(read_api):
    # Quán 1 có 3 đánh giá thuộc các món của quán: món 1 (4, 5) và món 2 (2) -> TB 3.67.
    # Món 5 thuộc quán khác hoặc chưa công khai; món 6 chưa có đánh giá nào.
    rest_detail = read_api.get("/api/v1/restaurants/1").json()
    assert rest_detail["review_count"] == 3
    assert rest_detail["average_rating"] == 3.67

    rest_list = read_api.get("/api/v1/restaurants/").json()["items"]
    by_id = {entry["id"]: entry for entry in rest_list}
    assert by_id[1]["average_rating"] == 3.67
    assert by_id[1]["review_count"] == 3

    item_detail = read_api.get("/api/v1/menu-items/1").json()
    assert item_detail["average_rating"] == 4.5
    assert item_detail["review_count"] == 2

    item_unrated = read_api.get("/api/v1/menu-items/6").json()
    assert item_unrated["average_rating"] is None
    assert item_unrated["review_count"] == 0

    menu_items = {entry["id"]: entry for entry in read_api.get("/api/v1/restaurants/1/menu").json()}
    assert menu_items[1]["average_rating"] == 4.5
    assert menu_items[1]["review_count"] == 2
    menu_other = {
        entry["id"]: entry
        for entry in read_api.get(
            f"/api/v1/restaurants/{item_unrated['restaurant_id']}/menu"
        ).json()
    }
    assert menu_other[6]["average_rating"] is None
    assert menu_other[6]["review_count"] == 0

    lat, lng = rest_detail["latitude"], rest_detail["longitude"]
    rest_search = {
        entry["id"]: entry
        for entry in read_api.get(
            "/api/v1/search/restaurants", params={"lat": lat, "lng": lng, "radius": 5}
        ).json()["items"]
    }
    assert rest_search[1]["average_rating"] == 3.67
    assert rest_search[1]["review_count"] == 3

    dish_search = {
        entry["id"]: entry
        for entry in read_api.get(
            "/api/v1/search/dishes", params={"lat": lat, "lng": lng, "radius": 5}
        ).json()["items"]
    }
    assert dish_search[1]["average_rating"] == 4.5
    assert dish_search[1]["review_count"] == 2
    assert dish_search[1]["restaurant"]["average_rating"] == 3.67
    assert dish_search[6]["average_rating"] is None
    assert dish_search[6]["review_count"] == 0
