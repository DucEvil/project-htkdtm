"""Optional image URL for each restaurant menu item."""

import sqlalchemy as sa

from alembic import op

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("menu_items", sa.Column("image_url", sa.String(2048), nullable=True))


def downgrade():
    op.drop_column("menu_items", "image_url")
