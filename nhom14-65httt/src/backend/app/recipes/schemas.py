from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.recipes.ingredients import clean, pantry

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


class RecipeDescription(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500)


class IngredientDraft(BaseModel):
    """Kết quả Gemini phải qua kiểm tra trước khi đưa cho người dùng duyệt."""

    model_config = ConfigDict(extra="forbid")

    ingredients: list[IngredientName] = Field(max_length=30)
    max_minutes: int | None = Field(ge=1, le=240, strict=True)

    @field_validator("ingredients")
    @classmethod
    def unique_names(cls, values: list[str]) -> list[str]:
        names = list(dict.fromkeys(clean(v).lower() for v in values))
        for name in names:
            if not all(c.isalnum() or c in " -'" for c in name):
                raise ValueError("Tên nguyên liệu không hợp lệ.")
        pantry(names)
        return names


class AssistantStatus(BaseModel):
    configured: bool
    images_remaining: int
    texts_remaining: int


class AnalysisResult(IngredientDraft):
    remaining: int
