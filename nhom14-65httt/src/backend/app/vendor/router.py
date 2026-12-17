"""API hồ sơ và thực đơn của vendor đã đăng nhập."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.auth.dependencies import require_role
from app.database import get_db
from app.images import FORMATS, MAX_BYTES, read_image
from app.menu.schemas import MenuItemDetail, MenuItemPage
from app.restaurants.schemas import RestaurantDetail
from app.restaurants.service import detail_data
from app.reviews.schemas import (
    AnalyzeResult,
    Aspect,
    ReviewInsights,
    Sentiment,
    VendorReviewPage,
)
from app.users.models import User, UserRole
from app.vendor import image_upload, service
from app.vendor.schemas import (
    VendorMenuItemCreate,
    VendorMenuItemUpdate,
    VendorRestaurantCreate,
    VendorRestaurantUpdate,
    VendorStats,
)

router = APIRouter(prefix="/vendor", tags=["vendor"])
Vendor = Annotated[User, Depends(require_role(UserRole.VENDOR))]
Database = Annotated[Session, Depends(get_db)]
ItemId = Annotated[int, Path(gt=0, le=2**31 - 1)]
Offset = Annotated[int, Query(ge=0, le=2**31 - 1)]
Limit = Annotated[int, Query(ge=1, le=100)]
Days = Annotated[int | None, Query(ge=1, le=365)]
Rating = Annotated[int | None, Query(ge=1, le=5)]


@router.get("/menu-images/config")
def image_config(db: Database, user: Vendor):
    service.get_profile(db, user)
    return {
        "configured": image_upload.configured(),
        "max_bytes": MAX_BYTES,
        "content_types": list(FORMATS),
    }


@router.post("/menu-images", response_model=image_upload.ImageUploadResult, status_code=201)
async def upload_menu_image(request: Request, db: Database, user: Vendor, response: Response):
    restaurant = service.get_profile(db, user)
    image_upload.check_configuration()
    content, content_type = await read_image(request)
    result = await run_in_threadpool(
        image_upload.upload_image, content, content_type, restaurant.id
    )
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/restaurant", response_model=RestaurantDetail)
def profile(db: Database, user: Vendor):
    return detail_data(service.get_profile(db, user))


@router.post("/restaurant", response_model=RestaurantDetail, status_code=201)
def create(payload: VendorRestaurantCreate, db: Database, user: Vendor):
    return detail_data(service.create_profile(db, user, payload))


@router.put("/restaurant", response_model=RestaurantDetail)
def update(payload: VendorRestaurantUpdate, db: Database, user: Vendor):
    return detail_data(service.update_profile(db, user, payload))


@router.get("/stats", response_model=VendorStats)
def stats(
    db: Database,
    user: Vendor,
    response: Response,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
):
    response.headers["Cache-Control"] = "no-store"
    return service.get_stats(db, user, from_date, to_date)


@router.get("/reviews", response_model=VendorReviewPage)
def reviews(
    db: Database,
    user: Vendor,
    response: Response,
    days: Days = None,
    rating: Rating = None,
    sentiment: Sentiment | None = None,
    aspect: Aspect | None = None,
    offset: Offset = 0,
    limit: Limit = 20,
):
    response.headers["Cache-Control"] = "no-store"
    return service.get_reviews(
        db,
        user,
        days=days,
        rating=rating,
        sentiment=sentiment,
        aspect=aspect,
        offset=offset,
        limit=limit,
    )


@router.get("/reviews/insights", response_model=ReviewInsights)
def review_insights(db: Database, user: Vendor, response: Response, days: Days = None):
    response.headers["Cache-Control"] = "no-store"
    return service.get_review_insights(db, user, days)


@router.post("/reviews/analyze", response_model=AnalyzeResult)
def analyze_reviews(db: Database, user: Vendor, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return service.analyze_reviews(db, user)


@router.get("/menu-items", response_model=MenuItemPage)
def items(db: Database, user: Vendor, offset: Offset = 0, limit: Limit = 20):
    return service.menu_items(db, user, offset=offset, limit=limit)


@router.get("/menu-items/{item_id}", response_model=MenuItemDetail)
def item(item_id: ItemId, db: Database, user: Vendor):
    return service.get_menu_item(db, user, item_id)


@router.post("/menu-items", response_model=MenuItemDetail, status_code=201)
def create_item(payload: VendorMenuItemCreate, db: Database, user: Vendor):
    return service.save_menu_item(db, user, payload)


@router.put("/menu-items/{item_id}", response_model=MenuItemDetail)
def update_item(item_id: ItemId, payload: VendorMenuItemUpdate, db: Database, user: Vendor):
    return service.save_menu_item(db, user, payload, item_id)


@router.delete("/menu-items/{item_id}", status_code=204, response_class=Response)
def delete_item(item_id: ItemId, db: Database, user: Vendor):
    service.stop_selling(db, user, item_id)
    return Response(status_code=204)
