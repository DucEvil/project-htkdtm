"""Danh sách quán quản trị có trạng thái và cờ mô phỏng."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.menu.schemas import CanonicalDishDetail, IngredientDetail
from app.restaurants.schemas import RestaurantDetail
from app.users.models import UserRole


class AdminRestaurantPage(BaseModel):
    items: list[RestaurantDetail]
    total: int
    offset: int
    limit: int


class AdminCanonicalDishPage(BaseModel):
    items: list[CanonicalDishDetail]
    total: int
    offset: int
    limit: int


class AdminIngredientPage(BaseModel):
    items: list[IngredientDetail]
    total: int
    offset: int
    limit: int


class UserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole
    expected_role: UserRole | None = None


class AdminUser(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole
    is_simulated: bool
    created_at: datetime
    restaurant_count: int
    order_count: int


class AdminUserPage(BaseModel):
    items: list[AdminUser]
    total: int
    offset: int
    limit: int
    role_counts: dict[str, int]


class ReconciliationItem(BaseModel):
    name: str
    description: str
    source: float
    fact: float
    passed: bool


class QualityItem(BaseModel):
    name: str
    description: str
    severity: Literal["error", "warning"]
    violations: int
    passed: bool


class KpiItem(BaseModel):
    name: str
    description: str
    value: float | None


class DataQualityReport(BaseModel):
    generated_at: datetime
    passed: bool
    include_simulated: bool = False
    reconciliation: list[ReconciliationItem]
    quality_checks: list[QualityItem]
    kpis: list[KpiItem]
