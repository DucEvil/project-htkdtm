"""API đánh giá món trong đơn hoàn tất của customer."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.reviews import service
from app.reviews.schemas import PublicReviewPage, ReviewCreate, ReviewOut
from app.users.models import User, UserRole

router = APIRouter(tags=["reviews"])
Database = Annotated[Session, Depends(get_db)]
Customer = Annotated[User, Depends(require_role(UserRole.CUSTOMER))]
OrderId = Annotated[int, Path(gt=0, le=2**31 - 1)]
ItemId = Annotated[int, Path(gt=0, le=2**31 - 1)]
Offset = Annotated[int, Query(ge=0, le=2**31 - 1)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post("/orders/{order_id}/review", response_model=ReviewOut, status_code=201)
def create(order_id: OrderId, payload: ReviewCreate, db: Database, user: Customer):
    return service.create_review(db, user.id, order_id, payload)


@router.get("/orders/{order_id}/reviews", response_model=list[ReviewOut])
def order_reviews(order_id: OrderId, db: Database, user: Customer, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return service.order_reviews(db, user.id, order_id)


@router.get("/menu-items/{item_id}/reviews", response_model=PublicReviewPage)
def menu_item_reviews(item_id: ItemId, db: Database, offset: Offset = 0, limit: Limit = 20):
    return service.menu_item_reviews(db, item_id, offset=offset, limit=limit)
