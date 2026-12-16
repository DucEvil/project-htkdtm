"""Tín hiệu đã có của từng khách trước khi tạo danh sách gợi ý."""

import math
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.feature_encoder import method_key
from app.menu.models import CanonicalDish, MenuItem
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.tracking.models import EventType, InteractionEvent


@dataclass
class TasteHistory:
    feedback: dict[int, float]
    ordered: set[int]
    method_vector: dict[str, float]

    @classmethod
    def load(cls, db: Session, user_id: int, cutoff: datetime | None = None) -> "TasteHistory":
        """Đọc đơn đã hoàn tất và phản hồi của khách bằng hai truy vấn theo món chuẩn."""
        before = cutoff if cutoff is not None else datetime.now(UTC)
        ratings = (
            select(CanonicalDish.id, CanonicalDish.method, func.avg(InteractionEvent.value))
            .select_from(InteractionEvent)
            .join(MenuItem, InteractionEvent.menu_item_id == MenuItem.id)
            .join(CanonicalDish, MenuItem.canonical_dish_id == CanonicalDish.id)
            .where(
                InteractionEvent.user_id == user_id,
                InteractionEvent.event_type == EventType.FEEDBACK,
                InteractionEvent.value.is_not(None),
                InteractionEvent.occurred_at < before,
                InteractionEvent.received_at < before,
            )
            .group_by(CanonicalDish.id, CanonicalDish.method)
        )
        purchases = (
            select(CanonicalDish.id, CanonicalDish.method)
            .select_from(Order)
            .join(OrderItem, OrderItem.order_id == Order.id)
            .join(MenuItem, MenuItem.id == OrderItem.menu_item_id)
            .join(CanonicalDish, CanonicalDish.id == MenuItem.canonical_dish_id)
            .where(
                Order.user_id == user_id,
                Order.status == OrderStatus.COMPLETED,
                Order.created_at < before,
                Order.history.any(
                    (OrderStatusHistory.status == OrderStatus.COMPLETED)
                    & (OrderStatusHistory.created_at < before)
                ),
            )
            .distinct()
        )
        if cutoff is not None:
            # Giữ nguyên quy tắc tách dữ liệu khi lập phiếu so sánh có mốc khóa.
            ratings = ratings.where(InteractionEvent.is_simulated.is_(False))
            purchases = purchases.where(Order.is_simulated.is_(False))

        ordered = {dish_id: method for dish_id, method in db.execute(purchases)}
        preferred = dict(ordered)
        feedback = {}
        for dish_id, method, value in db.execute(ratings):
            feedback[dish_id] = float(value)
            if value > 0.5:
                preferred[dish_id] = method
            else:
                # Phản hồi trực tiếp được ưu tiên hơn suy luận từ đơn cũ.
                preferred.pop(dish_id, None)

        # Một món chuẩn chỉ đóng góp một lần dù có nhiều cỡ phần, đơn hoặc phản hồi.
        methods = Counter(key for name in preferred.values() if (key := method_key(name)))
        norm = math.hypot(*methods.values())
        vector = {name: count / norm for name, count in methods.items()}
        return cls(feedback, set(ordered), vector)
