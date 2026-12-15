from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.recipes.ingredients import pantry

IngredientName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


class RecipeQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ingredients: list[IngredientName] = Field(min_length=1, max_length=30)
    max_minutes: int | None = Field(default=None, ge=1, le=240, strict=True)

    @field_validator("ingredients")
    @classmethod
    def validate_terms(cls, values: list[str]) -> list[str]:
        pantry(values)
        return values


class Suggestion(BaseModel):
    food_id: int
    name: str
    minutes: int
    servings: int
    ingredients: list[str]
    steps: list[str]
    matched: list[str]
    missing: list[str]
    coverage: float


class RecipeResults(BaseModel):
    catalog_size: int
    suggestions: list[Suggestion]


class RecipeStats(BaseModel):
    catalog_size: int
    searches: int
    with_results: int
    full_matches: int
