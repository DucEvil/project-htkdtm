"""API gợi ý món ăn cá nhân hóa Top-K cho khách hàng."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.evaluation import evaluation_progress, start_evaluation, submit_evaluation
from app.ai.schemas import (
    EvaluationInput,
    EvaluationProgress,
    EvaluationSheet,
    EvaluationSubmission,
    RecommendationRequestSchema,
    RecommendationResponseSchema,
)
from app.ai.service import recommendation_service
from app.auth.dependencies import require_role
from app.database import get_db
from app.users.models import User, UserRole

router = APIRouter(prefix="/recommendations", tags=["recommendations"])
Database = Annotated[Session, Depends(get_db)]
Customer = Annotated[User, Depends(require_role(UserRole.CUSTOMER))]


@router.post("/", response_model=RecommendationResponseSchema)
def get_recommendations(
    payload: RecommendationRequestSchema,
    db: Database,
    user: Customer,
) -> RecommendationResponseSchema:
    """Trả về Top-K món ăn gợi ý cá nhân hóa (hoặc explore_v1 khi cold-start)."""
    return recommendation_service.recommend(db=db, user_id=user.id, payload=payload)


@router.get("/evaluations/progress")
def get_evaluation_progress(db: Database, user: Customer) -> EvaluationProgress:
    """Số tình huống đã nộp của khách đang đăng nhập, không tiết lộ hai thứ hạng."""
    return evaluation_progress(db, user)


@router.post("/evaluations/", status_code=201)
def create_sheet(payload: EvaluationInput, db: Database, user: Customer) -> EvaluationSheet:
    return start_evaluation(db, user, payload)


@router.post("/evaluations/{evaluation_id}/ratings", status_code=204)
def rate_sheet(
    evaluation_id: UUID, payload: EvaluationSubmission, db: Database, user: Customer
) -> None:
    submit_evaluation(db, user.id, evaluation_id, payload)
