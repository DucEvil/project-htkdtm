"""Thông tin nguồn được lưu cùng quán, độc lập với tệp nhập ban đầu."""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, Field

from app.menu.schemas import Price
from app.restaurants.models import Restaurant
from app.restaurants.schemas import Latitude, Longitude, MenuReference


class PublishedDish(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    price: Price
    category: str = Field(min_length=1, max_length=160)
    ingredients: list[str] = Field(min_length=1)


class PublishedRestaurant(MenuReference):
    name: str
    address: str
    latitude: Latitude
    longitude: Longitude
    menu: list[PublishedDish] = Field(min_length=1)

    def reference_data(self) -> dict:
        return self.model_dump(mode="json", include=set(MenuReference.model_fields))


class Catalog(BaseModel):
    collected_on: date
    restaurants: list[dict] = Field(min_length=1)


def read_catalog(path: Path) -> list[PublishedRestaurant]:
    data = Catalog.model_validate_json(path.read_bytes())
    return [PublishedRestaurant(collected_on=data.collected_on, **row) for row in data.restaurants]


def reference_for(restaurant: Restaurant) -> MenuReference | None:
    if restaurant.is_simulated or restaurant.accepting_orders or not restaurant.menu_reference:
        return None
    return MenuReference.model_validate(restaurant.menu_reference)
