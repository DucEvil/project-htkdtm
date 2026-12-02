"""Schema vendor tái sử dụng validation quán và không cho sửa trạng thái duyệt."""

from datetime import date

from pydantic import BaseModel

from app.menu.schemas import MenuItemCreate, MenuItemUpdate
from app.restaurants.schemas import RestaurantCreate, RestaurantUpdate


class VendorRestaurantCreate(RestaurantCreate):
    pass


class VendorRestaurantUpdate(RestaurantUpdate):
    pass


class VendorMenuItemCreate(MenuItemCreate):
    pass


class VendorMenuItemUpdate(MenuItemUpdate):
    pass


class OrderStatusCounts(BaseModel):
    pending: int = 0
    confirmed: int = 0
    preparing: int = 0
    delivering: int = 0
    completed: int = 0
    cancelled: int = 0
    rejected: int = 0


class TopMenuItem(BaseModel):
    menu_item_id: int
    name: str
    quantity: int
    revenue: int


class ReviewStats(BaseModel):
    count: int
    average_rating: float | None


class DailyStat(BaseModel):
    date: date
    orders: int = 0
    completed_orders: int = 0
    revenue: int = 0


class VendorStats(BaseModel):
    restaurant_id: int
    from_date: date
    to_date: date
    timezone: str = "Asia/Ho_Chi_Minh"
    total_orders: int
    simulated_orders: int
    orders_by_status: OrderStatusCounts
    completed_revenue: int
    average_completed_order_value: int | None
    completion_rate: float | None
    top_items: list[TopMenuItem]
    reviews: ReviewStats
    daily: list[DailyStat]
