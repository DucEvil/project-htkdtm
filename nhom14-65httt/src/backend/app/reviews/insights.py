"""Tổng hợp nhận xét của một quán thành việc nên làm cho chủ quán."""

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.orders.models import Order, OrderItem
from app.restaurants import service as restaurants
from app.reviews import gemini
from app.reviews.models import Review, ReviewAnalysis, ReviewAspect
from app.reviews.schemas import (
    AnalyzeResult,
    AspectInsight,
    DishInsight,
    InsightAction,
    ReviewInsights,
    SentimentCounts,
    VendorReview,
    VendorReviewPage,
)
from app.reviews.sentiment import ASPECTS, NEGATIVE, NEUTRAL, POSITIVE, Reading, analyze

ADVICE = {
    "taste": "Nếm lại món trước giờ cao điểm, thống nhất định lượng gia vị và thời gian nấu.",
    "portion": "Kiểm tra định lượng từng phần và ghi rõ khẩu phần trong mô tả món.",
    "packaging": "Đổi sang hộp kín, tách riêng nước dùng và kiểm tra nắp trước khi giao.",
    "delivery": "Rút ngắn thời gian chờ, dùng túi giữ nhiệt và đối chiếu món trước khi đi.",
    "price": "So giá với quán cùng khu vực hoặc thêm phần nhỏ, combo để khách dễ chọn.",
}
# Ưu tiên xử lý khi vấn đề lặp lại và chiếm tỷ lệ đáng kể trong các lần được nhắc tới.
URGENT_COUNT, URGENT_RATE = 3, 0.4


@dataclass
class Row:
    review: Review
    dish: str
    reading: Reading
    source: str


def store(db: Session, review_id: int, reading: Reading, source: str) -> None:
    db.add(
        ReviewAnalysis(
            review_id=review_id,
            sentiment=reading.sentiment,
            source=source,
            aspects=[
                ReviewAspect(aspect=aspect, sentiment=sentiment)
                for aspect, sentiment in reading.aspects.items()
            ],
        )
    )


def load(db: Session, restaurant_id: int, days: int | None) -> list[Row]:
    """Đánh giá mới nhất trước; nhận xét chưa lưu kết quả được đọc tại chỗ bằng từ điển."""
    query = (
        select(Review, OrderItem.snapshot_name, ReviewAnalysis)
        .join(Order, Order.id == Review.order_id)
        .join(
            OrderItem,
            (OrderItem.order_id == Review.order_id)
            & (OrderItem.menu_item_id == Review.menu_item_id),
        )
        .outerjoin(ReviewAnalysis, ReviewAnalysis.review_id == Review.id)
        .options(selectinload(ReviewAnalysis.aspects))
        .where(Order.restaurant_id == restaurant_id)
        .order_by(Review.created_at.desc(), Review.id.desc())
    )
    if days is not None:
        query = query.where(Review.created_at >= restaurants.utcnow() - timedelta(days=days))
    rows = []
    for review, dish, saved in db.execute(query).all():
        if saved is None:
            rows.append(Row(review, dish, analyze(review.comment, review.rating), "rules"))
        else:
            reading = Reading(saved.sentiment, {a.aspect: a.sentiment for a in saved.aspects})
            rows.append(Row(review, dish, reading, saved.source))
    return rows


def review_page(
    db: Session,
    restaurant_id: int,
    *,
    days: int | None,
    rating: int | None,
    sentiment: str | None,
    aspect: str | None,
    offset: int,
    limit: int,
) -> VendorReviewPage:
    def keep(row: Row) -> bool:
        if rating is not None and row.review.rating != rating:
            return False
        # Có khía cạnh thì cảm xúc áp cho chính khía cạnh đó.
        found = row.reading.sentiment if aspect is None else row.reading.aspects.get(aspect)
        return found is not None and sentiment in (None, found)

    rows = [row for row in load(db, restaurant_id, days) if keep(row)]
    return VendorReviewPage(
        items=[
            VendorReview(
                id=row.review.id,
                menu_item_id=row.review.menu_item_id,
                dish_name=row.dish,
                rating=row.review.rating,
                comment=row.review.comment,
                created_at=row.review.created_at,
                sentiment=row.reading.sentiment,
                aspects=row.reading.aspects,
            )
            for row in rows[offset : offset + limit]
        ],
        total=len(rows),
        offset=offset,
        limit=limit,
    )


