"""Lưu hai Top 5 và phiếu đánh giá mù độc lập với tracking."""

import sqlalchemy as sa

from alembic import op

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "blind_evaluations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("version", sa.String(80), nullable=False),
        sa.Column("cutoff", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("is_simulated", sa.Boolean(), nullable=False),
        sa.Column("has_history", sa.Boolean(), nullable=False),
        sa.Column("fallback", sa.Boolean(), nullable=False),
        sa.Column("content_ids", sa.JSON(), nullable=False),
        sa.Column("baseline_ids", sa.JSON(), nullable=False),
        sa.Column("ratings", sa.JSON()),
    )
    op.create_index("ix_blind_evaluations_user_id", "blind_evaluations", ["user_id"])


def downgrade() -> None:
    op.drop_table("blind_evaluations")
