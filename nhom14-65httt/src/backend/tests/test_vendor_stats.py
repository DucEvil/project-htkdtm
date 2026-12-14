"""Thống kê quán của vendor: phân quyền, cô lập quán, khoảng ngày giờ Việt Nam và số liệu."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.menu.models import MenuItem
from app.orders.models import Order, OrderItem, OrderStatus
from app.reviews.models import Review
from app.vendor import stats as vendor_stats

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


def _seed_order(
    db: Session,
    *,
    order_id: int,
    restaurant_id: int,
    status: OrderStatus,
    created_at: datetime,
    items: list[tuple[int, int, int, str]],
    is_simulated: bool = False,
) -> None:
    total = sum(qty * price for _mid, qty, price, _name in items)
    db.add(
        Order(
            id=order_id,
            user_id=1,
            restaurant_id=restaurant_id,
            status=status,
            total=total,
            delivery_address="Hà Nội",
            latitude=21,
            longitude=105,
            session_id=uuid4(),
            idempotency_key=uuid4(),
            payload_hash="b" * 64,
            is_simulated=is_simulated,
            created_at=created_at,
        )
    )
    db.flush()
    db.add_all(
        OrderItem(
            order_id=order_id,
            menu_item_id=mid,
            quantity=qty,
            snapshot_price=price,
            snapshot_name=name,
        )
        for mid, qty, price, name in items
    )


def test_top_items_uses_latest_chronological_snapshot_not_lexical_max(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        # Cố tình đảo thứ tự order_id và tên từ điển ngược với thứ tự thời gian created_at.
        _seed_order(
            db,
            order_id=30,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 20, 4),
            items=[(1, 2, 40000, "Z-old")],
        )
        _seed_order(
            db,
            order_id=10,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 22, 4),
            items=[(1, 3, 45000, "M-middle")],
        )
        _seed_order(
            db,
            order_id=20,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 25, 4),
            items=[(1, 1, 50000, "A-latest")],
        )
        db.commit()

    response = client.get(PATH, headers=auth(2))
    assert response.status_code == 200
    assert response.json()["top_items"] == [
        {"menu_item_id": 1, "name": "A-latest", "quantity": 6, "revenue": 265000}
    ]


def test_top_items_breaks_equal_timestamp_ties_by_order_id_desc(menu_api):
    client, engine = menu_api
    same_time = utc(2026, 11, 25, 5, 0, 0)
    with Session(engine) as db:
        # Chèn order_id lớn trước với tên từ điển nhỏ hơn để xác minh tie-break Order.id DESC.
        _seed_order(
            db,
            order_id=200,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=same_time,
            items=[(1, 2, 50000, "A-higher-order-id")],
        )
        _seed_order(
            db,
            order_id=100,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=same_time,
            items=[(1, 3, 40000, "Z-lower-order-id")],
        )
        db.commit()

    response = client.get(PATH, headers=auth(2))
    assert response.status_code == 200
    assert response.json()["top_items"] == [
        {"menu_item_id": 1, "name": "A-higher-order-id", "quantity": 5, "revenue": 220000}
    ]


def test_top_items_excludes_ineligible_newer_snapshots_and_other_restaurants(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        _seed_order(
            db,
            order_id=10,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 20, 4),
            items=[(1, 2, 40000, "A-eligible-completed")],
        )
        ineligible = [
            (11, OrderStatus.CANCELLED, utc(2026, 11, 25, 4), "Z-cancelled"),
            (12, OrderStatus.REJECTED, utc(2026, 11, 25, 5), "Z-rejected"),
            (13, OrderStatus.PENDING, utc(2026, 11, 25, 6), "Z-pending"),
            (14, OrderStatus.CONFIRMED, utc(2026, 11, 25, 7), "Z-confirmed"),
            (15, OrderStatus.DELIVERING, utc(2026, 11, 25, 8), "Z-delivering"),
            (16, OrderStatus.COMPLETED, utc(2026, 11, 26, 5), "Z-after-range"),
        ]
        for oid, status, created_at, snap in ineligible:
            _seed_order(
                db,
                order_id=oid,
                restaurant_id=1,
                status=status,
                created_at=created_at,
                items=[(1, 4, 50000, snap)],
            )
        # Đơn hoàn tất hợp lệ của quán 2 không được lọt vào thống kê quán 1.
        _seed_order(
            db,
            order_id=17,
            restaurant_id=2,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 25, 9),
            items=[(3, 9, 60000, "Z-other-restaurant")],
        )
        db.commit()

    response = client.get(
        PATH,
        headers=auth(2),
        params={"from_date": "2026-11-01", "to_date": "2026-11-25"},
    )
    assert response.status_code == 200
    assert response.json()["top_items"] == [
        {"menu_item_id": 1, "name": "A-eligible-completed", "quantity": 2, "revenue": 80000}
    ]


def test_top_items_respects_vietnam_date_boundaries(menu_api):
    client, engine = menu_api
    # Khoảng 2026-11-20..2026-11-25 giờ VN tương ứng [2026-11-19 17:00 UTC, 2026-11-25 17:00 UTC).
    with Session(engine) as db:
        _seed_order(
            db,
            order_id=1,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 19, 16, 59, 59),
            items=[(1, 10, 40000, "Before-lower")],
        )
        _seed_order(
            db,
            order_id=2,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 19, 17, 0, 0),
            items=[(1, 2, 40000, "Z-at-lower")],
        )
        _seed_order(
            db,
            order_id=3,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 25, 16, 59, 59),
            items=[(1, 3, 45000, "A-before-upper")],
        )
        _seed_order(
            db,
            order_id=4,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 25, 17, 0, 0),
            items=[(1, 20, 50000, "Z-at-upper")],
        )
        db.commit()

    response = client.get(
        PATH,
        headers=auth(2),
        params={"from_date": "2026-11-20", "to_date": "2026-11-25"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_orders"] == 2
    assert body["completed_revenue"] == 215000
    assert body["top_items"] == [
        {"menu_item_id": 1, "name": "A-before-upper", "quantity": 5, "revenue": 215000}
    ]


def test_top_items_keeps_historical_snapshot_after_menu_rename_or_unavailable(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        _seed_order(
            db,
            order_id=1,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 24, 5),
            items=[(1, 2, 40000, "Phở bò phiên bản cũ")],
        )
        menu_item = db.get(MenuItem, 1)
        assert menu_item is not None
        menu_item.name = "Phở bò tên mới nhất"
        menu_item.is_available = False
        db.commit()

    response = client.get(PATH, headers=auth(2))
    assert response.status_code == 200
    assert response.json()["top_items"] == [
        {"menu_item_id": 1, "name": "Phở bò phiên bản cũ", "quantity": 2, "revenue": 80000}
    ]


def test_top_items_preserves_top5_ordering_ties_aggregates_and_simulated_orders(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        db.add_all(
            [
                MenuItem(
                    id=mid,
                    restaurant_id=1,
                    canonical_dish_id=1,
                    name=f"Món danh mục {mid}",
                    price=30000,
                    is_available=True,
                )
                for mid in (101, 102, 103, 104)
            ]
        )
        db.flush()
        _seed_order(
            db,
            order_id=1,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 20, 4),
            items=[(1, 4, 40000, "Z-item-1-old"), (101, 2, 30000, "Z-item-101-old")],
        )
        _seed_order(
            db,
            order_id=2,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 25, 4),
            items=[(1, 3, 50000, "A-item-1-new")],
            is_simulated=True,
        )
        _seed_order(
            db,
            order_id=3,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 24, 4),
            items=[
                (2, 5, 45000, "Món 2"),
                (101, 3, 35000, "A-item-101-new"),
                (102, 4, 25000, "Món 102"),
                (103, 3, 20000, "Món 103"),
                (104, 1, 10000, "Món 104 ngoài Top 5"),
            ],
        )
        db.commit()

    response = client.get(PATH, headers=auth(2))
    assert response.status_code == 200
    body = response.json()
    assert body["simulated_orders"] == 1
    assert body["completed_revenue"] == 870000
    assert body["top_items"] == [
        {"menu_item_id": 1, "name": "A-item-1-new", "quantity": 7, "revenue": 310000},
        {"menu_item_id": 2, "name": "Món 2", "quantity": 5, "revenue": 225000},
        {"menu_item_id": 101, "name": "A-item-101-new", "quantity": 5, "revenue": 165000},
        {"menu_item_id": 102, "name": "Món 102", "quantity": 4, "revenue": 100000},
        {"menu_item_id": 103, "name": "Món 103", "quantity": 3, "revenue": 60000},
    ]


def test_build_stats_executes_single_top_items_query_and_compiles_for_postgresql(menu_api):
    _client, engine = menu_api
    with Session(engine) as db:
        db.add_all(
            [
                MenuItem(
                    id=mid,
                    restaurant_id=1,
                    canonical_dish_id=1,
                    name=f"Món {mid}",
                    price=30000,
                    is_available=True,
                )
                for mid in (101, 102, 103, 104)
            ]
        )
        db.flush()
        _seed_order(
            db,
            order_id=1,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 24, 4),
            items=[(1, 2, 40000, "Z-1"), (2, 1, 40000, "Món 2")],
        )
        db.commit()

    def _run_and_capture() -> tuple[list[str], list]:
        sql_statements: list[str] = []
        clause_elements: list = []

        def _on_cursor(_conn, _cursor, statement, _params, _ctx, _many):
            if statement.lstrip().upper().startswith("SELECT"):
                sql_statements.append(statement.lower())

        def _on_execute(_conn, clauseelement, _multiparams, _params, _opts):
            clause_elements.append(clauseelement)

        with Session(engine) as db:
            event.listen(engine, "before_cursor_execute", _on_cursor)
            event.listen(engine, "before_execute", _on_execute)
            try:
                vendor_stats.build_stats(db, 1, date(2026, 11, 1), date(2026, 11, 26))
            finally:
                event.remove(engine, "before_cursor_execute", _on_cursor)
                event.remove(engine, "before_execute", _on_execute)
        return sql_statements, clause_elements

    sql_two_items, clauses = _run_and_capture()

    with Session(engine) as db:
        _seed_order(
            db,
            order_id=2,
            restaurant_id=1,
            status=OrderStatus.COMPLETED,
            created_at=utc(2026, 11, 25, 4),
            items=[
                (1, 1, 45000, "A-1"),
                (101, 3, 30000, "Món 101"),
                (102, 2, 30000, "Món 102"),
                (103, 2, 30000, "Món 103"),
                (104, 1, 30000, "Món 104"),
            ],
        )
        db.commit()

    sql_six_items, _ = _run_and_capture()

    assert len(sql_two_items) == len(sql_six_items) == 3
    assert sum(1 for sql in sql_two_items if "order_items" in sql) == 1
    assert sum(1 for sql in sql_six_items if "order_items" in sql) == 1

    # Xác minh biên dịch dialect PostgreSQL cho statement top_items (không thay cho PG runtime).
    pg_compiled = [
        str(stmt.compile(dialect=postgresql.dialect())).lower()
        for stmt in clauses
        if "order_items" in str(stmt.compile(dialect=postgresql.dialect())).lower()
    ]
    assert len(pg_compiled) == 1
    assert "row_number() over" in pg_compiled[0]
    assert "partition by order_items.menu_item_id" in pg_compiled[0]
