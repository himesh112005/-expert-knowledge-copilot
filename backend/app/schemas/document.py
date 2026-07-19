"""Pydantic schemas for Document upload/status endpoints."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    id: int
    filename: str
    status: str
    category: Optional[str] = None
    content_hash: Optional[str] = None
    uploaded_at: datetime
    uploaded_by: Optional[int] = None

    model_config = {"from_attributes": True}


class DocumentStatusUpdate(BaseModel):
    status: str
    category: Optional[str] = None
