# backend/app/models/__init__.py
# Import all models so Alembic can discover them via Base.metadata
from app.models.chat_log import ChatLog
from app.models.conflict_flag import ConflictFlag
from app.models.document import Document
from app.models.feedback import Feedback
from app.models.report import Report
from app.models.user import User

__all__ = ["User", "Document", "ChatLog", "Feedback", "ConflictFlag", "Report"]
