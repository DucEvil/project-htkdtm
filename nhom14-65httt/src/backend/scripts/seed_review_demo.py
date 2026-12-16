"""Nạp 24 đánh giá khen/chê cho một quán để trình diễn trang phân tích đánh giá.

    python -m scripts.seed_review_demo --vendor hanoi.vendor001@viviet.local
    python -m scripts.seed_review_demo --reset      # chỉ gỡ dữ liệu của script này

Mọi khách, đơn và đánh giá tạo ở đây đều có ``is_simulated = TRUE``. Chạy lại sẽ thay bộ cũ.
"""

import argparse
import secrets
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.utils import hash_password
from app.database import SessionLocal
from app.menu.models import MenuItem
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.restaurants.models import Restaurant, RestaurantMembership
from app.reviews import insights
from app.reviews.models import Review
from app.reviews.sentiment import analyze
from app.users.models import User, UserRole

PREFIX, DOMAIN = "danhgia.khach", "@viviet.local"
CUSTOMERS = 8
# Kịch bản: món ngon, giá ổn, nhưng giao chậm và đóng gói kém lặp lại nhiều lần.
REVIEWS = (
    (2, "Đồ ăn ngon nhưng giao quá chậm, đến nơi đã nguội ngắt."),
    (1, "Chờ hơn một tiếng mới có, gọi quán không nghe máy."),
    (2, "Hộp bị đổ nước ra ngoài, đóng gói cẩu thả."),
    (3, "Vị ổn, tiếc là món nguội khi nhận."),
    (2, "Giao thiếu nước chấm, lại còn giao muộn."),
    (2, "Nắp hộp hở, nước dùng tràn hết ra túi."),
    (3, "Phần ăn hơi ít so với giá."),
    (1, "Giao sai món, thất vọng."),
    (2, "giao cham qua, do an nguoi het"),
    (3, "Hơi nhạt so với mong đợi."),
    (2, "Hộp móp méo, rau bị nát."),
    (3, "Giá hơi đắt, khẩu phần nhỏ."),
    (5, "Thịt mềm, nước dùng đậm đà."),
    (5, "Rất ngon, sẽ đặt lại."),
    (4, "Món thơm, không hề ngấy."),
    (5, "Giá hợp lý, phần ăn đầy đặn."),
    (4, "Ngon, vừa miệng, rau tươi."),
    (5, "Quán nấu chuẩn vị, cả nhà đều thích."),
    (4, "Đồ ăn giòn, nước chấm ngon."),
    (5, "Giao nhanh, đồ ăn vẫn nóng."),
    (4, "Ngon, giá rẻ, ăn no."),
    (5, "Đóng gói cẩn thận, món ngon."),
    (4, "Bánh dẻo, nhân đậm vị."),
    (3, "Bình thường."),
)
STEPS = (
    (OrderStatus.PENDING, 0),
    (OrderStatus.CONFIRMED, 2),
    (OrderStatus.PREPARING, 6),
    (OrderStatus.DELIVERING, 25),
    (OrderStatus.COMPLETED, 45),
)


def reset(db: Session) -> int:
    users = list(
        db.scalars(
            select(User.id).where(
                User.email.like(f"{PREFIX}%{DOMAIN}"), User.is_simulated.is_(True)
            )
        )
    )
    if not users:
        return 0
    orders = select(Order.id).where(Order.user_id.in_(users))
    for statement in (
        delete(Review).where(Review.order_id.in_(orders)),
        delete(OrderStatusHistory).where(OrderStatusHistory.order_id.in_(orders)),
        delete(OrderItem).where(OrderItem.order_id.in_(orders)),
        delete(Order).where(Order.user_id.in_(users)),
        delete(User).where(User.id.in_(users)),
    ):
        db.execute(statement.execution_options(synchronize_session=False))
    return len(users)


def seed(db: Session, vendor_email: str, now: datetime | None = None) -> str:
    """Caller quản lý transaction. Trả tên quán đã nạp."""
    now = now or datetime.now(UTC)
    vendor = db.scalar(select(User).where(User.email == vendor_email))
    membership = db.get(RestaurantMembership, vendor.id) if vendor else None
    if membership is None:
        raise ValueError(f"Không tìm thấy chủ quán {vendor_email} có liên kết quán.")
    restaurant = db.get(Restaurant, membership.restaurant_id)
    menu = db.scalars(
        select(MenuItem)
        .where(MenuItem.restaurant_id == restaurant.id, MenuItem.is_available.is_(True))
        .order_by(MenuItem.id)
        .limit(5)
    ).all()
    if not menu:
        raise ValueError("Quán chưa có món đang bán.")
    reset(db)
    password = hash_password(secrets.token_urlsafe(16))  # Không dùng để đăng nhập.
    customers = [
        User(
            email=f"{PREFIX}{i + 1:02d}{DOMAIN}",
            full_name=f"Khách mô phỏng {i + 1:02d}",
            hashed_password=password,
            role=UserRole.CUSTOMER,
            is_simulated=True,
            created_at=now - timedelta(days=60),
        )
        for i in range(CUSTOMERS)
    ]
    db.add_all(customers)
    db.flush()
    for index, (rating, comment) in enumerate(REVIEWS):
        # Trộn thứ tự để khen và chê xen kẽ trong 28 ngày gần nhất.
        ordered_at = now - timedelta(days=1 + (index * 7) % 28, hours=index % 5)
        customer, item = customers[index % CUSTOMERS], menu[index % len(menu)]
        key = uuid4()
        order = Order(
            user_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.COMPLETED,
            total=item.price,
            delivery_address="Địa chỉ mô phỏng, Hà Nội",
            latitude=restaurant.latitude,
            longitude=restaurant.longitude,
            session_id=uuid4(),
            idempotency_key=key,
            payload_hash=sha256(key.bytes).hexdigest(),
            is_simulated=True,
            created_at=ordered_at,
        )
        order.items = [
            OrderItem(
                menu_item_id=item.id,
                quantity=1,
                snapshot_price=item.price,
                snapshot_name=item.name,
            )
        ]
        db.add(order)
        db.flush()
        db.add_all(
            OrderStatusHistory(
                order_id=order.id,
                status=status,
                actor_id=customer.id if status == OrderStatus.PENDING else vendor.id,
                created_at=ordered_at + timedelta(minutes=minutes),
            )
            for status, minutes in STEPS
        )
        review = Review(
            order_id=order.id,
            menu_item_id=item.id,
            user_id=customer.id,
            rating=rating,
            comment=comment,
            is_simulated=True,
            created_at=ordered_at + timedelta(hours=2),
        )
        db.add(review)
        db.flush()
        insights.store(db, review.id, analyze(comment, rating), "rules")
    return restaurant.name


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--vendor", help="Email chủ quán nhận đánh giá mô phỏng")
    group.add_argument("--reset", action="store_true", help="Gỡ dữ liệu của script")
    args = parser.parse_args()
    with SessionLocal.begin() as db:
        if args.reset:
            print(f"Đã gỡ {reset(db)} khách mô phỏng cùng đơn và đánh giá.")
        else:
            print(f"Đã nạp {len(REVIEWS)} đánh giá mô phỏng cho {seed(db, args.vendor)}.")


if __name__ == "__main__":
    main()
