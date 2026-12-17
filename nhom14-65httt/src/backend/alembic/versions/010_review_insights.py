"""Kết quả phân tích nhận xét theo khía cạnh và view BI fact_review_aspect."""

import sqlalchemy as sa

from alembic import op

revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def _date_key(column: str) -> str:
    """Khóa ngày YYYYMMDD theo giờ Việt Nam, cùng quy ước với migration 004."""
    if op.get_context().dialect.name == "postgresql":
        return f"CAST(to_char({column} AT TIME ZONE 'Asia/Ho_Chi_Minh', 'YYYYMMDD') AS INTEGER)"
    return f"CAST(strftime('%Y%m%d', {column}, '+7 hours') AS INTEGER)"


def upgrade() -> None:
    op.create_table(
        "review_analyses",
        sa.Column(
            "review_id",
            sa.Integer(),
            sa.ForeignKey("reviews.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("sentiment", sa.String(8), nullable=False),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "sentiment IN ('positive', 'neutral', 'negative')", name="ck_review_analyses_sentiment"
        ),
        sa.CheckConstraint("source IN ('rules', 'gemini')", name="ck_review_analyses_source"),
    )
    op.create_table(
        "review_aspects",
        sa.Column(
            "review_id",
            sa.Integer(),
            sa.ForeignKey("review_analyses.review_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("aspect", sa.String(10), primary_key=True),
        sa.Column("sentiment", sa.String(8), nullable=False),
        sa.CheckConstraint(
            "aspect IN ('taste', 'portion', 'packaging', 'delivery', 'price')",
            name="ck_review_aspects_aspect",
        ),
        sa.CheckConstraint(
            "sentiment IN ('positive', 'neutral', 'negative')", name="ck_review_aspects_sentiment"
        ),
    )
    op.execute(
        f"""
        CREATE VIEW fact_review_aspect AS
        SELECT
            a.review_id,
            a.aspect,
            a.sentiment,
            n.source,
            rv.menu_item_id,
            o.restaurant_id,
            rv.rating,
            rv.created_at,
            {_date_key("rv.created_at")} AS review_date_key,
            rv.is_simulated
        FROM review_aspects AS a
        JOIN review_analyses AS n ON n.review_id = a.review_id
        JOIN reviews AS rv ON rv.id = a.review_id
        JOIN orders AS o ON o.id = rv.order_id
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS fact_review_aspect")
    op.drop_table("review_aspects")
    op.drop_table("review_analyses")
