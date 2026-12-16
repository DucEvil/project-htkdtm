"""ETL/BI: star schema views, attribution 30 phút, đối soát, chất lượng dữ liệu và KPI."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event, inspect, select, text
from sqlalchemy.orm import Session, joinedload

from app.etl import run_etl
from app.etl.attribution import (
    _last_click_index,
    _normalize_utc,
    bulk_attributed_impressions,
    bulk_attribution_flags,
    is_attributed,
)
from app.etl.fact_builders import ReconciliationCheck, ReconciliationResult, reconcile
from app.etl.kpi import compute_kpis
from app.etl.sql_files import load_queries, parse_named_sql
from app.etl.validation import (
    QualityCheck,
    attribution_consistency,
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
from app.users.models import User, UserRole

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
    db.add(
        OrderStatusHistory(
            order_id=oid,
            status=status,
            actor_id=1,
            reason="Hết món" if status == OrderStatus.REJECTED else None,
        )
    )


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


def test_last_click_selects_one_impression_per_order_even_on_ties(menu_api):
    _, engine = menu_api
    sid = uuid4()
    with Session(engine) as db:
        a, b, c = [_recommendation(db, sid) for _ in range(3)]
        _event(db, sid, EventType.CLICK, ORDER_AT - timedelta(minutes=12), a, 1)
        _event(db, sid, EventType.CLICK, ORDER_AT - timedelta(minutes=5), b, 1)
        _event(db, sid, EventType.CLICK, ORDER_AT - timedelta(minutes=5), c, 1)
        _event(db, sid, EventType.CLICK, ORDER_AT + timedelta(seconds=1), a, 1)
        _order(db, 1, sid, at=ORDER_AT - timedelta(minutes=10))
        _order(db, 2, sid)
        _order(db, 3, sid, status=OrderStatus.REJECTED)
        db.commit()
        tied = list(
            db.scalars(
                select(InteractionEvent).where(InteractionEvent.request_id.in_([b.id, c.id]))
            )
        )
        winner = max(tied, key=lambda event: event.event_id).impression.id
        expected = [a.impressions[0].id, winner, None]
        ids = db.scalars(select(OrderItem.id).order_by(OrderItem.order_id)).all()
        assert bulk_attributed_impressions(db) == dict(zip(ids, expected, strict=True))
        assert (
            db.scalars(
                text("SELECT attributed_impression_id FROM fact_order_item ORDER BY order_id")
            ).all()
            == expected
        )
        assert attribution_consistency(db).passed


@pytest.mark.parametrize("displayed", [False, True])
def test_click_with_missing_or_late_display_cannot_claim_revenue(menu_api, displayed):
    _, engine = menu_api
    sid = uuid4()
    with Session(engine) as db:
        req = _recommendation(db, sid, displayed=displayed, at=ORDER_AT)
        _event(db, sid, EventType.CLICK, ORDER_AT - timedelta(minutes=1), req, 1)
        _order(db, 1, sid)
        db.commit()
        assert not is_attributed(db, db.get(Order, 1), 1)
        assert db.scalar(text("SELECT attributed_impression_id FROM fact_order_item")) is None
        assert db.scalar(text("SELECT was_clicked FROM fact_rec_impression")) == 0
        checks = {c.name: c for c in run_quality_checks(db)}
        assert checks["click_without_displayed_impression"].violations == 1
        assert checks["attribution_consistency"].passed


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
    assert result.get("orders").fact == result.get("order_statuses").fact == 3
    assert result.get("matched_impressions").fact == 2
    assert result.get("clicked_impressions").fact == 2
    assert result.get("carted_impressions").fact == 1
    assert result.get("completed_revenue").source == Decimal(190000)
    assert result.get("valid_orders").fact == 2
    assert result.get("sessions").fact == 3
    assert result.get("reviews").fact == 1
    validate_reconciliation(result)


def test_reconciliation_detects_wrong_status_even_when_order_count_matches(bi_db):
    with Session(bi_db) as db:
        # Tạo sai lệch ở một mã đơn trong view tạm của riêng kết nối kiểm thử.
        db.execute(
            text(
                "CREATE TEMP VIEW fact_order_item AS SELECT fact_id, order_id, line_total, "
                "is_valid_order, is_completed, CASE WHEN order_id=1 THEN 'cancelled' "
                "ELSE status END AS status FROM main.fact_order_item"
            )
        )
        try:
            result = reconcile(db)
            assert result.get("orders").passed
            assert result.get("order_statuses").fact == 2
            assert not result.passed
        finally:
            db.execute(text("DROP VIEW temp.fact_order_item"))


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
    assert kpis["overall_completion_rate"] == 1.0
    assert kpis["completed_revenue"] == 190000
    assert kpis["average_order_value"] == 95000
    assert kpis["average_rating"] == 4.0


def test_conversion_waits_for_last_impression_or_click_even_after_order(menu_api):
    _, engine = menu_api
    now = datetime.now(UTC)
    old = now - timedelta(hours=1)
    with Session(engine) as db:
        # One converted and one unconverted recent session, both still under observation.
        for converted in (True, False):
            sid = uuid4()
            req = _recommendation(db, sid, at=old)
            _event(db, sid, EventType.IMPRESSION, old if converted else now, req, 1)
            if converted:
                _event(db, sid, EventType.CLICK, now - timedelta(minutes=2), req, 1)
                _order(db, 1, sid, at=now)
        db.commit()
        assert db.scalar(text("SELECT SUM(has_rec_impression) FROM fact_session")) == 2
        assert db.scalar(text("SELECT SUM(is_observation_complete) FROM fact_session")) == 0
        assert {k.name: k.value for k in compute_kpis(db)}["rec_session_conversion"] is None
        mature = uuid4()
        req = _recommendation(db, mature, at=old)
        _event(db, mature, EventType.IMPRESSION, old, req, 1)
        _event(db, mature, EventType.CLICK, old + timedelta(minutes=1), req, 1)
        _order(db, 2, mature, at=old + timedelta(minutes=3))
        db.commit()
        assert {k.name: k.value for k in compute_kpis(db)}["rec_session_conversion"] == 1


def test_completion_kpis_include_different_order_populations(bi_db):
    with Session(bi_db) as db:
        _order(db, 4, uuid4(), status=OrderStatus.PENDING)
        _order(db, 5, uuid4(), status=OrderStatus.REJECTED)
        db.commit()
        kpis = {k.name: k.value for k in compute_kpis(db)}
        assert kpis["overall_completion_rate"] == 2 / 4
        assert kpis["completion_rate"] == 2 / 4
        db.add(OrderStatusHistory(order_id=3, status=OrderStatus.CONFIRMED, actor_id=1))
        db.commit()
        kpis = {k.name: k.value for k in compute_kpis(db)}
        assert kpis["overall_completion_rate"] == 2 / 5
        assert kpis["completion_rate"] == 2 / 4


def test_simulated_click_on_real_order_excluded_from_attributed_revenue(bi_db):
    with Session(bi_db) as db:
        db.execute(
            text("UPDATE interaction_events SET is_simulated = TRUE WHERE event_type='click'")
        )
        db.commit()
        default = {k.name: k.value for k in compute_kpis(db)}
        all_data = {k.name: k.value for k in compute_kpis(db, include_simulated=True)}
        assert default["attributed_revenue_share"] == 0
        assert default["rec_ctr"] is None
        assert all_data["rec_ctr"] == 1.0
        assert default["completed_revenue"] == 190000
        assert all_data["attributed_revenue_share"] == pytest.approx(80000 / 190000)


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


# ---------------------------------------------------------------------------
# BIZ-05 (Part 2): Bulk Attribution Parity, Mismatch Detection & Query-Count
# ---------------------------------------------------------------------------


def _assert_temp_sqlite(engine) -> None:
    assert engine.url.get_backend_name() == "sqlite"


def _count_selects(engine, fn):
    selects: list[str] = []

    def _listener(_conn, _cursor, statement, _params, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", _listener)
    try:
        result = fn()
    finally:
        event.remove(engine, "before_cursor_execute", _listener)
    return result, selects


def _legacy_attribution_consistency(db: Session) -> int:
    """Test-local reference matching the pre-Commit-49 N+1 validation flow."""
    flags = dict(db.execute(text("SELECT fact_id, is_rec_attributed FROM fact_order_item")).all())
    items = db.scalars(select(OrderItem).options(joinedload(OrderItem.order))).all()
    return sum(
        1
        for item in items
        if bool(flags.get(item.id)) != is_attributed(db, item.order, item.menu_item_id)
    )


@pytest.mark.parametrize(
    ("click_offset", "expected"),
    [
        (timedelta(minutes=-10), True),
        (timedelta(minutes=-30), True),
        (timedelta(minutes=-30, microseconds=-1), False),
        (timedelta(minutes=-31), False),
        (timedelta(0), True),
        (timedelta(microseconds=1), False),
        (timedelta(minutes=5), False),
        (None, False),
    ],
)
def test_bulk_attribution_time_window_boundaries(menu_api, click_offset, expected):
    _, engine = menu_api
    session_id = uuid4()
    with Session(engine) as db:
        if click_offset is not None:
            req = _recommendation(db, session_id)
            _event(db, session_id, EventType.CLICK, ORDER_AT + click_offset, req, 1)
        _order(db, 1, session_id, at=ORDER_AT)
        db.commit()

        item = db.scalar(select(OrderItem).options(joinedload(OrderItem.order)))
        scalar_flag = is_attributed(db, item.order, item.menu_item_id)
        bulk_flags = bulk_attribution_flags(db)
        assert scalar_flag is expected
        assert bulk_flags == {item.id: expected}
        assert attribution_consistency(db).passed


def test_bulk_attribution_matching_key_isolation(menu_api):
    _, engine = menu_api
    shared_session = uuid4()
    other_session = uuid4()
    with Session(engine) as db:
        db.add(
            User(
                id=10,
                email="other_etl@example.vn",
                full_name="Khách khác",
                role=UserRole.CUSTOMER,
                hashed_password="fixture",
                is_simulated=False,
            )
        )
        db.flush()
        # Qualifying click for (user=1, session=shared_session, menu_item_id=1)
        req = _recommendation(db, shared_session)
        _event(db, shared_session, EventType.CLICK, ORDER_AT - timedelta(minutes=5), req, 1)

        # 1. Exact key match (user=1, shared_session, item=1) -> True
        # 2. Different menu_item_id (user=1, shared_session, item=2) -> False
        _order(db, 1, shared_session, items=((1, 1, 40000), (2, 1, 30000)))
        # 3. Different session (user=1, other_session, item=1) -> False
        _order(db, 2, other_session, items=((1, 1, 40000),))
        # 4. Different user with SAME session_id and menu_item_id (user=10, shared_session, item=1)
        db.add(
            Order(
                id=3,
                user_id=10,
                restaurant_id=1,
                status=OrderStatus.COMPLETED,
                total=40000,
                delivery_address="Hà Nội",
                latitude=21,
                longitude=105,
                session_id=shared_session,
                idempotency_key=uuid4(),
                payload_hash="b" * 64,
                created_at=ORDER_AT,
            )
        )
        db.flush()
        db.add(
            OrderItem(
                order_id=3,
                menu_item_id=1,
                quantity=1,
                snapshot_price=40000,
                snapshot_name="Món 1",
            )
        )
        db.commit()

        items = db.scalars(
            select(OrderItem).options(joinedload(OrderItem.order)).order_by(OrderItem.id)
        ).all()
        expected_by_pair = {
            (1, 1): True,
            (1, 2): False,
            (2, 1): False,
            (3, 1): False,
        }
        bulk_flags = bulk_attribution_flags(db)
        for item in items:
            expected = expected_by_pair[(item.order_id, item.menu_item_id)]
            assert is_attributed(db, item.order, item.menu_item_id) is expected
            assert bulk_flags[item.id] is expected


def test_bulk_attribution_event_types_simulated_and_occurred_at(menu_api):
    _, engine = menu_api
    s_non_click = uuid4()
    s_sim = uuid4()
    s_occurred = uuid4()
    with Session(engine) as db:
        # Non-click events only (IMPRESSION, ADD_TO_CART w/o request, FEEDBACK, SESSION_START)
        req1 = _recommendation(db, s_non_click)
        _event(db, s_non_click, EventType.SESSION_START, ORDER_AT - timedelta(minutes=15))
        _event(db, s_non_click, EventType.IMPRESSION, ORDER_AT - timedelta(minutes=10), req1, 1)
        _event(db, s_non_click, EventType.ADD_TO_CART, ORDER_AT - timedelta(minutes=8), None, 1)
        db.add(
            InteractionEvent(
                event_id=uuid4(),
                user_id=1,
                session_id=s_non_click,
                event_type=EventType.FEEDBACK,
                request_id=req1.id,
                menu_item_id=1,
                value=1,
                occurred_at=ORDER_AT - timedelta(minutes=6),
                received_at=ORDER_AT - timedelta(minutes=6),
            )
        )
        _order(db, 1, s_non_click)

        # Simulated order + simulated click -> still True (attribution does not filter simulated)
        req2 = RecommendationRequest(
            id=uuid4(),
            user_id=1,
            session_id=s_sim,
            algorithm_version="v1",
            created_at=ORDER_AT - timedelta(hours=1),
            is_simulated=True,
        )
        db.add(req2)
        db.flush()
        db.add(
            RecommendationImpression(
                request_id=req2.id,
                menu_item_id=1,
                rank=1,
                displayed_at=ORDER_AT - timedelta(minutes=20),
                is_simulated=True,
            )
        )
        db.flush()
        db.add(
            InteractionEvent(
                event_id=uuid4(),
                user_id=1,
                session_id=s_sim,
                event_type=EventType.CLICK,
                request_id=req2.id,
                menu_item_id=1,
                occurred_at=ORDER_AT - timedelta(minutes=10),
                received_at=ORDER_AT - timedelta(minutes=10),
                is_simulated=True,
            )
        )
        db.add(
            Order(
                id=2,
                user_id=1,
                restaurant_id=1,
                status=OrderStatus.COMPLETED,
                total=40000,
                delivery_address="Hà Nội",
                latitude=21,
                longitude=105,
                session_id=s_sim,
                idempotency_key=uuid4(),
                payload_hash="c" * 64,
                created_at=ORDER_AT,
                is_simulated=True,
            )
        )
        db.flush()
        db.add(
            OrderItem(
                order_id=2,
                menu_item_id=1,
                quantity=1,
                snapshot_price=40000,
                snapshot_name="Món 1",
            )
        )

        # occurred_at inside window (-10m) while received_at outside window (+5m) -> True
        req3 = _recommendation(db, s_occurred)
        db.add(
            InteractionEvent(
                event_id=uuid4(),
                user_id=1,
                session_id=s_occurred,
                event_type=EventType.CLICK,
                request_id=req3.id,
                menu_item_id=1,
                occurred_at=ORDER_AT - timedelta(minutes=10),
                received_at=ORDER_AT + timedelta(minutes=5),
            )
        )
        _order(db, 3, s_occurred)
        db.commit()

        expected_by_order = {1: False, 2: True, 3: True}
        items = db.scalars(select(OrderItem).options(joinedload(OrderItem.order))).all()
        bulk_flags = bulk_attribution_flags(db)
        for item in items:
            expected = expected_by_order[item.order_id]
            assert is_attributed(db, item.order, item.menu_item_id) is expected
            assert bulk_flags[item.id] is expected


@pytest.mark.parametrize(
    ("order_status", "expected"),
    [
        (OrderStatus.PENDING, True),
        (OrderStatus.CONFIRMED, True),
        (OrderStatus.PREPARING, True),
        (OrderStatus.DELIVERING, True),
        (OrderStatus.COMPLETED, True),
        (OrderStatus.CANCELLED, False),
        (OrderStatus.REJECTED, False),
    ],
)
def test_bulk_attribution_all_order_statuses(menu_api, order_status, expected):
    _, engine = menu_api
    session_id = uuid4()
    with Session(engine) as db:
        req = _recommendation(db, session_id)
        _event(db, session_id, EventType.CLICK, ORDER_AT - timedelta(minutes=10), req, 1)
        _order(db, 1, session_id, status=order_status)
        db.commit()

        item = db.scalar(select(OrderItem).options(joinedload(OrderItem.order)))
        assert is_attributed(db, item.order, item.menu_item_id) is expected
        assert bulk_attribution_flags(db) == {item.id: expected}


def test_bulk_attribution_multiple_clicks_and_overlapping_windows(menu_api):
    _, engine = menu_api
    s_multi = uuid4()
    s_future_only = uuid4()
    with Session(engine) as db:
        req1 = _recommendation(db, s_multi)
        # Old click (-40m), valid click (-10m), future click (+5m relative to ORDER_AT)
        _event(db, s_multi, EventType.CLICK, ORDER_AT - timedelta(minutes=40), req1, 1)
        _event(db, s_multi, EventType.CLICK, ORDER_AT - timedelta(minutes=10), req1, 1)
        _event(db, s_multi, EventType.CLICK, ORDER_AT + timedelta(minutes=5), req1, 1)
        # Order 1: item 1 has valid -10m click (despite +5m future click), item 2 has none
        _order(db, 1, s_multi, items=((1, 1, 40000), (2, 1, 30000)), at=ORDER_AT)
        # Order 2 at ORDER_AT + 15m: qualified by both -10m and +5m clicks
        _order(db, 2, s_multi, items=((1, 1, 40000),), at=ORDER_AT + timedelta(minutes=15))

        # Session with ONLY future click (+2m) -> False
        req2 = _recommendation(db, s_future_only)
        _event(db, s_future_only, EventType.CLICK, ORDER_AT + timedelta(minutes=2), req2, 1)
        _order(db, 3, s_future_only, items=((1, 1, 40000),), at=ORDER_AT)
        db.commit()

        expected_by_pair = {(1, 1): True, (1, 2): False, (2, 1): True, (3, 1): False}
        items = db.scalars(select(OrderItem).options(joinedload(OrderItem.order))).all()
        bulk_flags = bulk_attribution_flags(db)
        assert len(bulk_flags) == 4
        for item in items:
            expected = expected_by_pair[(item.order_id, item.menu_item_id)]
            assert is_attributed(db, item.order, item.menu_item_id) is expected
            assert bulk_flags[item.id] is expected


def test_normalize_utc_and_binary_search_precision():
    vn_tz = timezone(timedelta(hours=7))
    aware_utc = datetime(2026, 11, 25, 17, 30, 0, 123456, tzinfo=UTC)
    naive_utc = datetime(2026, 11, 25, 17, 30, 0, 123456)
    aware_vn = datetime(2026, 11, 26, 0, 30, 0, 123456, tzinfo=vn_tz)

    assert _normalize_utc(aware_utc) == aware_utc
    assert _normalize_utc(naive_utc) == aware_utc
    assert _normalize_utc(aware_vn) == aware_utc

    order_at = aware_utc
    # Exact 30m lower bound -> True; 1us outside -> False
    assert _last_click_index([order_at - timedelta(minutes=30)], order_at) == 0
    assert _last_click_index([order_at - timedelta(minutes=30, microseconds=1)], order_at) is None
    # Exact upper bound -> True; 1us after -> False
    assert _last_click_index([order_at], order_at) == 0
    assert _last_click_index([order_at + timedelta(microseconds=1)], order_at) is None
    # Future click must not hide earlier valid click
    clicks = sorted([order_at + timedelta(minutes=2), order_at - timedelta(minutes=5)])
    assert _last_click_index(clicks, order_at) == 0


def test_attribution_consistency_detects_false_positive_and_false_negative_mismatches(bi_db):
    _assert_temp_sqlite(bi_db)
    with Session(bi_db) as db:
        # Clean baseline passes and bulk helper never reads BI view
        check = attribution_consistency(db)
        assert check.violations == 0 and check.passed is True

        _, bulk_selects = _count_selects(bi_db, lambda: bulk_attribution_flags(db))
        assert all("fact_order_item" not in sql.lower() for sql in bulk_selects)

        original_sql = db.scalar(
            text("SELECT sql FROM sqlite_master WHERE type = 'view' AND name = 'fact_order_item'")
        )
        assert isinstance(original_sql, str)
        items = db.scalars(select(OrderItem).order_by(OrderItem.id)).all()
        # In bi_db: item 0 (order 1, menu 1) is True; item 1 (order 1, menu 2) is False
        true_id, false_id = items[0].id, items[1].id
        impression_id = bulk_attributed_impressions(db)[true_id]

        try:
            # 1. False positive only (BI says 1 where Python expects False)
            db.execute(text("DROP VIEW fact_order_item"))
            db.execute(
                text(
                    "CREATE VIEW fact_order_item AS "
                    f"SELECT id AS fact_id, CASE WHEN id IN ({true_id}, {false_id}) "
                    "THEN 1 ELSE 0 END AS is_rec_attributed, "
                    f"CASE WHEN id = {true_id} THEN {impression_id} END "
                    "AS attributed_impression_id "
                    "FROM order_items"
                )
            )
            db.commit()
            fp = attribution_consistency(db)
            assert fp.violations == 1 and fp.passed is False

            # 2. False negative only (BI says 0 where Python expects True)
            db.execute(text("DROP VIEW fact_order_item"))
            db.execute(
                text(
                    "CREATE VIEW fact_order_item AS "
                    "SELECT id AS fact_id, 0 AS is_rec_attributed, "
                    "NULL AS attributed_impression_id FROM order_items"
                )
            )
            db.commit()
            fn = attribution_consistency(db)
            assert fn.violations == 1 and fn.passed is False

            # 3. Both false positive and false negative simultaneously -> 2 violations
            db.execute(text("DROP VIEW fact_order_item"))
            db.execute(
                text(
                    "CREATE VIEW fact_order_item AS "
                    f"SELECT id AS fact_id, CASE WHEN id = {false_id} THEN 1 ELSE 0 END "
                    "AS is_rec_attributed, NULL AS attributed_impression_id FROM order_items"
                )
            )
            db.commit()
            both = attribution_consistency(db)
            assert both.violations == 2 and both.passed is False

            # 4. Missing lines and spurious lines are all detected.
            db.execute(text("DROP VIEW fact_order_item"))
            db.execute(
                text(
                    "CREATE VIEW fact_order_item AS "
                    "SELECT id AS fact_id, 0 AS is_rec_attributed, "
                    "NULL AS attributed_impression_id FROM order_items "
                    f"WHERE id <> {true_id} AND id <> {false_id} "
                    "UNION ALL SELECT 999999 AS fact_id, 1 AS is_rec_attributed, NULL"
                )
            )
            db.commit()
            missing_true = attribution_consistency(db)
            assert missing_true.violations == 3 and missing_true.passed is False

            # 5. The flag is correct but the attributed impression is wrong.
            db.execute(text("DROP VIEW fact_order_item"))
            db.execute(
                text(
                    "CREATE VIEW fact_order_item AS SELECT id AS fact_id, "
                    f"CASE WHEN id = {true_id} THEN 1 ELSE 0 END AS is_rec_attributed, "
                    f"CASE WHEN id = {true_id} THEN 999999 END AS attributed_impression_id "
                    "FROM order_items"
                )
            )
            assert attribution_consistency(db).violations == 1
        finally:
            db.execute(text("DROP VIEW IF EXISTS fact_order_item"))
            db.execute(text(original_sql))
            db.commit()


def test_attribution_consistency_query_count_scales_constantly(menu_api):
    _, engine = menu_api
    _assert_temp_sqlite(engine)

    # 1. Empty dataset: <= 2 SELECTs (no click query)
    with Session(engine) as db:
        empty_check, empty_selects = _count_selects(engine, lambda: attribution_consistency(db))
        assert empty_check.violations == 0
        assert len(empty_selects) == 2

    # 2. Invalid-only dataset (3 cancelled/rejected lines): 2 SELECTs (no click query)
    with Session(engine) as db:
        for idx, status in enumerate(
            (OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.CANCELLED), start=1
        ):
            _order(db, idx, uuid4(), status=status)
        db.commit()

        inv_check, inv_selects = _count_selects(engine, lambda: attribution_consistency(db))
        assert inv_check.violations == 0
        assert len(inv_selects) == 2

    # 3. Single eligible order line (+ 3 invalid): old = 2 + 1 = 3, new = 3
    with Session(engine) as db:
        s1 = uuid4()
        req1 = _recommendation(db, s1)
        _event(db, s1, EventType.CLICK, ORDER_AT - timedelta(minutes=5), req1, 1)
        _order(db, 10, s1, status=OrderStatus.COMPLETED)
        db.commit()

        old_1, old_1_selects = _count_selects(engine, lambda: _legacy_attribution_consistency(db))
        new_1, new_1_selects = _count_selects(engine, lambda: attribution_consistency(db))
        assert old_1 == new_1.violations == 0
        assert len(old_1_selects) == 3
        assert len(new_1_selects) == 3

    # 4. Scaled dataset: +59 eligible lines (+2 invalid) -> 60 eligible, 5 invalid, 65 total
    with Session(engine) as db:
        for i in range(11, 70):
            sess = uuid4()
            if i % 2 == 0:
                req = _recommendation(db, sess)
                _event(db, sess, EventType.CLICK, ORDER_AT - timedelta(minutes=8), req, 1)
            _order(db, i, sess, status=OrderStatus.COMPLETED)
        for i in (70, 71):
            _order(db, i, uuid4(), status=OrderStatus.CANCELLED)
        db.commit()

        old_60, old_60_selects = _count_selects(engine, lambda: _legacy_attribution_consistency(db))
        new_60, new_60_selects = _count_selects(engine, lambda: attribution_consistency(db))
        assert old_60 == new_60.violations == 0
        assert len(old_60_selects) == 62  # 2 + 60 eligible lines
        assert len(new_60_selects) == 3  # constant: BI flags + order projections + bulk clicks