def _aspects(rows: list[Row]) -> list[AspectInsight]:
    result = []
    for aspect, label in ASPECTS.items():
        counts = Counter(row.reading.aspects.get(aspect) for row in rows)
        mentions = counts[POSITIVE] + counts[NEUTRAL] + counts[NEGATIVE]
        if mentions:
            result.append(
                AspectInsight(
                    aspect=aspect,
                    label=label,
                    mentions=mentions,
                    positive=counts[POSITIVE],
                    neutral=counts[NEUTRAL],
                    negative=counts[NEGATIVE],
                    negative_rate=round(counts[NEGATIVE] / mentions, 4),
                )
            )
    return sorted(result, key=lambda item: (-item.negative, -item.mentions))


def _actions(aspects: list[AspectInsight], rows: list[Row]) -> list[InsightAction]:
    actions = []
    for item in aspects:
        if not item.negative:
            continue
        quotes = [
            row.review.comment
            for row in rows
            if row.review.comment and row.reading.aspects.get(item.aspect) == NEGATIVE
        ]
        urgent = item.negative >= URGENT_COUNT and item.negative_rate >= URGENT_RATE
        actions.append(
            InsightAction(
                aspect=item.aspect,
                label=item.label,
                priority="high" if urgent else "watch",
                reason=f"{item.negative}/{item.mentions} lượt nhắc tới là chê",
                advice=ADVICE[item.aspect],
                quotes=quotes[:2],
            )
        )
    # Sắp xếp ổn định: trong cùng mức ưu tiên giữ thứ tự số lượt chê.
    return sorted(actions, key=lambda action: action.priority != "high")


def _dishes(rows: list[Row]) -> list[DishInsight]:
    grouped: dict[int, list[Row]] = {}
    for row in rows:
        grouped.setdefault(row.review.menu_item_id, []).append(row)
    dishes = [
        DishInsight(
            menu_item_id=item_id,
            name=group[0].dish,
            reviews=len(group),
            negative=sum(row.reading.sentiment == NEGATIVE for row in group),
            average_rating=round(sum(row.review.rating for row in group) / len(group), 2),
        )
        for item_id, group in grouped.items()
    ]
    return sorted(
        (dish for dish in dishes if dish.negative),
        key=lambda dish: (-dish.negative, dish.average_rating, dish.menu_item_id),
    )[:5]


def build(db: Session, restaurant_id: int, days: int | None) -> ReviewInsights:
    rows = load(db, restaurant_id, days)
    sentiments = Counter(row.reading.sentiment for row in rows)
    aspects = _aspects(rows)
    ratings = [row.review.rating for row in rows]
    return ReviewInsights(
        days=days,
        total=len(rows),
        average_rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
        sentiments=SentimentCounts(
            positive=sentiments[POSITIVE],
            neutral=sentiments[NEUTRAL],
            negative=sentiments[NEGATIVE],
        ),
        aspects=aspects,
        actions=_actions(aspects, rows),
        dishes=_dishes(rows),
        ai_configured=gemini.configured(),
        analyzed_by_ai=sum(row.source == "gemini" for row in rows),
    )


def analyze_pending(db: Session, restaurant_id: int | None = None) -> AnalyzeResult:
    """Lưu kết quả cho một lô: nhận xét chưa đọc, và bản từ điển khi đã có Gemini."""
    use_ai = gemini.configured()
    stale = ReviewAnalysis.review_id.is_(None)
    if use_ai:
        stale = stale | ((ReviewAnalysis.source == "rules") & (Review.comment != ""))
    query = (
        select(Review.id, Review.comment, Review.rating)
        .outerjoin(ReviewAnalysis, ReviewAnalysis.review_id == Review.id)
        .where(stale)
    )
    if restaurant_id is not None:
        query = query.join(Order, Order.id == Review.order_id).where(
            Order.restaurant_id == restaurant_id
        )
    pending = db.execute(query.order_by(Review.id.desc()).limit(gemini.BATCH)).all()
    db.rollback()  # Không giữ kết nối trong lúc chờ Gemini.
    texts = [row for row in pending if row.comment]
    found = gemini.read_comments([(row.comment, row.rating) for row in texts])
    answers = {texts[i].id: reading for i, reading in found.items()}
    if pending:
        ids = [row.id for row in pending]
        try:
            db.execute(delete(ReviewAspect).where(ReviewAspect.review_id.in_(ids)))
            db.execute(delete(ReviewAnalysis).where(ReviewAnalysis.review_id.in_(ids)))
            for row in pending:
                answer = answers.get(row.id)
                reading = answer or analyze(row.comment, row.rating)
                store(db, row.id, reading, "gemini" if answer else "rules")
            db.commit()
        except IntegrityError:
            # Hai yêu cầu chạy cùng lúc: giữ kết quả của yêu cầu đã lưu trước.
            db.rollback()
            return AnalyzeResult(analyzed=0, by_ai=0, ai_configured=use_ai)
    return AnalyzeResult(analyzed=len(pending), by_ai=len(answers), ai_configured=use_ai)
