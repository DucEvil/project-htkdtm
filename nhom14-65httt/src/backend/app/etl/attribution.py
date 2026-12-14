"""Order → recommendation attribution (last click, same user and session, 30 minutes).

The SQL view fact_order_item.is_rec_attributed implements the same rule for Power BI;
validation.attribution_consistency() checks that both stay in agreement.
"""

from bisect import bisect_right
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.orders.models import Order, OrderItem, OrderStatus
from app.tracking.models import EventType, InteractionEvent, RecommendationImpression

ATTRIBUTION_WINDOW = timedelta(minutes=30)
INVALID_ORDER_STATUSES = {OrderStatus.CANCELLED, OrderStatus.REJECTED}


def _displayed_impression():
    return and_(
        RecommendationImpression.request_id == InteractionEvent.request_id,
        RecommendationImpression.menu_item_id == InteractionEvent.menu_item_id,
        RecommendationImpression.displayed_at <= InteractionEvent.occurred_at,
    )


def attributed_clicks(
    db: Session,
    *,
    user_id: int,
    session_id,
    menu_item_id: int,
    order_created_at: datetime,
) -> list[InteractionEvent]:
    """Recommendation clicks that qualify an order line, most recent first."""
    order_created_at = _normalize_utc(order_created_at)
    return list(
        db.scalars(
            select(InteractionEvent)
            .join(RecommendationImpression, _displayed_impression())
            .where(
                InteractionEvent.user_id == user_id,
                InteractionEvent.session_id == session_id,
                InteractionEvent.menu_item_id == menu_item_id,
                InteractionEvent.request_id.is_not(None),
                InteractionEvent.event_type == EventType.CLICK,
                InteractionEvent.occurred_at <= order_created_at,
                InteractionEvent.occurred_at >= order_created_at - ATTRIBUTION_WINDOW,
            )
            .order_by(InteractionEvent.occurred_at.desc(), InteractionEvent.event_id.desc())
        )
    )


def is_attributed(db: Session, order: Order, menu_item_id: int) -> bool:
    if order.status in INVALID_ORDER_STATUSES:
        return False
    return bool(
        attributed_clicks(
            db,
            user_id=order.user_id,
            session_id=order.session_id,
            menu_item_id=menu_item_id,
            order_created_at=order.created_at,
        )
    )


def _normalize_utc(value: datetime) -> datetime:
    """Chuẩn hóa timestamp về UTC-aware (SQLite trả naive UTC cho TIMESTAMPTZ)."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _last_click_index(sorted_click_times: list[datetime], order_created_at: datetime) -> int | None:
    idx = bisect_right(sorted_click_times, order_created_at) - 1
    if idx < 0 or sorted_click_times[idx] < order_created_at - ATTRIBUTION_WINDOW:
        return None
    return idx


def bulk_attributed_impressions(db: Session) -> dict[int, int | None]:
    """Map each order line to its winning impression with at most two OLTP queries."""
    order_rows = db.execute(
        select(
            OrderItem.id,
            OrderItem.menu_item_id,
            Order.user_id,
            Order.session_id,
            Order.status,
            Order.created_at,
        ).join(Order, OrderItem.order_id == Order.id)
    ).all()
    if not order_rows:
        return {}

    result: dict[int, int | None] = {}
    eligible: list[tuple[int, int, object, int, datetime]] = []
    for item_id, menu_item_id, user_id, session_id, status, created_at in order_rows:
        if status in INVALID_ORDER_STATUSES:
            result[item_id] = None
        else:
            eligible.append(
                (item_id, user_id, session_id, menu_item_id, _normalize_utc(created_at))
            )

    if not eligible:
        return result

    min_at = min(row[4] for row in eligible) - ATTRIBUTION_WINDOW
    max_at = max(row[4] for row in eligible)

    eligible_order_exists = (
        select(1)
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .where(
            Order.status.notin_(INVALID_ORDER_STATUSES),
            Order.user_id == InteractionEvent.user_id,
            Order.session_id == InteractionEvent.session_id,
            OrderItem.menu_item_id == InteractionEvent.menu_item_id,
        )
        .exists()
    )
    click_rows = db.execute(
        select(
            InteractionEvent.user_id,
            InteractionEvent.session_id,
            InteractionEvent.menu_item_id,
            InteractionEvent.occurred_at,
            InteractionEvent.event_id,
            RecommendationImpression.id,
        )
        .join_from(InteractionEvent, RecommendationImpression, _displayed_impression())
        .where(
            InteractionEvent.event_type == EventType.CLICK,
            InteractionEvent.request_id.is_not(None),
            InteractionEvent.occurred_at >= min_at,
            InteractionEvent.occurred_at <= max_at,
            eligible_order_exists,
        )
    ).all()

    # The last UUID wins when the browser timestamps multiple clicks identically.
    clicks_by_key = defaultdict(list)
    for user_id, session_id, menu_item_id, occurred_at, event_id, impression_id in click_rows:
        clicks_by_key[(user_id, session_id, menu_item_id)].append(
            (_normalize_utc(occurred_at), event_id, impression_id)
        )
    times_by_key = {}
    for key, clicks in clicks_by_key.items():
        clicks.sort()
        times_by_key[key] = [click[0] for click in clicks]

    for item_id, user_id, session_id, menu_item_id, created_at in eligible:
        key = (user_id, session_id, menu_item_id)
        idx = _last_click_index(times_by_key.get(key, []), created_at)
        result[item_id] = None if idx is None else clicks_by_key[key][idx][2]

    return result


def bulk_attribution_flags(db: Session) -> dict[int, bool]:
    return {item: imp is not None for item, imp in bulk_attributed_impressions(db).items()}
