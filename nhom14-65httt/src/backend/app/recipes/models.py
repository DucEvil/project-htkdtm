from datetime import date

from sqlalchemy import JSON, Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Recipe(Base):
    __tablename__ = "cooking_recipes"

    # food_id của ViFoodRec bắt đầu từ 0. Một tên món có thể có nhiều công thức.
    food_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(180))
    minutes: Mapped[int]
    servings: Mapped[int]
    ingredients: Mapped[list[str]] = mapped_column(JSON)
    terms: Mapped[list[str]] = mapped_column(JSON)
    steps: Mapped[list[str]] = mapped_column(JSON)


class RecipeSearchDaily(Base):
    __tablename__ = "recipe_search_daily"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    searches: Mapped[int]
    with_results: Mapped[int]
    full_matches: Mapped[int]


class RecipeAIUsage(Base):
    """Chỉ giữ bộ đếm ngày gần nhất của mỗi tài khoản theo loại yêu cầu."""

    __tablename__ = "recipe_ai_usage"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(5), primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    used: Mapped[int]
