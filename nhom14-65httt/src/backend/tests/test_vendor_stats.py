"""Thống kê quán của vendor: phân quyền, cô lập quán, khoảng ngày giờ Việt Nam và số liệu."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.orders.models import Order, OrderItem, OrderStatus
from app.reviews.models import Review

PATH = "/api/v1/vendor/stats"


def auth(uid):
    return {} if uid is None else {"Authorization": "Bearer " + create_token(uid, "access")}


def utc(*args):
    return datetime(*args, tzinfo=UTC)


@pytest.fixture
def stats_api(menu_api):
    """Thời điểm hiện tại của fixture: 2026-11-26 03:00 UTC (10:00 giờ Việt Nam)."""
    client, engine = menu_api
    orders = [
        # id, restaurant, status, total, created_at, simulated, [(menu_item, qty, price)]
        (1, 1, OrderStatus.COMPLETED, 80000, utc(2026, 11, 25, 2), False, [(1, 2, 40000)]),
        # 17:30 UTC ngày 25 là 00:30 ngày 26 giờ Việt Nam.
        (2, 1, OrderStatus.COMPLETED, 40000, utc(2026, 11, 25, 17, 30), False, [(2, 1, 40000)]),
        (3, 1, OrderStatus.CANCELLED, 200000, utc(2026, 11, 26, 1), False, [(1, 5, 40000)]),
        (4, 1, OrderStatus.PENDING, 40000, utc(2026, 11, 26, 2), True, [(1, 1, 40000)]),
        (5, 1, OrderStatus.REJECTED, 40000, utc(2026, 11, 24, 5), False, [(1, 1, 40000)]),
        (6, 2, OrderStatus.COMPLETED, 40000, utc(2026, 11, 25, 5), False, [(3, 1, 40000)]),
        (7, 1, OrderStatus.COMPLETED, 120000, utc(2026, 9, 1, 5), False, [(1, 3, 40000)]),
    ]
    with Session(engine) as db:
        for oid, rid, status, total, created_at, simulated, _ in orders:
            db.add(
                Order(
                    id=oid,
                    user_id=1,
                    restaurant_id=rid,
                    status=status,
                    total=total,
                    delivery_address="Hà Nội",
                    latitude=21,
                    longitude=105,
                    session_id=uuid4(),
                    idempotency_key=uuid4(),
                    payload_hash="a" * 64,
                    is_simulated=simulated,
                    created_at=created_at,
                )
            )
        db.flush()
        for oid, *_, items in orders:
            db.add_all(
                OrderItem(
                    order_id=oid,
                    menu_item_id=mid,
                    quantity=qty,
                    snapshot_price=price,
                    snapshot_name=f"Món {mid} lúc mua",
                )
                for mid, qty, price in items
            )
        db.flush()
        db.add_all(
            [
                Review(order_id=1, menu_item_id=1, user_id=1, rating=4),
                Review(order_id=2, menu_item_id=2, user_id=1, rating=5),
                Review(order_id=6, menu_item_id=3, user_id=1, rating=1),
            ]
        )
        db.commit()
    yield client


@pytest.mark.parametrize("uid,expected", [(None, 401), (1, 403), (3, 403)])
def test_stats_requires_vendor_role(stats_api, uid, expected):
    assert stats_api.get(PATH, headers=auth(uid)).status_code == expected


def test_vendor_without_restaurant_gets_404(stats_api):
    assert stats_api.get(PATH, headers=auth(5)).status_code == 404


def test_default_range_is_last_30_days_in_vietnam_time(stats_api):
    response = stats_api.get(PATH, headers=auth(2))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["restaurant_id"] == 1
    assert (body["from_date"], body["to_date"]) == ("2026-10-28", "2026-11-26")
    assert body["timezone"] == "Asia/Ho_Chi_Minh"
    assert len(body["daily"]) == 30


def test_counts_revenue_and_rates_for_own_restaurant(stats_api):
    body = stats_api.get(PATH, headers=auth(2)).json()
    assert body["total_orders"] == 5
    assert body["simulated_orders"] == 1
    assert body["orders_by_status"] == {
        "pending": 1,
        "confirmed": 0,
        "preparing": 0,
        "delivering": 0,
        "completed": 2,
        "cancelled": 1,
        "rejected": 1,
    }
    assert body["completed_revenue"] == 120000
    assert body["average_completed_order_value"] == 60000
    assert body["completion_rate"] == 0.5


def test_top_items_only_count_completed_orders(stats_api):
    body = stats_api.get(PATH, headers=auth(2)).json()
    assert body["top_items"] == [
        {"menu_item_id": 1, "name": "Món 1 lúc mua", "quantity": 2, "revenue": 80000},
        {"menu_item_id": 2, "name": "Món 2 lúc mua", "quantity": 1, "revenue": 40000},
    ]


def test_reviews_are_scoped_to_restaurant_and_range(stats_api):
    body = stats_api.get(PATH, headers=auth(2)).json()
    assert body["reviews"] == {"count": 2, "average_rating": 4.5}


def test_daily_buckets_use_vietnam_date(stats_api):
    daily = {d["date"]: d for d in stats_api.get(PATH, headers=auth(2)).json()["daily"]}
    assert daily["2026-11-24"] == {
        "date": "2026-11-24",
        "orders": 1,
        "completed_orders": 0,
        "revenue": 0,
    }
    assert daily["2026-11-25"]["orders"] == 1
    assert daily["2026-11-25"]["revenue"] == 80000
    assert daily["2026-11-26"] == {
        "date": "2026-11-26",
        "orders": 3,
        "completed_orders": 1,
        "revenue": 40000,
    }
    assert daily["2026-10-28"]["orders"] == 0


def test_members_of_same_restaurant_share_stats_and_other_restaurant_is_isolated(stats_api):
    assert stats_api.get(PATH, headers=auth(7)).json()["total_orders"] == 5
    other = stats_api.get(PATH, headers=auth(4)).json()
    assert other["restaurant_id"] == 2
    assert other["total_orders"] == 1
    assert other["completed_revenue"] == 40000
    assert other["reviews"] == {"count": 1, "average_rating": 1.0}


def test_explicit_range_includes_older_orders(stats_api):
    body = stats_api.get(
        PATH, headers=auth(2), params={"from_date": "2026-09-01", "to_date": "2026-09-30"}
    ).json()
    assert body["total_orders"] == 1
    assert body["completed_revenue"] == 120000
    assert body["completion_rate"] == 1.0
    assert body["reviews"] == {"count": 0, "average_rating": None}


def test_only_from_date_spans_default_length(stats_api):
    body = stats_api.get(PATH, headers=auth(2), params={"from_date": "2026-11-01"}).json()
    assert (body["from_date"], body["to_date"]) == ("2026-11-01", "2026-11-30")


def test_empty_range_returns_zeros_and_nulls(stats_api):
    body = stats_api.get(
        PATH, headers=auth(2), params={"from_date": "2026-01-01", "to_date": "2026-01-01"}
    ).json()
    assert body["total_orders"] == 0
    assert body["completed_revenue"] == 0
    assert body["average_completed_order_value"] is None
    assert body["completion_rate"] is None
    assert body["top_items"] == []
    assert body["daily"] == [
        {"date": "2026-01-01", "orders": 0, "completed_orders": 0, "revenue": 0}
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"from_date": "2026-11-26", "to_date": "2026-11-25"},
        {"from_date": "2026-01-01", "to_date": "2026-04-03"},
    ],
)
def test_invalid_range_is_rejected(stats_api, params):
    response = stats_api.get(PATH, headers=auth(2), params=params)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_DATE_RANGE"


def test_maximum_range_is_accepted(stats_api):
    response = stats_api.get(
        PATH, headers=auth(2), params={"from_date": "2026-01-01", "to_date": "2026-04-02"}
    )
    assert response.status_code == 200
    assert len(response.json()["daily"]) == 92


def test_malformed_date_is_validation_error(stats_api):
    assert stats_api.get(PATH, headers=auth(2), params={"to_date": "26/11/2026"}).status_code == 422
