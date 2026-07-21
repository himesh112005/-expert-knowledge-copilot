"""add content_hash to documents

Revision ID: 20260714_add_hash
Revises: 20260711_391f61e8f96d
Create Date: 2026-07-14 16:30:00.000000

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260714_add_hash"
down_revision = "391f61e8f96d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("content_hash", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("documents", "content_hash")
