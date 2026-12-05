"""ETL/BI: star schema views, attribution 30 phút, đối soát, chất lượng dữ liệu và KPI."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.etl import run_etl
from app.etl.attribution import is_attributed
from app.etl.fact_builders import ReconciliationCheck, ReconciliationResult, reconcile
from app.etl.kpi import compute_kpis
from app.etl.sql_files import load_queries, parse_named_sql
from app.etl.validation import (
    QualityCheck,
    run_quality_checks,
    validate_quality,
    validate_reconciliation,
)
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.reviews.models import Review
from app.tracking.models import (
    EventType,
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)

# 17:30 UTC ngày 25/11 = 00:30 ngày 26/11 giờ Việt Nam.
ORDER_AT = datetime(2026, 11, 25, 17, 30, tzinfo=UTC)


def _order(
    db,
    oid,
    session_id,
    *,
    status=OrderStatus.COMPLETED,
    items=((1, 2, 40000),),
    at=ORDER_AT,
    total=None,
):
    db.add(
        Order(
            id=oid,
            user_id=1,
            restaurant_id=1,
            status=status,
            total=total if total is not None else sum(q * p for _, q, p in items),
            delivery_address="Hà Nội",
            latitude=21,
            longitude=105,
            session_id=session_id,
            idempotency_key=uuid4(),
            payload_hash="a" * 64,
            created_at=at,
        )
    )
    db.flush()
    db.add_all(
        OrderItem(
            order_id=oid, menu_item_id=mid, quantity=q, snapshot_price=p, snapshot_name=f"Món {mid}"
        )
        for mid, q, p in items
    )
    db.add(OrderStatusHistory(order_id=oid, status=status, actor_id=1))


def _recommendation(db, session_id, *, displayed=True, at=ORDER_AT - timedelta(hours=1)):
    request = RecommendationRequest(
        id=uuid4(), user_id=1, session_id=session_id, algorithm_version="v1", created_at=at
    )
    db.add(request)
    db.flush()
    db.add(
        RecommendationImpression(
            request_id=request.id, menu_item_id=1, rank=1, displayed_at=at if displayed else None
        )
    )
    db.flush()
    return request


def _event(db, session_id, event_type, at, request=None, menu_item_id=None):
    db.add(
        InteractionEvent(
            event_id=uuid4(),
            user_id=1,
            session_id=session_id,
            event_type=event_type,
            request_id=request.id if request else None,
            menu_item_id=menu_item_id,
            occurred_at=at,
            received_at=at,
        )
    )


@pytest.fixture
def bi_db(menu_api):
    """Phiên A: hiển thị → click 10 phút trước → đặt (được quy thuộc).
    Phiên B: click 31 phút trước → đặt (ngoài cửa sổ). Phiên C: chỉ có đơn bị hủy."""
    _, engine = menu_api
    a, b, c = uuid4(), uuid4(), uuid4()
    with Session(engine) as db:
        req_a = _recommendation(db, a)
        _event(db, a, EventType.SESSION_START, ORDER_AT - timedelta(hours=1))
        _event(db, a, EventType.IMPRESSION, ORDER_AT - timedelta(minutes=50), req_a, 1)
        _event(db, a, EventType.CLICK, ORDER_AT - timedelta(minutes=10), req_a, 1)
        _event(db, a, EventType.ADD_TO_CART, ORDER_AT - timedelta(minutes=9), req_a, 1)
        _order(db, 1, a, items=((1, 2, 40000), (2, 1, 30000)))

        req_b = _recommendation(db, b)
        _event(db, b, EventType.IMPRESSION, ORDER_AT - timedelta(minutes=40), req_b, 1)
        _event(db, b, EventType.CLICK, ORDER_AT - timedelta(minutes=31), req_b, 1)
        _order(db, 2, b)

        _order(db, 3, c, status=OrderStatus.CANCELLED)
        db.flush()
        db.add(Review(order_id=1, menu_item_id=1, user_id=1, rating=4))
        db.commit()
    yield engine


def test_head_creates_star_schema_views(bi_db):
    assert {
        "fact_order_item",
        "fact_rec_impression",
        "fact_session",
        "fact_review",
        "dim_date",
        "dim_user",
        "dim_restaurant",
        "dim_dish",
    } <= set(inspect(bi_db).get_view_names())


def test_dim_user_has_no_personal_data(bi_db):
    columns = {c["name"] for c in inspect(bi_db).get_columns("dim_user")}
    assert columns == {"user_id", "role", "signup_date_key", "has_preference", "is_simulated"}


def test_dim_date_covers_range_with_iso_weekday(bi_db):
    with bi_db.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM dim_date")).scalar_one() == 1461
        row = conn.execute(
            text("SELECT quarter, iso_weekday, is_weekend FROM dim_date WHERE date_key = 20261205")
        ).one()
    assert tuple(row) == (4, 6, 1)


def test_fact_order_item_flags_and_vietnam_date_key(bi_db):
    with bi_db.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT order_id, menu_item_id, line_total, order_date_key, is_valid_order,"
                " is_completed, is_rec_attributed FROM fact_order_item"
                " ORDER BY order_id, menu_item_id"
            )
        ).all()
    assert [tuple(r) for r in rows] == [
        (1, 1, 80000, 20261126, 1, 1, 1),  # click 10 phút trước, cùng món
        (1, 2, 30000, 20261126, 1, 1, 0),  # món khác không được click
        (2, 1, 80000, 20261126, 1, 1, 0),  # click 31 phút trước: ngoài cửa sổ
        (3, 1, 80000, 20261126, 0, 0, 0),  # đơn hủy
    ]


def test_fact_session_without_full_outer_join(bi_db):
    with bi_db.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT has_rec_impression, has_rec_click, has_add_to_cart, has_valid_order,"
                " has_attributed_order, order_count FROM fact_session"
                " ORDER BY has_rec_impression DESC, has_attributed_order DESC"
            )
        ).all()
    assert sorted(tuple(r) for r in rows) == sorted(
        [(1, 1, 1, 1, 1, 1), (1, 1, 0, 1, 0, 1), (0, 0, 0, 0, 0, 1)]
    )


def test_python_attribution_matches_view_including_boundary(menu_api):
    _, engine = menu_api
    session_id = uuid4()
    with Session(engine) as db:
        request = _recommendation(db, session_id)
        _event(db, session_id, EventType.IMPRESSION, ORDER_AT - timedelta(minutes=45), request, 1)
        _event(db, session_id, EventType.CLICK, ORDER_AT - timedelta(minutes=30), request, 1)
        _order(db, 1, session_id)
        db.commit()
        order = db.get(Order, 1)
        assert is_attributed(db, order, 1) is True
        assert db.execute(text("SELECT is_rec_attributed FROM fact_order_item")).scalar_one() == 1
        assert next(c for c in run_quality_checks(db) if c.name == "attribution_consistency").passed


def test_attribution_requires_same_session(menu_api):
    _, engine = menu_api
    with Session(engine) as db:
        other = uuid4()
        request = _recommendation(db, other)
        _event(db, other, EventType.IMPRESSION, ORDER_AT - timedelta(minutes=20), request, 1)
        _event(db, other, EventType.CLICK, ORDER_AT - timedelta(minutes=5), request, 1)
        _order(db, 1, uuid4())
        db.commit()
        assert is_attributed(db, db.get(Order, 1), 1) is False


def test_reconciliation_passes_on_real_data(bi_db):
    with Session(bi_db) as db:
        result = reconcile(db)
    assert result.passed, result.failures
    assert result.get("order_items").fact == 4
    assert result.get("completed_revenue").source == Decimal(190000)
    assert result.get("valid_orders").fact == 2
    assert result.get("sessions").fact == 3
    assert result.get("reviews").fact == 1
    validate_reconciliation(result)


def test_reconciliation_reports_every_failing_pair():
    result = ReconciliationResult(
        checks=(
            ReconciliationCheck("order_items", "", Decimal(3), Decimal(2)),
            ReconciliationCheck("reviews", "", Decimal(1), Decimal(1)),
            ReconciliationCheck("sessions", "", Decimal(5), Decimal(4)),
        )
    )
    assert not result.passed
    with pytest.raises(RuntimeError, match="order_items=2/3, sessions=4/5"):
        validate_reconciliation(result)


def test_quality_checks_pass_on_clean_data(bi_db):
    with Session(bi_db) as db:
        checks = run_quality_checks(db)
    assert {c.name for c in checks if c.severity == "error" and not c.passed} == set()
    validate_quality(checks)


def test_quality_detects_order_total_mismatch(menu_api):
    _, engine = menu_api
    with Session(engine) as db:
        _order(db, 1, uuid4(), total=99000)
        db.commit()
        checks = {c.name: c for c in run_quality_checks(db)}
    assert checks["order_total_mismatch"].violations == 1
    with pytest.raises(RuntimeError, match="order_total_mismatch=1"):
        validate_quality(list(checks.values()))


def test_quality_warnings_do_not_fail():
    validate_quality([QualityCheck("x", "", "warning", 3)])


def test_kpis(bi_db):
    with Session(bi_db) as db:
        kpis = {k.name: k.value for k in compute_kpis(db)}
    assert kpis["rec_ctr"] == 1.0
    assert kpis["rec_add_to_cart_rate"] == 0.5
    assert kpis["rec_session_conversion"] == 0.5
    assert kpis["attributed_revenue_share"] == pytest.approx(80000 / 190000)
    assert kpis["completion_rate"] == pytest.approx(2 / 3)
    assert kpis["completed_revenue"] == 190000
    assert kpis["average_order_value"] == 95000
    assert kpis["average_rating"] == 4.0


def test_kpis_exclude_simulated_unless_asked(bi_db):
    with bi_db.begin() as conn:
        conn.execute(text("UPDATE orders SET is_simulated = TRUE WHERE id = 1"))
    with Session(bi_db) as db:
        default = {k.name: k.value for k in compute_kpis(db)}
        everything = {k.name: k.value for k in compute_kpis(db, include_simulated=True)}
    assert default["completed_revenue"] == 80000
    assert everything["completed_revenue"] == 190000
    assert everything["completion_rate"] == pytest.approx(2 / 3)


def test_run_etl_include_simulated_flag(bi_db, monkeypatch, capsys):
    monkeypatch.setattr(run_etl, "SessionLocal", lambda: Session(bi_db))
    assert run_etl.main(["--include-simulated"]) == 0
    assert "gồm cả dữ liệu mô phỏng" in capsys.readouterr().out


def test_run_etl_exit_codes(bi_db, monkeypatch, capsys):
    monkeypatch.setattr(run_etl, "SessionLocal", lambda: Session(bi_db))
    assert run_etl.main() == 0
    assert "ETL PASS" in capsys.readouterr().out

    with bi_db.begin() as conn:
        conn.execute(text("UPDATE orders SET total = 1 WHERE id = 1"))
    assert run_etl.main() == 1
    assert "order_total_mismatch" in capsys.readouterr().err


def test_parse_named_sql():
    queries = parse_named_sql(
        "-- header\n-- name: a\n-- desc: Mô tả\n-- severity: warning\nSELECT 1;\n\n"
        "-- name: b\nSELECT\n  2;\n"
    )
    assert [(q.name, q.sql, q.description, q.severity) for q in queries] == [
        ("a", "SELECT 1", "Mô tả", "warning"),
        ("b", "SELECT\n  2", "", "error"),
    ]
    with pytest.raises(ValueError):
        parse_named_sql("-- name: a\nSELECT 1;\n-- name: a\nSELECT 2;")
    with pytest.raises(ValueError):
        parse_named_sql("-- name: a\n-- severity: fatal\nSELECT 1;")


@pytest.mark.parametrize(
    "filename", ["reconciliation.sql", "data_quality_checks.sql", "kpi_queries.sql"]
)
def test_bi_sql_files_load(filename):
    assert load_queries(filename)
