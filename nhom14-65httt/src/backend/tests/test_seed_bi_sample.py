"""Bộ dữ liệu mẫu BI: đúng quy mô, toàn bộ là mô phỏng, đối soát sạch và tái lập được."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.etl.fact_builders import reconcile
from app.etl.kpi import compute_kpis
from app.etl.validation import run_quality_checks
from app.orders.models import Order, OrderStatus
from app.reviews.models import Review
from app.tracking.models import InteractionEvent, RecommendationImpression, RecommendationRequest
from app.users.models import User
from scripts import seed_bi_sample, seed_hanoi

END = datetime(2026, 12, 5, 10, tzinfo=UTC)
REPORT_END = "2026-12-05T13:42:52+07:00"


@pytest.fixture
def sample_db(restaurant_api, monkeypatch, request):
    # PBKDF2 thật rất chậm; nội dung mật khẩu không ảnh hưởng dữ liệu BI.
    monkeypatch.setattr(seed_bi_sample, "hash_password", lambda value: f"test:{value}")
    monkeypatch.setattr(seed_hanoi, "hash_password", lambda value: f"test:{value}")
    _, engine = restaurant_api
    args = seed_bi_sample._parse_args(END, getattr(request, "param", ["--seed", "7"]))
    with Session(engine) as db:
        created, accounts = seed_bi_sample.generate(db, args.seed, args.end_at)
        db.commit()
    return engine, created, accounts


def _count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where))


def test_sample_cutoff_is_utc_and_preserves_date_mode():
    parse = seed_bi_sample._parse_args
    assert parse(END, []).end_at == END
    assert parse(END, ["--end-date", "2026-12-05"]).end_at == END
    assert parse(END, ["--end-date", "2026-12-04"]).end_at == datetime(2026, 12, 4, 16, tzinfo=UTC)
    assert parse(END, ["--end-at", REPORT_END]).end_at == datetime(
        2026, 12, 5, 6, 42, 52, tzinfo=UTC
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["--end-at", "2026-12-05T13:42:52"],
        ["--end-at", "2026-12-05T10:00:01Z"],
        ["--end-at", REPORT_END, "--end-date", "2026-12-05"],
    ],
)
def test_invalid_cutoff_is_rejected_before_seed(argv):
    with pytest.raises(SystemExit) as exc:
        seed_bi_sample._parse_args(END, argv)
    assert exc.value.code == 2


@pytest.mark.parametrize("sample_db", [["--seed", "2026", "--end-at", REPORT_END]], indirect=True)
def test_powerbi_snapshot_kpis(sample_db):
    """Đối chiếu với dữ liệu trong PBIX ngày 05/12 và lịch sử trạng thái đơn."""
    engine, _, _ = sample_db
    expected = {
        "rec_ctr": 276 / 1128,
        "rec_add_to_cart_rate": 162 / 1128,
        "rec_session_conversion": 53 / 257,
        "attributed_revenue_share": 4_621_000 / 10_603_000,
        "completion_rate": 84 / (84 + 6 + 5),
        "overall_completion_rate": 84 / (100 - 5),
        "completed_revenue": 10_603_000,
        "average_order_value": 10_603_000 / 84,
        "average_rating": 255 / 64,
    }
    with Session(engine) as db:
        result = reconcile(db)
        assert result.passed
        assert {c.name: c.fact for c in result.checks} == {
            "orders": 100,
            "order_statuses": 100,
            "order_items": 139,
            "matched_impressions": 1285,
            "displayed_impressions": 1128,
            "clicked_impressions": 276,
            "carted_impressions": 162,
            "sessions": 300,
            "reviews": 64,
            "completed_revenue": 10_603_000,
            "valid_orders": 89,
        }
        real = {k.name: k.value for k in compute_kpis(db)}
        all_data = {k.name: k.value for k in compute_kpis(db, include_simulated=True)}
    assert real == {key: 0 if key == "completed_revenue" else None for key in expected}
    assert all_data == pytest.approx(expected)


def test_superset_cards_match_etl_and_funnel_counts(sample_db, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "database/superset"))
    from sample_dashboard import CARDS, FUNNEL, RECS, VIRTUAL_DATASETS

    # SQLite gọi schema mặc định là main, PostgreSQL gọi là public.
    datasets = ", ".join(
        f"{name} AS ({sql.replace('public.', 'main.')})" for name, sql in VIRTUAL_DATASETS.items()
    )
    keys = (
        "completed_revenue",
        "average_order_value",
        "average_rating",
        "completion_rate",
        "overall_completion_rate",
        "attributed_revenue_share",
        "rec_ctr",
        "rec_add_to_cart_rate",
        "rec_session_conversion",
    )
    engine, _, _ = sample_db
    with Session(engine) as db:
        expected = {k.name: k.value for k in compute_kpis(db, include_simulated=True)}
        assert len(CARDS) == len(expected) == len(keys)
        for key, (_, source, expression, _) in zip(keys, CARDS, strict=True):
            value = db.scalar(text(f"WITH {datasets} SELECT {expression} FROM {source}"))
            assert value == pytest.approx(expected[key]), key
        expressions = ", ".join(expression for _, expression in FUNNEL)
        summary = db.execute(text(f"WITH {datasets} SELECT {expressions} FROM {RECS}")).one()
        result = reconcile(db)
        assert summary[:3] == tuple(
            result.get(name).source
            for name in ("displayed_impressions", "clicked_impressions", "carted_impressions")
        )
        distinct = db.scalar(
            text("SELECT COUNT(DISTINCT order_id) FROM fact_order_item WHERE is_rec_attributed = 1")
        )
        assert summary[3] == distinct


def test_generates_planned_volume_all_simulated(sample_db):
    engine, created, accounts = sample_db
    assert created["customers"] == seed_bi_sample.CUSTOMERS == 30
    assert created["orders"] == seed_bi_sample.ORDERS == 100
    assert created["sessions"] == seed_bi_sample.SESSIONS
    assert len([a for a in accounts if a["role"] == "customer"]) == 30
    with Session(engine) as db:
        sample_users = select(User.id).where(User.email.like("bi.khach%"))
        assert _count(db, Order, Order.user_id.in_(sample_users)) == 100
        for model in (Order, RecommendationRequest, RecommendationImpression, Review):
            assert _count(db, model, model.is_simulated.is_(False)) == 0
        assert _count(db, InteractionEvent, InteractionEvent.is_simulated.is_(False)) == 0
        assert _count(db, User, User.id.in_(sample_users), User.is_simulated.is_(False)) == 0
        # Không có thời điểm nào sau mốc kết thúc.
        latest = db.scalar(select(func.max(Order.created_at)))
        assert latest.replace(tzinfo=UTC) <= END
        statuses = set(db.scalars(select(Order.status).distinct()))
        assert {OrderStatus.COMPLETED, OrderStatus.CANCELLED, OrderStatus.PENDING} <= statuses


def test_sample_passes_reconciliation_and_quality(sample_db):
    engine, _, _ = sample_db
    with Session(engine) as db:
        assert reconcile(db).passed
        errors = [c for c in run_quality_checks(db) if c.severity == "error" and not c.passed]
        assert errors == []
        default = {k.name: k.value for k in compute_kpis(db)}
        kpis = {k.name: k.value for k in compute_kpis(db, include_simulated=True)}
    assert default["completed_revenue"] == 0
    assert kpis["completed_revenue"] > 0
    assert 0 < kpis["rec_ctr"] < 1
    assert 0 < kpis["attributed_revenue_share"] < 1
    assert 0 < kpis["rec_session_conversion"] < 1
    assert 1 <= kpis["average_rating"] <= 5


def test_second_run_requires_reset_and_reset_is_reproducible(sample_db):
    engine, _, _ = sample_db
    with Session(engine) as db:
        totals = list(db.scalars(select(Order.total).order_by(Order.created_at)))
        with pytest.raises(RuntimeError, match="--reset"):
            seed_bi_sample.generate(db, 7, END)
        db.rollback()
        removed = seed_bi_sample.reset_sample(db)
        assert removed["orders"] == 100 and removed["users"] == 30
        assert _count(db, Order) == 0
        seed_bi_sample.generate(db, 7, END)
        db.commit()
        again = list(db.scalars(select(Order.total).order_by(Order.created_at)))
    assert again == totals
