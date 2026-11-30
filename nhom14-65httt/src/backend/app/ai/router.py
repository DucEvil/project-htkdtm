"""API gợi ý món ăn cá nhân hóa Top-K cho khách hàng."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.schemas import RecommendationRequestSchema, RecommendationResponseSchema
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
