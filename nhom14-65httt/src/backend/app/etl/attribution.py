"""Order → recommendation attribution (last click, same user and session, 30 minutes).

The SQL view fact_order_item.is_rec_attributed implements the same rule for Power BI;
validation.attribution_consistency() checks that both stay in agreement.
"""

from bisect import bisect_right
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.orders.models import Order, OrderItem, OrderStatus
from app.tracking.models import EventType, InteractionEvent

ATTRIBUTION_WINDOW = timedelta(minutes=30)
INVALID_ORDER_STATUSES = {OrderStatus.CANCELLED, OrderStatus.REJECTED}


def attributed_clicks(
    db: Session,
    *,
    user_id: int,
    session_id,
    menu_item_id: int,
    order_created_at: datetime,
) -> list[InteractionEvent]:
    """Recommendation clicks that qualify an order line, most recent first."""
    return list(
        db.scalars(
            select(InteractionEvent)
            .where(
                InteractionEvent.user_id == user_id,
                InteractionEvent.session_id == session_id,
                InteractionEvent.menu_item_id == menu_item_id,
                InteractionEvent.request_id.is_not(None),
                InteractionEvent.event_type == EventType.CLICK,
                InteractionEvent.occurred_at <= order_created_at,
                InteractionEvent.occurred_at >= order_created_at - ATTRIBUTION_WINDOW,
            )
            .order_by(InteractionEvent.occurred_at.desc())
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


def _has_qualifying_click(sorted_click_times: list[datetime], order_created_at: datetime) -> bool:
    """Kiểm tra có ít nhất một click nằm trong [order_created_at - 30m, order_created_at]."""
    idx = bisect_right(sorted_click_times, order_created_at) - 1
    return idx >= 0 and sorted_click_times[idx] >= order_created_at - ATTRIBUTION_WINDOW


def bulk_attribution_flags(db: Session) -> dict[int, bool]:
    """Tính cờ quy thuộc Python cho mọi OrderItem từ OLTP bằng tối đa 2 truy vấn SELECT."""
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

    flags: dict[int, bool] = {}
    eligible: list[tuple[int, int, object, int, datetime]] = []
    for item_id, menu_item_id, user_id, session_id, status, created_at in order_rows:
        if status in INVALID_ORDER_STATUSES:
            flags[item_id] = False
        else:
            eligible.append(
                (item_id, user_id, session_id, menu_item_id, _normalize_utc(created_at))
            )

    if not eligible:
        return flags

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
        ).where(
            InteractionEvent.event_type == EventType.CLICK,
            InteractionEvent.request_id.is_not(None),
            InteractionEvent.occurred_at >= min_at,
            InteractionEvent.occurred_at <= max_at,
            eligible_order_exists,
        )
    ).all()

    clicks_by_key: dict[tuple[int, object, int], list[datetime]] = defaultdict(list)
    for user_id, session_id, menu_item_id, occurred_at in click_rows:
        clicks_by_key[(user_id, session_id, menu_item_id)].append(_normalize_utc(occurred_at))
    for times in clicks_by_key.values():
        times.sort()

    for item_id, user_id, session_id, menu_item_id, created_at in eligible:
        times = clicks_by_key.get((user_id, session_id, menu_item_id))
        flags[item_id] = bool(times) and _has_qualifying_click(times, created_at)

    return flags
