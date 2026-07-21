"""
SQLAlchemy model — ChatLog
"""

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    TypeDecorator,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class StringList(TypeDecorator):
    """
    Stores a list of strings as a JSON string in a TEXT column.
    Works on both PostgreSQL and SQLite.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: list[str] | None, dialect) -> str | None:
        if value is None:
            return None
        return json.dumps(value)

    def process_result_value(self, value: str | None, dialect) -> list[str] | None:
        if value is None:
            return None
        try:
            return json.loads(value)
        except Exception:
            return []


class JsonData(TypeDecorator):
    """
    Stores structured JSON (list or dict) as a JSON string in a TEXT column.
    Works on both PostgreSQL and SQLite.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect) -> str | None:
        if value is None:
            return None
        return json.dumps(value)

    def process_result_value(self, value: str | None, dialect) -> Any | None:
        if value is None:
            return None
        try:
            return json.loads(value)
        except Exception:
            return None


class ChatLog(Base):
    __tablename__ = "chat_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    response: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    agent_trace: Mapped[list[str] | None] = mapped_column(StringList, nullable=True)
    agent_latencies: Mapped[list[dict[str, Any]] | None] = mapped_column(JsonData, nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="chat_logs")  # noqa: F821
    feedback: Mapped["Feedback"] = relationship(  # noqa: F821
        "Feedback", back_populates="chat_log", uselist=False, lazy="select"
    )
