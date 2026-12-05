"""Order → recommendation attribution (last click, same user and session, 30 minutes).

The SQL view fact_order_item.is_rec_attributed implements the same rule for Power BI;
validation.attribution_consistency() checks that both stay in agreement.
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.orders.models import Order, OrderStatus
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
