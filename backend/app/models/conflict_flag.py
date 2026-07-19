"""
SQLAlchemy model — ConflictFlag

Uses a custom IntegerList TypeDecorator so document_ids stores as
a JSON text string on both PostgreSQL and SQLite. This enables real
integration tests with SQLite without losing functionality.
"""

import json

from sqlalchemy import Boolean, Integer, Text, TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class IntegerList(TypeDecorator):
    """
    Stores a list of integers as a JSON string in a TEXT column.
    Works on both PostgreSQL and SQLite, enabling real integration tests.

    Note: Phase 1 used PostgreSQL-native ARRAY(Integer). This replacement
    uses TEXT/JSON for cross-database compatibility; native ARRAY was removed.
    Functional behaviour (read/write list[int]) is identical.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: list[int] | None, dialect) -> str | None:
        if value is None:
            return None
        return json.dumps(value)

    def process_result_value(self, value: str | None, dialect) -> list[int] | None:
        if value is None:
            return None
        return json.loads(value)


class ConflictFlag(Base):
    __tablename__ = "conflict_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # Stored as JSON text — works on SQLite and PostgreSQL alike
    document_ids: Mapped[list[int]] = mapped_column(
        IntegerList,
        nullable=False,
        comment="JSON-serialized list of conflicting document IDs",
    )
    flag_type: Mapped[str] = mapped_column(
        Text,
        default="conflict",
        server_default="conflict",
        nullable=False,
        comment="Type of flag: conflict | compliance_gap",
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
