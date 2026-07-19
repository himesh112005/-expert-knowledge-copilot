"""
Admin schemas — dashboard summary and analytics models.
"""

from __future__ import annotations

from pydantic import BaseModel


class AdminDashboardSummaryResponse(BaseModel):
    total_queries: int
    average_confidence: float
    flagged_conflicts_total: int
    flagged_conflicts_by_type: dict[str, int]
    active_documents: int
    queries_needing_review: int
    system_status: str = "all services healthy"
    uptime_seconds: float



class SystemHealthResponse(BaseModel):
    db_size: str
    db_size_bytes: int
    chroma_collection_count: int
    chroma_total_chunks: int
    redis_status: str
    uptime_seconds: float
    error_count: int


