"""Pydantic schemas for AI recommendations."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.ai.config import DEFAULT_TOP_K, MAX_TOP_K


class RecommendationRequestSchema(BaseModel):
    """Yeu cau goi y mon an tu phia client."""

    latitude: float = Field(..., ge=-90.0, le=90.0, description="Vi do cua nguoi dung")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Kinh do cua nguoi dung")
    session_id: str = Field(..., min_length=1, max_length=100, description="Session ID tu client")
    radius_km: float | None = Field(
        default=5.0, gt=0, le=50.0, description="Ban kinh tim kiem toi da (km)"
    )
    top_k: int | None = Field(
        default=DEFAULT_TOP_K,
        ge=1,
        le=MAX_TOP_K,
        description="So luong mon toi da tra ve",
    )


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_km: float = Field(default=5, gt=0, le=50)


class BlindItem(BaseModel):
    menu_item_id: int
    dish_name: str
    restaurant_name: str
    price: int
    distance_km: float


class EvaluationSheet(BaseModel):
    evaluation_id: UUID
    items: list[BlindItem]
    is_preview: bool


class EvaluationProgress(BaseModel):
    mode: Literal["preview", "scheduled", "study"]
    submitted: int
    target: int | None


class BlindRating(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_item_id: int = Field(gt=0, strict=True)
    relevant: StrictBool


class EvaluationSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ratings: list[BlindRating] = Field(min_length=1, max_length=10)


class RecommendedItemSchema(BaseModel):
    """Thong tin chi tiet mot mon an duoc goi y trong Top-K."""

    rank: int = Field(
        ...,
        ge=1,
        le=MAX_TOP_K,
        description="Thu tu xep hang trong danh sach goi y",
    )
    menu_item_id: int = Field(..., description="ID mon ban tai quan (MenuItem)")
    canonical_dish_id: int = Field(..., description="ID mon an chuan (CanonicalDish)")
    dish_name: str = Field(..., description="Ten mon an")
    restaurant_id: int = Field(..., description="ID quan an")
    restaurant_name: str = Field(..., description="Ten quan an")
    price: int = Field(..., description="Gia ban (VND)")
    distance_km: float = Field(..., description="Khoang cach tu khach toi quan (km)")
    score: float = Field(..., ge=0.0, le=1.0, description="Diem tong hop de cuong (0-1)")
    similarity_score: float = Field(
        ..., ge=0.0, le=1.0, description="Diem tuong dong khau vi (0-1)"
    )
    distance_score: float = Field(..., ge=0.0, le=1.0, description="Diem khoang cach (0-1)")
    feedback_score: float = Field(..., ge=0.0, le=1.0, description="Diem phan hoi tuong tac (0-1)")
    reasons: list[str] = Field(
        default_factory=list, description="Danh sach ly do minh bach dua tren du lieu that"
    )


class RecommendationResponseSchema(BaseModel):
    """Ket qua goi y tra ve cho client."""

    request_id: str = Field(..., description="UUID cua request goi y")
    algorithm_version: str = Field(..., description="Phien ban thuat toan su dung")
    is_personalized: bool = Field(..., description="Co duoc ca nhan hoa theo khau vi hay khong")
    items: list[RecommendedItemSchema] = Field(
        default_factory=list,
        max_length=MAX_TOP_K,
        description="Danh sach Top-K mon an goi y",
    )
    total_candidates_after_filter: int = Field(
        ..., ge=0, description="So ung vien thoa man bo loc cung"
    )
    note: str | None = Field(
        default=None, description="Ghi chu neu thieu ung vien hoac chua ca nhan hoa"
    )
