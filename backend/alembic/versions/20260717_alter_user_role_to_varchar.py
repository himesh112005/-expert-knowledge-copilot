"""Alter users.role column to VARCHAR(50) to support all Phase 6 roles cleanly without enum casting issues.

Revision ID: 20260717_alter_role
Revises: 20260715_add_agent_latencies_to_chat_logs
Create Date: 2026-07-17

"""

from __future__ import annotations
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "20260717_alter_role"
down_revision: Union[str, None] = "20260715_add_lat"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Convert role column to VARCHAR(50) and drop old user_role enum
    op.alter_column(
        "users",
        "role",
        type_=sa.String(length=50),
        existing_type=sa.Enum("admin", "engineer", "viewer", name="user_role"),
        postgresql_using="role::VARCHAR",
        nullable=False,
        server_default="technician",
    )
    # Drop enum type if it exists
    op.execute("DROP TYPE IF EXISTS user_role;")


def downgrade() -> None:
    pass
