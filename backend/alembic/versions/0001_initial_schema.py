"""Initial schema — all 5 models.

Revision ID: 0001
Revises:
Create Date: 2026-07-10

Creates tables: users, documents, chat_logs, feedbacks, conflict_flags.
document_ids in conflict_flags is TEXT (JSON-serialized) for cross-DB
compatibility (see IntegerList TypeDecorator in models/conflict_flag.py).
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── users ────────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum("admin", "engineer", "viewer", name="user_role"),
            nullable=False,
            server_default="viewer",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # ── documents ─────────────────────────────────────────────────────────────
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=512), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "processing",
                "indexed",
                "failed",
                name="document_status",
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("category", sa.String(length=128), nullable=True),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("uploaded_by", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_documents_id", "documents", ["id"])

    # ── chat_logs ─────────────────────────────────────────────────────────────
    op.create_table(
        "chat_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("response", sa.Text(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("agent_trace", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_logs_id", "chat_logs", ["id"])

    # ── feedbacks ─────────────────────────────────────────────────────────────
    op.create_table(
        "feedbacks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("chat_log_id", sa.Integer(), nullable=False),
        sa.Column("thumbs_up_down", sa.Boolean(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["chat_log_id"], ["chat_logs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_log_id"),
    )
    op.create_index("ix_feedbacks_id", "feedbacks", ["id"])

    # ── conflict_flags ────────────────────────────────────────────────────────
    op.create_table(
        "conflict_flags",
        sa.Column("id", sa.Integer(), nullable=False),
        # JSON-serialized list of integers — works on PostgreSQL and SQLite
        sa.Column(
            "document_ids",
            sa.Text(),
            nullable=False,
            comment="JSON-serialized list of conflicting document IDs",
        ),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("resolved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conflict_flags_id", "conflict_flags", ["id"])


def downgrade() -> None:
    op.drop_index("ix_conflict_flags_id", table_name="conflict_flags")
    op.drop_table("conflict_flags")
    op.drop_index("ix_feedbacks_id", table_name="feedbacks")
    op.drop_table("feedbacks")
    op.drop_index("ix_chat_logs_id", table_name="chat_logs")
    op.drop_table("chat_logs")
    op.drop_index("ix_documents_id", table_name="documents")
    op.drop_table("documents")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")
    # Drop PostgreSQL enum types (no-op on SQLite)
    op.execute("DROP TYPE IF EXISTS user_role")
    op.execute("DROP TYPE IF EXISTS document_status")
