"""Bộ dữ liệu mẫu BI: đúng quy mô, toàn bộ là mô phỏng, đối soát sạch và tái lập được."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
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


@pytest.fixture
def sample_db(restaurant_api, monkeypatch):
    # PBKDF2 thật rất chậm; nội dung mật khẩu không ảnh hưởng dữ liệu BI.
    monkeypatch.setattr(seed_bi_sample, "hash_password", lambda value: f"test:{value}")
    monkeypatch.setattr(seed_hanoi, "hash_password", lambda value: f"test:{value}")
    _, engine = restaurant_api
    with Session(engine) as db:
        created, accounts = seed_bi_sample.generate(db, 7, END)
        db.commit()
    return engine, created, accounts


def _count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where))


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
