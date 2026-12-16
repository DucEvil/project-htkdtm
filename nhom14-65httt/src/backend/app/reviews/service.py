"""Chỉ người mua đánh giá một món thuộc đơn đã hoàn tất, một lần mỗi đơn/món."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.menu import service as menu
from app.orders.models import Order, OrderItem, OrderStatus
from app.reviews import insights
from app.reviews.models import Review
from app.reviews.schemas import PublicReview, PublicReviewPage, ReviewCreate, ReviewOut
from app.reviews.sentiment import analyze
from app.users.models import User, UserRole


def _out(review: Review, line: OrderItem) -> ReviewOut:
    return ReviewOut(
        id=review.id,
        order_id=review.order_id,
        menu_item_id=review.menu_item_id,
        snapshot_name=line.snapshot_name,
        snapshot_price=line.snapshot_price,
        rating=review.rating,
        comment=review.comment,
        created_at=review.created_at,
    )


def _duplicate(db: Session, order_id: int, menu_item_id: int) -> bool:
    return (
        db.scalar(
            select(Review.id).where(
                Review.order_id == order_id, Review.menu_item_id == menu_item_id
            )
        )
        is not None
    )


def create_review(db: Session, actor_id: int, order_id: int, payload: ReviewCreate) -> ReviewOut:
    try:
        user = db.get(User, actor_id, populate_existing=True)
        if user is None or user.role != UserRole.CUSTOMER:
            raise ForbiddenError()
        # Khóa Order để tuần tự hóa đánh giá và chuyển trạng thái khi DB hỗ trợ.
        order = db.scalar(
            select(Order)
            .where(Order.id == order_id, Order.user_id == actor_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if order is None:
            raise NotFoundError("Không tìm thấy đơn hàng.")
        if order.status != OrderStatus.COMPLETED:
            raise ConflictError("ORDER_NOT_COMPLETED", "Chỉ đánh giá đơn đã hoàn tất.")
        line = db.scalar(
            select(OrderItem).where(
                OrderItem.order_id == order_id, OrderItem.menu_item_id == payload.menu_item_id
            )
        )
        if line is None:
            raise NotFoundError("Món không thuộc đơn hàng này.")
        if _duplicate(db, order_id, payload.menu_item_id):
            raise ConflictError("REVIEW_ALREADY_EXISTS", "Món này đã được đánh giá trong đơn.")
        review = Review(
            order_id=order_id,
            menu_item_id=payload.menu_item_id,
            user_id=actor_id,
            rating=payload.rating,
            comment=payload.comment,
            # Kế thừa nguồn dữ liệu mô phỏng từ đơn hàng hoặc tài khoản người đánh giá.
            is_simulated=bool(order.is_simulated or user.is_simulated),
        )
        db.add(review)
        db.flush()
        # Đọc ngay bằng từ điển để báo cáo có số liệu; Gemini đọc lại theo lô sau.
        reading = analyze(review.comment, review.rating)
        insights.store(db, review.id, reading, "rules")
        db.commit()
    except IntegrityError:
        db.rollback()
        if _duplicate(db, order_id, payload.menu_item_id):
            raise ConflictError(
                "REVIEW_ALREADY_EXISTS", "Món này đã được đánh giá trong đơn."
            ) from None
        raise
    except (ConflictError, ForbiddenError, NotFoundError, SQLAlchemyError):
        db.rollback()
        raise
    db.refresh(review)
    return _out(review, line)


def order_reviews(db: Session, actor_id: int, order_id: int) -> list[ReviewOut]:
    """Đánh giá của người mua trong một đơn; đơn của người khác trả cùng 404."""
    order_id_found = db.scalar(
        select(Order.id).where(Order.id == order_id, Order.user_id == actor_id)
    )
    if order_id_found is None:
        raise NotFoundError("Không tìm thấy đơn hàng.")
    rows = db.execute(
        select(Review, OrderItem)
        .join(
            OrderItem,
            (OrderItem.order_id == Review.order_id)
            & (OrderItem.menu_item_id == Review.menu_item_id),
        )
        .where(Review.order_id == order_id)
        .order_by(Review.menu_item_id)
    ).all()
    return [_out(review, line) for review, line in rows]


def menu_item_reviews(db: Session, item_id: int, *, offset: int, limit: int) -> PublicReviewPage:
    """Đánh giá công khai của món đang bán tại quán approved, mới nhất trước."""
    menu.public_item(db, item_id)
    total, average = db.execute(
        select(func.count(Review.id), func.avg(Review.rating)).where(Review.menu_item_id == item_id)
    ).one()
    reviews = db.scalars(
        select(Review)
        .where(Review.menu_item_id == item_id)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return PublicReviewPage(
        items=[
            PublicReview(id=r.id, rating=r.rating, comment=r.comment, created_at=r.created_at)
            for r in reviews
        ],
        total=total,
        offset=offset,
        limit=limit,
        average_rating=round(float(average), 2) if average is not None else None,
    )
