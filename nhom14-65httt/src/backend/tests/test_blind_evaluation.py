from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.evaluation_models import BlindEvaluation
from app.ai.evaluation_report import blind_report, summarize
from app.auth.utils import create_token
from app.config import settings
from app.menu.models import CanonicalDish, MenuItem
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.preferences.models import Preference
from app.tracking.models import InteractionEvent, RecommendationImpression, RecommendationRequest
from app.users.models import User

PATH = "/api/v1/recommendations/evaluations/"
POINT = {"latitude": 21, "longitude": 105}
CUTOFF = datetime(2025, 1, 1, tzinfo=UTC)


def headers(uid=1):
    return {"Authorization": "Bearer " + create_token(uid, "access")}


@pytest.fixture
def evaluation_api(menu_api, monkeypatch):
    client, engine = menu_api
    monkeypatch.setattr(settings, "EVALUATION_CUTOFF", None)
    with Session(engine) as db:
        db.get(MenuItem, 2).is_available = True
        db.add(
            Preference(
                user_id=1,
                regions=["Bắc"],
                liked_ingredients=[],
                avoided_ingredients=[],
                spice_level=0,
                exploration_level=1,
            )
        )
        db.add(
            User(
                id=8,
                email="other@example.vn",
                full_name="Khách khác",
                hashed_password="unused",
                role="customer",
            )
        )
        db.commit()
    return client, engine


def start(client):
    response = client.post(PATH, headers=headers(), json=POINT)
    assert response.status_code == 201, response.text
    return response.json()


def test_customer_only_and_preference_required(evaluation_api):
    client, _ = evaluation_api
    assert client.post(PATH, json=POINT).status_code == 401
    for uid in (2, 3):
        assert client.post(PATH, json=POINT, headers=headers(uid)).status_code == 403
    missing = client.post(PATH, json=POINT, headers=headers(8))
    assert missing.status_code == 409 and missing.json()["error"]["code"] == "PREFERENCE_REQUIRED"
    for changes in ({"radius_km": 0}, {"latitude": 91}, {"is_preview": False}, {"top_k": 2}):
        assert client.post(PATH, json=POINT | changes, headers=headers()).status_code == 422


def test_blind_union_owned_exact_submission_and_isolated_report(evaluation_api):
    client, engine = evaluation_api
    sheet = start(client)
    assert set(sheet) == {"evaluation_id", "is_preview", "items"} and sheet["is_preview"]
    assert sorted(item["menu_item_id"] for item in sheet["items"]) == [1, 2]
    for item in sheet["items"]:
        assert set(item) == {"menu_item_id", "dish_name", "restaurant_name", "distance_km", "price"}
    path = PATH + sheet["evaluation_id"] + "/ratings"
    a, b = {"menu_item_id": 1, "relevant": True}, {"menu_item_id": 2, "relevant": False}

    def send(ratings, uid=1):
        return client.post(path, headers=headers(uid), json={"ratings": ratings}).status_code

    assert send([a, b], 8) == 404
    assert send([a, b], 2) == 403
    for invalid in (
        [],
        [a],
        [a, a, b],
        [a, b | {"menu_item_id": 9}],
        [a, b | {"relevant": "false"}],
        [a, b | {"rank": 1}],
    ):
        assert send(invalid) == 422
    assert send([a, b]) == 204
    assert send([b, a]) == 204
    assert send([a, b | {"relevant": True}]) == 409
    with Session(engine) as db:
        row = db.get(BlindEvaluation, UUID(sheet["evaluation_id"]))
        assert row.ratings == {"1": True, "2": False}
        assert row.baseline_ids == [1, 2] and row.fallback
        assert set(row.content_ids) == {1, 2}
        for model in (RecommendationRequest, RecommendationImpression, InteractionEvent):
            assert db.scalar(select(model)) is None
        assert "status" in blind_report(db)
        report = blind_report(db, preview=True)
        assert report["all"]["precision@2"]["ai"] == {"mean": 0.5, "ci95": None}
        assert report["all"]["precision@5"]["cases"] == 0
        assert report["shortage_rate"] == 1


def test_both_algorithms_respect_avoidance_and_empty_sheet(evaluation_api):
    client, engine = evaluation_api
    with Session(engine) as db:
        db.get(Preference, 1).avoided_ingredients = ["bò"]
        db.commit()
    sheet = start(client)
    assert sheet["items"] == []
    with Session(engine) as db:
        assert blind_report(db, preview=True)["empty"] == 1
        assert blind_report(db, preview=True)["submitted"] == 0


