"""Đánh giá món đã mua, tách khỏi feedback của gợi ý."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.menu.schemas import EntityId


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    menu_item_id: EntityId
    rating: int = Field(strict=True, ge=1, le=5)
    comment: str = Field(default="", max_length=2000)

    @field_validator("comment", mode="before")
    @classmethod
    def clean_comment(cls, value):
        return value.strip() if isinstance(value, str) else value


class ReviewOut(BaseModel):
    id: int
    order_id: int
    menu_item_id: int
    snapshot_name: str
    snapshot_price: int
    rating: int
    comment: str
    created_at: datetime


class PublicReview(BaseModel):
    """Đánh giá công khai, không lộ người viết, đơn hàng hay cờ mô phỏng."""

    id: int
    rating: int
    comment: str
    created_at: datetime


class PublicReviewPage(BaseModel):
    items: list[PublicReview]
    total: int
    offset: int
    limit: int
    average_rating: float | None


Sentiment = Literal["positive", "neutral", "negative"]
Aspect = Literal["taste", "portion", "packaging", "delivery", "price"]


class VendorReview(BaseModel):
    """Đánh giá chủ quán được xem; không có thông tin khách hoặc mã đơn."""

    id: int
    menu_item_id: int
    dish_name: str
    rating: int
    comment: str
    created_at: datetime
    sentiment: Sentiment
    aspects: dict[Aspect, Sentiment]


class VendorReviewPage(BaseModel):
    items: list[VendorReview]
    total: int
    offset: int
    limit: int


class SentimentCounts(BaseModel):
    positive: int
    neutral: int
    negative: int


class AspectInsight(SentimentCounts):
    aspect: Aspect
    label: str
    mentions: int
    negative_rate: float


class InsightAction(BaseModel):
    aspect: Aspect
    label: str
    priority: Literal["high", "watch"]
    reason: str
    advice: str
    quotes: list[str]


class DishInsight(BaseModel):
    menu_item_id: int
    name: str
    reviews: int
    negative: int
    average_rating: float


class ReviewInsights(BaseModel):
    days: int | None
    total: int
    average_rating: float | None
    sentiments: SentimentCounts
    aspects: list[AspectInsight]
    actions: list[InsightAction]
    dishes: list[DishInsight]
    ai_configured: bool
    analyzed_by_ai: int


class AnalyzeResult(BaseModel):
    analyzed: int
    by_ai: int
    ai_configured: bool
