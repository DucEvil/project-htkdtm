"""Công thức ViFoodRec và thống kê tìm món theo ngày Việt Nam."""

import sqlalchemy as sa

from alembic import op

revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cooking_recipes",
        sa.Column("food_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("servings", sa.Integer(), nullable=False),
        sa.Column("ingredients", sa.JSON(), nullable=False),
        sa.Column("terms", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
    )
    op.create_table(
        "recipe_search_daily",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("searches", sa.Integer(), nullable=False),
        sa.Column("with_results", sa.Integer(), nullable=False),
        sa.Column("full_matches", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("recipe_search_daily")
    op.drop_table("cooking_recipes")
