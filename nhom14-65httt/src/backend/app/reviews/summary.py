"""Tổng hợp điểm đánh giá trung bình và số lượt đánh giá theo quán hoặc theo món."""

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.menu.models import MenuItem
from app.reviews.models import Review

RatingSummary = tuple[float | None, int]


def restaurant_rating_summaries(
    db: Session, restaurant_ids: Iterable[int]
) -> dict[int, RatingSummary]:
    """Trả về {restaurant_id: (average_rating, review_count)} trong một truy vấn."""
    ids = list(set(restaurant_ids))
    if not ids:
        return {}
    rows = db.execute(
        select(MenuItem.restaurant_id, func.avg(Review.rating), func.count(Review.id))
        .join(MenuItem, MenuItem.id == Review.menu_item_id)
        .where(MenuItem.restaurant_id.in_(ids))
        .group_by(MenuItem.restaurant_id)
    ).all()
    return {
        restaurant_id: (round(float(avg), 2) if avg is not None else None, int(count))
        for restaurant_id, avg, count in rows
    }


def menu_item_rating_summaries(db: Session, item_ids: Iterable[int]) -> dict[int, RatingSummary]:
    """Trả về {menu_item_id: (average_rating, review_count)} trong một truy vấn."""
    ids = list(set(item_ids))
    if not ids:
        return {}
    rows = db.execute(
        select(Review.menu_item_id, func.avg(Review.rating), func.count(Review.id))
        .where(Review.menu_item_id.in_(ids))
        .group_by(Review.menu_item_id)
    ).all()
    return {
        item_id: (round(float(avg), 2) if avg is not None else None, int(count))
        for item_id, avg, count in rows
    }


def dish_and_restaurant_rating_summaries(
    db: Session, restaurant_ids: Iterable[int]
) -> tuple[dict[int, RatingSummary], dict[int, RatingSummary]]:
    """Trả về đồng thời điểm theo món và theo quán của các quán chỉ trong một truy vấn."""
    rids = list(set(restaurant_ids))
    if not rids:
        return {}, {}
    rows = db.execute(
        select(
            MenuItem.restaurant_id,
            Review.menu_item_id,
            func.sum(Review.rating),
            func.count(Review.id),
        )
        .join(MenuItem, MenuItem.id == Review.menu_item_id)
        .where(MenuItem.restaurant_id.in_(rids))
        .group_by(MenuItem.restaurant_id, Review.menu_item_id)
    ).all()
    item_summaries: dict[int, RatingSummary] = {}
    rest_totals: dict[int, list[int]] = {}
    for restaurant_id, item_id, rating_sum, count in rows:
        total = int(rating_sum)
        cnt = int(count)
        item_summaries[item_id] = (round(total / cnt, 2), cnt)
        acc = rest_totals.setdefault(restaurant_id, [0, 0])
        acc[0] += total
        acc[1] += cnt
    rest_summaries = {
        rid: (round(total / cnt, 2), cnt) for rid, (total, cnt) in rest_totals.items()
    }
    return item_summaries, rest_summaries

