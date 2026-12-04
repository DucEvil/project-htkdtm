from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.orders.models import Order
from app.tracking.models import EventType, InteractionEvent

ATTRIBUTION_WINDOW = timedelta(minutes=30)
VALID_ORDER_STATUSES = {"pending", "confirmed", "preparing", "delivering", "completed"}


def attributed_clicks(
    db: Session,
    *,
    session_id: str,
    menu_item_id: int,
    order_created_at: datetime,
) -> list[InteractionEvent]:
    """Find the qualifying click for an order and menu item."""
    return list(
        db.scalars(
            select(InteractionEvent)
            .where(
                InteractionEvent.session_id == session_id,
                InteractionEvent.menu_item_id == menu_item_id,
                InteractionEvent.event_type == EventType.CLICK,
                InteractionEvent.occurred_at <= order_created_at,
                InteractionEvent.occurred_at
                >= order_created_at - ATTRIBUTION_WINDOW,
            )
            .order_by(InteractionEvent.occurred_at.desc())
        )
    )


def is_attributed(
    db: Session,
    order: Order,
    menu_item_id: int,
) -> bool:
    if order.status.value not in VALID_ORDER_STATUSES:
        return False
    return bool(attributed_clicks(
        db,
        session_id=str(order.session_id),
        menu_item_id=menu_item_id,
        order_created_at=order.created_at,
    ))
