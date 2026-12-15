"""Giữ nguồn và các ca phục vụ của thực đơn tham khảo theo từng quán."""

import sqlalchemy as sa

from alembic import op

revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("restaurants", sa.Column("menu_reference", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("restaurants", "menu_reference")
