"""Chấm một lần cho mỗi món bán, giữ hai thứ hạng ở máy chủ."""

from datetime import UTC, datetime
from secrets import SystemRandom
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ai.baseline import BaselineRecommender
from app.ai.config import ALGORITHM_VERSION_CONTENT
from app.ai.evaluation_models import BlindEvaluation
from app.ai.schemas import (
    BlindItem,
    EvaluationInput,
    EvaluationProgress,
    EvaluationSheet,
    EvaluationSubmission,
)
from app.ai.service import recommendation_service
from app.config import settings
from app.exceptions import AppError, ConflictError, NotFoundError
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.preferences.models import Preference
from app.users.models import User

VERSION = f"{ALGORITHM_VERSION_CONTENT}:completed_orders_v1"
CASES_PER_USER = 5
TARGET_USERS = 30


def evaluation_scope(cutoff: datetime | None):
    """Cùng phạm vi cho tiến độ cá nhân và báo cáo. Mốc trống chỉ lấy phiếu thử."""
    query = select(BlindEvaluation).where(
        BlindEvaluation.version == VERSION,
        BlindEvaluation.is_simulated.is_(cutoff is None),
    )
    if cutoff is not None:
        query = query.where(BlindEvaluation.cutoff == cutoff.astimezone(UTC))
    return query


def evaluation_progress(db: Session, user: User) -> EvaluationProgress:
    cutoff = settings.EVALUATION_CUTOFF
    if cutoff and cutoff > datetime.now(UTC):
        return EvaluationProgress(mode="scheduled", submitted=0, target=CASES_PER_USER)
    if user.is_simulated:
        cutoff = None
    submitted = db.scalar(
        evaluation_scope(cutoff)
        .where(BlindEvaluation.user_id == user.id, BlindEvaluation.submitted_at.is_not(None))
        .with_only_columns(func.count(BlindEvaluation.id))
    )
    return EvaluationProgress(
        mode="study" if cutoff else "preview",
        submitted=submitted,
        target=CASES_PER_USER if cutoff else None,
    )


def _history(
    db: Session, user_id: int, cutoff: datetime
) -> tuple[dict[int, tuple[int, int]], bool]:
    # Một đơn mua nhiều phần vẫn chỉ tính một lần. Ngày tạo đơn không phải ngày hoàn tất.
    completed = select(Order.id).where(
        Order.status == OrderStatus.COMPLETED,
        Order.is_simulated.is_(False),
        Order.created_at < cutoff,
        Order.history.any(
            (OrderStatusHistory.status == OrderStatus.COMPLETED)
            & (OrderStatusHistory.created_at < cutoff)
        ),
    )
    rows = db.execute(
        select(OrderItem.menu_item_id, func.count(func.distinct(OrderItem.order_id)))
        .where(OrderItem.order_id.in_(completed))
        .group_by(OrderItem.menu_item_id)
    )
    counts = {mid: (count, 0) for mid, count in rows}
    has_history = db.scalar(completed.where(Order.user_id == user_id).limit(1)) is not None
    return counts, has_history


def start_evaluation(db: Session, user: User, payload: EvaluationInput) -> EvaluationSheet:
    preference = db.get(Preference, user.id)
    if preference is None:
        raise ConflictError("PREFERENCE_REQUIRED", "Hãy khai báo khẩu vị trước khi đánh giá.")
    now = datetime.now(UTC)
    configured = settings.EVALUATION_CUTOFF
    cutoff = configured.astimezone(UTC) if configured else now
    if cutoff > now:
        raise ConflictError("STUDY_NOT_OPEN", "Đợt đánh giá chưa bắt đầu.")
    preview = configured is None or user.is_simulated
    eligible = recommendation_service.eligible_items(
        db, preference, payload.latitude, payload.longitude, payload.radius_km
    )
    if not preview:
        eligible = [
            row
            for row in eligible
            if not any(
                row[key].is_simulated for key in ("menu_item", "restaurant", "canonical_dish")
            )
        ]
    counts, has_history = _history(db, user.id, cutoff)
    candidates = recommendation_service._flatten_candidates(eligible, counts)
    content, _ = recommendation_service.rank_content(
        db, preference, candidates, payload.radius_km, 5, cutoff=cutoff
    )
    baseline = BaselineRecommender.recommend(candidates, top_k=5)
    sheet = BlindEvaluation(
        user_id=user.id,
        version=VERSION,
        created_at=now,
        cutoff=cutoff,
        is_simulated=preview,
        has_history=has_history,
        fallback=not any(item["order_count"] for item in candidates),
        content_ids=[item.menu_item_id for item in content.items],
        baseline_ids=[item["menu_item_id"] for item in baseline.items],
    )
    included = set(sheet.content_ids) | set(sheet.baseline_ids)
    items = [
        BlindItem.model_validate(item) for item in candidates if item["menu_item_id"] in included
    ]
    SystemRandom().shuffle(items)
    db.add(sheet)
    db.flush()
    result = EvaluationSheet(evaluation_id=sheet.id, items=items, is_preview=preview)
    db.commit()
    return result


def submit_evaluation(
    db: Session, user_id: int, evaluation_id: UUID, payload: EvaluationSubmission
) -> None:
    owned = (BlindEvaluation.id == evaluation_id) & (BlindEvaluation.user_id == user_id)
    sheet = db.scalar(select(BlindEvaluation).where(owned))
    if sheet is None:
        raise NotFoundError("Không tìm thấy phiếu đánh giá.")
    answers = {str(row.menu_item_id): row.relevant for row in payload.ratings}
    expected = {str(mid) for mid in sheet.content_ids + sheet.baseline_ids}
    if len(answers) != len(payload.ratings) or answers.keys() != expected:
        raise AppError("INVALID_RATINGS", "Cần đánh giá đúng một lần cho mỗi món trong phiếu.", 422)
    # Ghi có điều kiện để hai tab không thể thay câu trả lời của nhau, kể cả trên SQLite.
    result = db.execute(
        update(BlindEvaluation)
        .where(owned, BlindEvaluation.submitted_at.is_(None))
        .values(submitted_at=datetime.now(UTC), ratings=answers)
        .execution_options(synchronize_session=False)
    )
    if not result.rowcount:
        # Cho phép gửi lại cùng nội dung khi mất kết nối sau lần ghi đầu.
        if db.scalar(select(BlindEvaluation.ratings).where(owned)) != answers:
            raise ConflictError("EVALUATION_SUBMITTED", "Phiếu này đã được gửi trước đó.")
    db.commit()
