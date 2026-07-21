"""
SQLAlchemy model — Feedback
"""

from sqlalchemy import Boolean, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Feedback(Base):
    __tablename__ = "feedbacks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    chat_log_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("chat_logs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    thumbs_up_down: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, comment="True = thumbs up, False = thumbs down"
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationship
    chat_log: Mapped["ChatLog"] = relationship("ChatLog", back_populates="feedback")  # noqa: F821
