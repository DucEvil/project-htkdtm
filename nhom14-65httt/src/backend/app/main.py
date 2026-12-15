"""Entry point – FastAPI application cho Vị Việt."""

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.admin.router import router as admin_router
from app.ai.router import router as ai_router
from app.auth.router import router as auth_router
from app.database import check_database_readiness
from app.menu.router import router as menu_router
from app.middleware import setup_middleware
from app.orders.router import router as orders_router
from app.preferences.router import router as preferences_router
from app.recipes.router import router as recipes_router
from app.restaurants.router import router as restaurants_router
from app.reviews.router import router as reviews_router
from app.search.router import router as search_router
from app.tracking.router import router as tracking_router
from app.users.router import router as users_router
from app.vendor.router import router as vendor_router

app = FastAPI(
    title="Vị Việt API",
    description="API đặt món Việt tích hợp gợi ý cá nhân hóa",
    version="0.1.0",
)

setup_middleware(app)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(restaurants_router, prefix="/api/v1")
app.include_router(vendor_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(menu_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1")
app.include_router(orders_router, prefix="/api/v1")
app.include_router(reviews_router, prefix="/api/v1")
app.include_router(preferences_router, prefix="/api/v1")
app.include_router(recipes_router, prefix="/api/v1")
app.include_router(tracking_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")


@app.get("/health", tags=["health"])
def health_check():
    """Kiểm tra backend đang chạy."""
    return {"status": "ok"}


@app.get(
    "/ready",
    tags=["health"],
    responses={
        503: {
            "description": "Cơ sở dữ liệu chưa sẵn sàng",
            "content": {
                "application/json": {"example": {"status": "not_ready", "database": "unavailable"}}
            },
        }
    },
)
def readiness_check():
    """Kiểm tra database sẵn sàng phục vụ yêu cầu."""
    if check_database_readiness():
        return JSONResponse(status_code=200, content={"status": "ready", "database": "ok"})
    return JSONResponse(
        status_code=503,
        content={"status": "not_ready", "database": "unavailable"},
    )
