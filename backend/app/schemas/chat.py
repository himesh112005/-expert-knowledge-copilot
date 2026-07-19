"""Pydantic schemas for Chat endpoints — updated for Phase 3 multi-agent responses."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class ChatRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    confidence_score: Optional[float] = None
    sources: list[str] = []
    chat_log_id: Optional[int] = None
    # ── Phase 3 additions ───────────────────────────────────────────────────
    agent_trace: list[str] = []
    """Ordered list of agent nodes that processed this query (e.g. ['intent_classifier', 'query_agent', 'guardrail'])."""
    agent_latencies: Optional[list[dict[str, Any]]] = None
    """Ordered list of latency records per hop (e.g. [{'agent': 'intent_classifier', 'latency_ms': 12.5}])."""
    guardrail_verdict: Optional[list[dict[str, Any]]] = None
    """Per-sentence claim verdicts from GuardrailAgent. None if guardrail was skipped."""
    guardrail_warning: Optional[str] = None
    """Non-null if any claim was UNSUPPORTED — contains the ⚠️ banner text."""
    intent: Optional[str] = None
    """Classified intent: lookup | rca | trend | compliance."""
    checklist: Optional[list[str]] = None
    """Actionable maintenance checklist. Only present for RCA intent."""
    covered_steps: Optional[list[str]] = None
    """Safety required steps covered by the procedure. Only present for compliance intent."""
    missing_steps: Optional[list[str]] = None
    """Safety required steps missing from the procedure. Only present for compliance intent."""
    trend_direction: Optional[str] = None
    """Trend direction: increasing | decreasing | stable. Only present for trend intent."""
    forecast_values: Optional[list[float]] = None
    """Predicted failure counts for next 4 weeks. Only present for trend intent."""


class FeedbackRequest(BaseModel):
    chat_log_id: int
    thumbs_up_down: Optional[bool] = None
    note: Optional[str] = None


class FeedbackSubmitRequest(BaseModel):
    thumbs_up_down: Optional[bool] = None
    note: Optional[str] = None


class ChatLogResponse(BaseModel):
    id: int
    query: str
    response: str
    confidence_score: Optional[float] = None
    agent_trace: list[str] = []
    agent_latencies: Optional[list[dict[str, Any]]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class FeedbackResponse(BaseModel):
    id: int
    thumbs_up_down: Optional[bool] = None
    note: Optional[str] = None

    model_config = {"from_attributes": True}


class ReviewQueueItemResponse(BaseModel):
    id: int
    query: str
    response: str
    confidence_score: Optional[float] = None
    agent_trace: Optional[list[str]] = None
    agent_latencies: Optional[list[dict[str, Any]]] = None
    created_at: datetime
    needs_review: bool
    feedback: Optional[FeedbackResponse] = None

    model_config = {"from_attributes": True}