def add_order(db, mid, quantity, completed_at, simulated=False):
    order = Order(
        user_id=1,
        restaurant_id=1,
        status=OrderStatus.COMPLETED,
        delivery_address="Hà Nội",
        latitude=21,
        longitude=105,
        session_id=uuid4(),
        idempotency_key=uuid4(),
        total=40000 * quantity,
        payload_hash="a" * 64,
        created_at=CUTOFF - timedelta(days=2),
        is_simulated=simulated,
    )
    db.add(order)
    db.flush()
    db.add(
        OrderItem(
            order_id=order.id,
            menu_item_id=mid,
            quantity=quantity,
            snapshot_name="Món",
            snapshot_price=40000,
        )
    )
    db.add(
        OrderStatusHistory(
            order_id=order.id, actor_id=2, status=OrderStatus.COMPLETED, created_at=completed_at
        )
    )


def test_study_freezes_completion_history_and_excludes_simulated(evaluation_api, monkeypatch):
    client, engine = evaluation_api
    start(client)
    monkeypatch.setattr(settings, "EVALUATION_CUTOFF", datetime.now(UTC) + timedelta(days=1))
    assert client.post(PATH, headers=headers(), json=POINT).status_code == 409
    monkeypatch.setattr(settings, "EVALUATION_CUTOFF", CUTOFF)
    assert [item["menu_item_id"] for item in start(client)["items"]] == [2]
    with Session(engine) as db:
        db.get(MenuItem, 1).is_simulated = False
        db.get(CanonicalDish, 1).is_simulated = False
        before = CUTOFF - timedelta(hours=1)
        add_order(db, 1, 8, before)
        add_order(db, 2, 1, before)
        add_order(db, 2, 1, before)
        add_order(db, 1, 1, CUTOFF)
        add_order(db, 1, 1, before, simulated=True)
        db.commit()
    sheet = start(client)
    assert not sheet["is_preview"]
    with Session(engine) as db:
        row = db.get(BlindEvaluation, UUID(sheet["evaluation_id"]))
        assert row.baseline_ids == [2, 1] and row.has_history and not row.fallback
        assert blind_report(db)["started"] == 2
        assert blind_report(db, preview=True)["started"] == 1
        monkeypatch.setattr(settings, "EVALUATION_CUTOFF", before)
        assert blind_report(db)["started"] == 0


def test_full_sheet_real_pool_compares_original_top_fives(evaluation_api, monkeypatch):
    client, engine = evaluation_api
    monkeypatch.setattr(settings, "EVALUATION_CUTOFF", CUTOFF)
    with Session(engine) as db:
        # Món 1 mô phỏng bị loại. Món 2 và 7–10 đứng đầu theo mã, món 11 hợp khẩu vị.
        db.get(CanonicalDish, 2).region = "Nam"
        db.get(CanonicalDish, 3).region = "Bắc"
        for mid in range(7, 12):
            db.add(
                MenuItem(
                    id=mid,
                    name=f"Món {mid}",
                    price=40000,
                    restaurant_id=1,
                    canonical_dish_id=3 if mid == 11 else 2,
                    is_available=True,
                )
            )
        db.commit()
    sheet = start(client)
    ids = [item["menu_item_id"] for item in sheet["items"]]
    assert sorted(ids) == [2, 7, 8, 9, 10, 11]
    ratings = [{"menu_item_id": mid, "relevant": mid == 11} for mid in ids]
    result = client.post(
        PATH + sheet["evaluation_id"] + "/ratings", json={"ratings": ratings}, headers=headers()
    )
    assert result.status_code == 204
    with Session(engine) as db:
        report = blind_report(db)
        assert report["fixed_order_submissions"] == 1
        scores = report["new"]["precision@5"]
        assert scores["ai"]["mean"] == scores["difference"]["mean"] == 0.2
        assert scores["baseline"]["mean"] == 0


def test_paired_precision_and_cluster_intervals():
    def row(uid, relevant):
        return BlindEvaluation(
            user_id=uid,
            has_history=uid == 1,
            fallback=False,
            content_ids=[1, 2, 3, 4, 5],
            baseline_ids=[4, 5, 6, 7, 8],
            submitted_at=CUTOFF,
            ratings={str(mid): mid in relevant for mid in range(1, 9)},
        )

    rows = [row(1, [1, 2, 3, 4]), row(1, [1, 2, 3]), row(2, [5, 6, 7, 8])]
    report = summarize(rows)
    scores = report["all"]["precision@5"]
    assert scores["cases"] == 3 and scores["users"] == 2
    assert scores["ai"]["mean"] == pytest.approx(8 / 15, abs=1e-6)
    assert scores["baseline"]["mean"] == pytest.approx(5 / 15, abs=1e-6)
    assert scores["difference"] == {"mean": 0.2, "ci95": [-0.6, 0.6]}
    assert report["returning"]["precision@5"]["ai"] == {"mean": 0.7, "ci95": None}
    assert report["new"]["precision@5"]["ai"]["mean"] == 0.2
    assert report == summarize(rows)
