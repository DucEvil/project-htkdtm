"""Đọc nhận xét, tổng hợp cho chủ quán, phân quyền và dự phòng khi Gemini lỗi."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.config import settings
from app.orders.models import Order, OrderItem, OrderStatus
from app.reviews import gemini, insights
from app.reviews.models import Review, ReviewAnalysis, ReviewAspect
from app.reviews.sentiment import analyze
from scripts import evaluate_reviews, seed_review_demo

PATH = "/api/v1/vendor/reviews"
COMMENTS = [
    (2, "Nước dùng ngon nhưng giao quá chậm."),
    (1, "Món nguội ngắt."),
    (2, "Giao muộn, hộp bị đổ."),
    (5, "Giao nhanh, giá rẻ."),
    (5, ""),
]


def auth(uid):
    return {} if uid is None else {"Authorization": "Bearer " + create_token(uid, "access")}


def add_review(db, review_id, rating, comment, *, restaurant=1, item=1, created_at=None):
    db.add(
        Order(
            id=review_id,
            user_id=1,
            restaurant_id=restaurant,
            status=OrderStatus.COMPLETED,
            total=40000,
            delivery_address="Địa chỉ thử nghiệm",
            latitude=21,
            longitude=105.8,
            session_id=uuid4(),
            idempotency_key=uuid4(),
            payload_hash="a" * 64,
        )
    )
    db.flush()
    db.add(
        OrderItem(
            order_id=review_id,
            menu_item_id=item,
            quantity=1,
            snapshot_price=40000,
            snapshot_name=f"Món {item} lúc mua",
        )
    )
    db.flush()
    db.add(
        Review(
            id=review_id,
            order_id=review_id,
            menu_item_id=item,
            user_id=1,
            rating=rating,
            comment=comment,
            created_at=created_at or datetime(2026, 11, 20, 5, tzinfo=UTC),
        )
    )


@pytest.fixture
def api(menu_api, monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    client, engine = menu_api
    with Session(engine) as db:
        for index, (rating, comment) in enumerate(COMMENTS, 1):
            add_review(db, index, rating, comment)
        add_review(db, 90, 1, "Giao chậm, nguội.", restaurant=2, item=3)
        db.commit()
    return client, engine


@pytest.mark.parametrize(
    "comment,rating,sentiment,aspects",
    [
        ("Vỏ bánh mềm, không bị khô.", 4, "positive", {"taste": "positive"}),
        ("Không ngon, thịt dai.", 2, "negative", {"taste": "negative"}),
        ("Nước chấm ngon", 5, "positive", {"taste": "positive"}),  # "chấm" không phải "chậm"
        ("giao cham, gia re", 3, "neutral", {"delivery": "negative", "price": "positive"}),
        ("Ngonnnnn", 5, "positive", {"taste": "positive"}),
        ("Bình thường.", 3, "neutral", {}),
        ("", 1, "negative", {}),
        ("", 5, "positive", {}),
    ],
)
def test_dictionary_reads_vietnamese(comment, rating, sentiment, aspects):
    reading = analyze(comment, rating)
    assert (reading.sentiment, reading.aspects) == (sentiment, aspects)


@pytest.mark.parametrize("uid,expected", [(None, 401), (1, 403), (3, 403), (5, 404)])
@pytest.mark.parametrize("method,path", [("get", ""), ("get", "/insights"), ("post", "/analyze")])
def test_only_vendor_with_restaurant(api, uid, expected, method, path):
    assert getattr(api[0], method)(PATH + path, headers=auth(uid)).status_code == expected


def test_insights_rank_problem_and_give_action(api):
    response = api[0].get(PATH + "/insights", headers=auth(2))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["total"] == 5  # Không lẫn đánh giá của quán khác.
    delivery = body["aspects"][0]
    assert (delivery["aspect"], delivery["negative"], delivery["positive"]) == ("delivery", 3, 1)
    first = body["actions"][0]
    assert (first["aspect"], first["priority"]) == ("delivery", "high")
    assert first["reason"] == "3/4 lượt nhắc tới là chê"
    assert set(first["quotes"]) <= {comment for _, comment in COMMENTS}
    assert {a["aspect"]: a["priority"] for a in body["actions"]}["packaging"] == "watch"
    assert body["dishes"][0]["menu_item_id"] == 1
    assert body["ai_configured"] is False


def test_restaurant_without_reviews_has_empty_insights(api):
    body = api[0].get(PATH + "/insights?days=1", headers=auth(2)).json()
    assert (body["total"], body["average_rating"], body["actions"]) == (0, None, [])


def test_review_list_filters_and_hides_customer(api):
    client, _ = api
    body = client.get(PATH + "?aspect=delivery&sentiment=negative", headers=auth(2)).json()
    assert body["total"] == 3
    assert not {"order_id", "user_id"} & set(body["items"][0])
    assert client.get(PATH + "?rating=5", headers=auth(2)).json()["total"] == 2
    page = client.get(PATH + "?limit=2&offset=4", headers=auth(2)).json()
    assert (len(page["items"]), page["total"]) == (1, 5)
    for query in ("aspect=abc", "sentiment=ok", "rating=6", "days=0", "limit=101"):
        assert client.get(f"{PATH}?{query}", headers=auth(2)).status_code == 422


def test_analyze_saves_once_and_feeds_bi_view(api):
    client, engine = api
    first = client.post(PATH + "/analyze", headers=auth(2)).json()
    assert first == {"analyzed": 5, "by_ai": 0, "ai_configured": False}
    assert client.post(PATH + "/analyze", headers=auth(2)).json()["analyzed"] == 0
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ReviewAnalysis)) == 5
        assert db.get(ReviewAspect, (1, "delivery")).sentiment == "negative"


def gemini_answer(rows, status=200):
    body = {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(rows)}]}}]
    }
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://example.test"))


def test_gemini_upgrades_saved_results_without_customer_data(api, monkeypatch):
    client, engine = api
    client.post(PATH + "/analyze", headers=auth(2))
    sent = []

    def post(_url, **kwargs):
        sent.append(kwargs["json"]["contents"][0]["parts"][0]["text"])
        count = len(json.loads(sent[-1]))
        aspects = [{"aspect": "price", "sentiment": "negative"}]
        rows = [{"index": i, "sentiment": "negative", "aspects": aspects} for i in range(count)]
        return gemini_answer(rows + [{"index": 99, "sentiment": "neutral", "aspects": []}])

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini.httpx, "post", post)
    result = client.post(PATH + "/analyze", headers=auth(2)).json()
    assert result == {"analyzed": 4, "by_ai": 4, "ai_configured": True}
    assert all(set(row) == {"index", "rating", "comment"} for row in json.loads(sent[0]))
    # Đã có kết quả Gemini thì không gọi lại.
    assert client.post(PATH + "/analyze", headers=auth(2)).json()["analyzed"] == 0
    assert len(sent) == 1
    body = client.get(PATH + "/insights", headers=auth(2)).json()
    assert body["analyzed_by_ai"] == 4
    assert [a["aspect"] for a in body["aspects"]] == ["price"]


@pytest.mark.parametrize("failure", ["timeout", "http", "json"])
def test_gemini_failure_falls_back_to_dictionary(api, monkeypatch, failure):
    def post(_url, **_kwargs):
        if failure == "timeout":
            raise httpx.ReadTimeout("chậm")
        return gemini_answer({"sai": "kiểu"}, 429 if failure == "http" else 200)

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini.httpx, "post", post)
    result = api[0].post(PATH + "/analyze", headers=auth(2)).json()
    assert result == {"analyzed": 5, "by_ai": 0, "ai_configured": True}
    with Session(api[1]) as db:
        assert set(db.scalars(select(ReviewAnalysis.source))) == {"rules"}


def test_new_review_is_analyzed_immediately(api):
    client, engine = api
    with Session(engine) as db:
        add_review(db, 50, 5, "")
        db.flush()
        db.delete(db.get(Review, 50))
        db.commit()
    response = client.post(
        "/api/v1/orders/50/review",
        headers=auth(1),
        json={"menu_item_id": 1, "rating": 2, "comment": "Hộp bị tràn nước."},
    )
    assert response.status_code == 201
    with Session(engine) as db:
        saved = db.get(ReviewAnalysis, response.json()["id"])
        assert (saved.source, saved.sentiment) == ("rules", "negative")
        assert [a.aspect for a in saved.aspects] == ["packaging"]


def test_demo_seed_is_repeatable_and_resets(api):
    _, engine = api
    email = "vendor-demo@example.vn"
    with Session(engine) as db:
        db.execute(text("UPDATE users SET email = :email WHERE id = 2"), {"email": email})
        before = db.scalar(select(func.count()).select_from(Review))
        for _ in range(2):
            seed_review_demo.seed(db, email, datetime.now(UTC) - timedelta(hours=1))
            db.flush()
            db.expunge_all()
        after = db.scalar(select(func.count()).select_from(Review))
        assert after == before + len(seed_review_demo.REVIEWS)
        db.expire_all()
        actions = insights.build(db, 1, None).actions
        assert (actions[0].aspect, actions[0].priority) == ("delivery", "high")
        assert seed_review_demo.reset(db) == seed_review_demo.CUSTOMERS
        assert db.scalar(select(func.count()).select_from(Review)) == before


def test_labelled_set_is_valid_and_dictionary_keeps_minimum_quality():
    rows = json.loads(evaluate_reviews.LABELS.read_text(encoding="utf-8"))
    readings = [analyze(row["comment"], row["rating"]) for row in rows]
    result = evaluate_reviews.score(rows, readings)
    assert result["accuracy"] >= 0.8
    assert result["f1"] >= 0.75
