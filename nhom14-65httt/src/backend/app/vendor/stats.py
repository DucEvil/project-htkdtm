"""Thống kê đơn, doanh thu COD và đánh giá của quán mà vendor đang quản lý.

Khoảng ngày tính theo giờ Việt Nam trên ``Order.created_at``. Doanh thu chỉ cộng
đơn ``completed`` (COD đã giao xong); đơn hủy/từ chối không tính doanh thu.
Số liệu gồm cả dữ liệu mô phỏng và trả riêng số đơn mô phỏng để không nhầm với
giao dịch thật. Đây là số liệu vận hành OLTP, không thay thế KPI sau ETL/BI.
"""

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.exceptions import AppError
from app.orders.models import Order, OrderItem, OrderStatus
from app.restaurants import service as restaurants
from app.reviews.models import Review
from app.vendor.schemas import (
    DailyStat,
    OrderStatusCounts,
    ReviewStats,
    TopMenuItem,
    VendorStats,
)

DEFAULT_DAYS = 30
MAX_DAYS = 92
TOP_ITEMS = 5
FINAL_STATUSES = (OrderStatus.COMPLETED, OrderStatus.CANCELLED, OrderStatus.REJECTED)


def resolve_range(from_date: date | None, to_date: date | None) -> tuple[date, date]:
    today = restaurants.utcnow().astimezone(restaurants.VIETNAM).date()
    end = to_date or (today if from_date is None else from_date + timedelta(days=DEFAULT_DAYS - 1))
    start = from_date or end - timedelta(days=DEFAULT_DAYS - 1)
    if start > end:
        raise AppError("INVALID_DATE_RANGE", "Ngày bắt đầu phải không sau ngày kết thúc.", 400)
    if (end - start).days + 1 > MAX_DAYS:
        raise AppError(
            "INVALID_DATE_RANGE",
            f"Khoảng thống kê tối đa {MAX_DAYS} ngày.",
            400,
            {"max_days": MAX_DAYS},
        )
    return start, end


def _utc_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    lower = datetime.combine(start, time.min, restaurants.VIETNAM).astimezone(UTC)
    upper = datetime.combine(end + timedelta(days=1), time.min, restaurants.VIETNAM)
    return lower, upper.astimezone(UTC)


def _local_date(value: datetime) -> date:
    # SQLite trả datetime không múi giờ; giá trị được lưu theo UTC.
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(restaurants.VIETNAM).date()


def build_stats(db: Session, restaurant_id: int, start: date, end: date) -> VendorStats:
    lower, upper = _utc_bounds(start, end)
    in_range = (
        Order.restaurant_id == restaurant_id,
        Order.created_at >= lower,
        Order.created_at < upper,
    )
    rows = db.execute(
        select(Order.status, Order.total, Order.created_at, Order.is_simulated).where(*in_range)
    ).all()

    counts = dict.fromkeys(OrderStatus, 0)
    days = {
        start + timedelta(days=i): DailyStat(date=start + timedelta(days=i))
        for i in range((end - start).days + 1)
    }
    revenue = 0
    simulated = 0
    for status, total, created_at, is_simulated in rows:
        status = OrderStatus(status)
        counts[status] += 1
        simulated += bool(is_simulated)
        day = days.get(_local_date(created_at))
        if day is None:
            continue
        day.orders += 1
        if status == OrderStatus.COMPLETED:
            day.completed_orders += 1
            day.revenue += total
            revenue += total

    completed = counts[OrderStatus.COMPLETED]
    finalized = sum(counts[s] for s in FINAL_STATUSES)

    ranked_items = (
        select(
            OrderItem.menu_item_id.label("menu_item_id"),
            OrderItem.snapshot_name.label("snapshot_name"),
            func.sum(OrderItem.quantity)
            .over(partition_by=OrderItem.menu_item_id)
            .label("total_quantity"),
            func.sum(OrderItem.quantity * OrderItem.snapshot_price)
            .over(partition_by=OrderItem.menu_item_id)
            .label("total_revenue"),
            func.row_number()
            .over(
                partition_by=OrderItem.menu_item_id,
                order_by=(Order.created_at.desc(), Order.id.desc(), OrderItem.id.desc()),
            )
            .label("row_num"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .where(*in_range, Order.status == OrderStatus.COMPLETED)
        .subquery()
    )

    top_rows = db.execute(
        select(
            ranked_items.c.menu_item_id,
            ranked_items.c.snapshot_name,
            ranked_items.c.total_quantity,
            ranked_items.c.total_revenue,
        )
        .where(ranked_items.c.row_num == 1)
        .order_by(ranked_items.c.total_quantity.desc(), ranked_items.c.menu_item_id)
        .limit(TOP_ITEMS)
    ).all()

    review_count, review_avg = db.execute(
        select(func.count(Review.id), func.avg(Review.rating))
        .join(Order, Order.id == Review.order_id)
        .where(*in_range)
    ).one()

    return VendorStats(
        restaurant_id=restaurant_id,
        from_date=start,
        to_date=end,
        total_orders=len(rows),
        simulated_orders=simulated,
        orders_by_status=OrderStatusCounts(**{s.value: n for s, n in counts.items()}),
        completed_revenue=revenue,
        average_completed_order_value=round(revenue / completed) if completed else None,
        completion_rate=round(completed / finalized, 4) if finalized else None,
        top_items=[
            TopMenuItem(menu_item_id=mid, name=name, quantity=int(qty), revenue=int(amount))
            for mid, name, qty, amount in top_rows
        ],
        reviews=ReviewStats(
            count=review_count,
            average_rating=round(float(review_avg), 2) if review_avg is not None else None,
        ),
        daily=list(days.values()),
    )
