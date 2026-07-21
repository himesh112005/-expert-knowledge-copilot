"""add agent_latencies to chat_logs

Revision ID: 20260715_add_lat
Revises: 20260714_add_hash
Create Date: 2026-07-15 10:30:00.000000

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260715_add_lat"
down_revision = "20260714_add_hash"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_logs", sa.Column("agent_latencies", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_logs", "agent_latencies")
