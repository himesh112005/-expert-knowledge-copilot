"""
Chat router — multi-agent Q&A endpoint wired to LangGraph Supervisor.

All queries now flow through:
  intent_classifier → [query_agent | rca_agent | not_implemented] → guardrail

Auth enforced via get_current_user on all endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.supervisor import run_supervisor
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.chat_log import ChatLog
from app.models.feedback import Feedback
from app.models.user import User
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    FeedbackRequest,
    FeedbackSubmitRequest,
)

router = APIRouter()


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Accept a natural-language query and return a multi-agent grounded answer.

    Pipeline (via LangGraph Supervisor):
      1. intent_classifier — Groq classifies query as lookup|rca|trend|compliance.
      2. Route to appropriate agent:
           lookup     → QueryAgent  (hybrid BM25+vector retrieval → Groq)
           rca        → RCAAgent    (retrieval + ChatLog history → structured RCA)
           trend      → placeholder (visible "not yet implemented" message)
           compliance → placeholder (visible "not yet implemented" message)
      3. guardrail — Groq verifies claims sentence-by-sentence against source context.
      4. Persist to ChatLog, return full response with agent_trace + verdicts.
    """
    # ── Run the full multi-agent pipeline ────────────────────────────────────
    result = await run_supervisor(query=payload.query, db=db)

    needs_review = False
    if result.confidence is not None and result.confidence < 50:
        needs_review = True

    # ── Persist chat log ──────────────────────────────────────────────────────
    log = ChatLog(
        user_id=current_user.id,
        query=payload.query,
        response=result.final_answer,
        confidence_score=result.confidence,
        agent_trace=result.agent_trace,
        agent_latencies=result.agent_latencies,
        needs_review=needs_review,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    # ── Format sources for display ────────────────────────────────────────────
    source_strings = [
        f"{s.get('filename', 'unknown')} (page {s.get('page', '?')})"
        for s in (result.sources or [])
    ]

    return ChatResponse(
        response=result.final_answer,
        confidence_score=result.confidence,
        sources=source_strings,
        chat_log_id=log.id,
        agent_trace=result.agent_trace,
        agent_latencies=result.agent_latencies,
        guardrail_verdict=result.guardrail_verdict,
        guardrail_warning=result.guardrail_warning,
        intent=result.intent,
        checklist=result.checklist,
        covered_steps=result.covered_steps,
        missing_steps=result.missing_steps,
        trend_direction=result.trend_direction,
        forecast_values=result.forecast_values,
    )


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    payload: FeedbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit thumbs-up/down feedback for a chat log entry."""
    from sqlalchemy import select

    result = await db.execute(
        select(ChatLog).where(
            ChatLog.id == payload.chat_log_id,
            ChatLog.user_id == current_user.id,
        )
    )
    log = result.scalars().first()
    if log is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat log not found or does not belong to current user.",
        )

    # Update or insert feedback
    fb_result = await db.execute(select(Feedback).where(Feedback.chat_log_id == log.id))
    feedback = fb_result.scalars().first()
    if feedback is None:
        feedback = Feedback(chat_log_id=log.id)
        db.add(feedback)

    feedback.thumbs_up_down = payload.thumbs_up_down
    feedback.note = payload.note

    if payload.thumbs_up_down is False:
        log.needs_review = True

    await db.commit()
    return {"detail": "Feedback recorded"}


@router.post("/{chat_log_id}/feedback", status_code=status.HTTP_201_CREATED)
async def submit_feedback_by_id(
    chat_log_id: int,
    payload: FeedbackSubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit thumbs-up/down feedback via path parameter."""
    from sqlalchemy import select

    result = await db.execute(
        select(ChatLog).where(
            ChatLog.id == chat_log_id,
            ChatLog.user_id == current_user.id,
        )
    )
    log = result.scalars().first()
    if log is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat log not found or does not belong to current user.",
        )

    fb_result = await db.execute(select(Feedback).where(Feedback.chat_log_id == chat_log_id))
    feedback = fb_result.scalars().first()
    if feedback is None:
        feedback = Feedback(chat_log_id=chat_log_id)
        db.add(feedback)

    feedback.thumbs_up_down = payload.thumbs_up_down
    feedback.note = payload.note

    if payload.thumbs_up_down is False:
        log.needs_review = True

    await db.commit()
    return {"detail": "Feedback recorded"}
