"""API quản trị quán, catalog, người dùng và chất lượng dữ liệu; yêu cầu vai trò admin từ DB."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.admin import service
from app.admin.schemas import (
    AdminCanonicalDishPage,
    AdminIngredientPage,
    AdminRestaurantPage,
    AdminUserPage,
    DataQualityReport,
    UserRoleUpdate,
)
from app.auth.dependencies import get_current_user, require_role
from app.auth.schemas import UserOut
from app.database import get_db
from app.exceptions import AppError
from app.menu.schemas import (
    CanonicalDishCreate,
    CanonicalDishDetail,
    CanonicalDishUpdate,
    IngredientDetail,
    IngredientInput,
)
from app.restaurants.models import RestaurantStatus
from app.restaurants.schemas import RestaurantDetail
from app.restaurants.service import detail_data
from app.users.models import User, UserRole

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(UserRole.ADMIN))]
)
Database = Annotated[Session, Depends(get_db)]
RestaurantId = Annotated[int, Path(gt=0, le=2**31 - 1)]
EntryId = Annotated[int, Path(gt=0, le=2**31 - 1)]
Offset = Annotated[int, Query(ge=0, le=2**31 - 1)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("/restaurants", response_model=AdminRestaurantPage)
def listing(
    db: Database,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    status: RestaurantStatus | None = None,
):
    return service.list_restaurants(db, offset=offset, limit=limit, status=status)


@router.patch("/restaurants/{restaurant_id}/approve", response_model=RestaurantDetail)
def approve(restaurant_id: RestaurantId, db: Database):
    return detail_data(service.approve(db, restaurant_id))


@router.patch("/restaurants/{restaurant_id}/suspend", response_model=RestaurantDetail)
def suspend(restaurant_id: RestaurantId, db: Database):
    return detail_data(service.suspend(db, restaurant_id))


@router.get("/canonical-dishes", response_model=AdminCanonicalDishPage)
def dishes(db: Database, offset: Offset = 0, limit: Limit = 20):
    return service.canonical_dishes(db, offset=offset, limit=limit)


@router.post("/canonical-dishes", response_model=CanonicalDishDetail, status_code=201)
def create_dish(payload: CanonicalDishCreate, db: Database):
    return service.save_dish(db, payload)


@router.put("/canonical-dishes/{entry_id}", response_model=CanonicalDishDetail)
def update_dish(entry_id: EntryId, payload: CanonicalDishUpdate, db: Database):
    return service.save_dish(db, payload, entry_id)


@router.delete("/canonical-dishes/{entry_id}", status_code=204, response_class=Response)
def delete_dish(entry_id: EntryId, db: Database):
    service.delete_dish(db, entry_id)
    return Response(status_code=204)


@router.get("/ingredients", response_model=AdminIngredientPage)
def ingredients(db: Database, offset: Offset = 0, limit: Limit = 20):
    return service.ingredients(db, offset=offset, limit=limit)


@router.post("/ingredients", response_model=IngredientDetail, status_code=201)
def create_ingredient(payload: IngredientInput, db: Database):
    return service.save_ingredient(db, payload)


@router.put("/ingredients/{entry_id}", response_model=IngredientDetail)
def update_ingredient(entry_id: EntryId, payload: IngredientInput, db: Database):
    return service.save_ingredient(db, payload, entry_id)


@router.delete("/ingredients/{entry_id}", status_code=204, response_class=Response)
def delete_ingredient(entry_id: EntryId, db: Database):
    service.delete_ingredient(db, entry_id)
    return Response(status_code=204)


@router.get("/users", response_model=AdminUserPage)
def users(
    db: Database,
    response: Response,
    offset: Offset = 0,
    limit: Limit = 20,
    role: UserRole | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
):
    response.headers["Cache-Control"] = "no-store"
    return service.list_users(db, offset=offset, limit=limit, role=role, q=q)


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: EntryId,
    payload: UserRoleUpdate,
    admin: Annotated[User, Depends(get_current_user)],
    db: Database,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    return service.update_user_role(db, admin.id, user_id, payload)


@router.get(
    "/data-quality",
    response_model=DataQualityReport,
    responses={
        503: {
            "description": "Dữ liệu BI chưa sẵn sàng hoặc tạm thời không khả dụng.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": service.BI_UNAVAILABLE_CODE,
                            "message": service.BI_UNAVAILABLE_MESSAGE,
                            "details": {},
                        }
                    }
                }
            },
        }
    },
)
def data_quality(db: Database, response: Response, include_simulated: bool = False):
    response.headers["Cache-Control"] = "no-store"
    try:
        return service.data_quality_report(db, include_simulated=include_simulated)
    except AppError as exc:
        if exc.status_code == 503 and exc.code == service.BI_UNAVAILABLE_CODE:
            return JSONResponse(
                status_code=exc.status_code,
                headers={"Cache-Control": "no-store"},
                content={
                    "error": {
                        "code": exc.code,
                        "message": exc.message,
                        "details": exc.details,
                    }
                },
            )
        raise
