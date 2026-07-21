from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.supervisor import SupervisorResult
from app.models.chat_log import ChatLog


@pytest.mark.asyncio
async def test_feedback_and_review_queue_flow(
    client: AsyncClient, db_session: AsyncSession, test_user
):
    """
    1. Create a ChatLog.
    2. Submit thumbs-down feedback.
    3. Assert the ChatLog is marked needs_review and appears in GET /api/admin/review-queue.
    4. Patch needs_review to False via PATCH /api/admin/review-queue/{id}/resolve.
    5. Assert it no longer appears in the review queue.
    """
    # ── 1. Create a ChatLog ──────────────────────────────────────────────────
    log = ChatLog(
        user_id=test_user.id,
        query="What is the pressure limit?",
        response="10 bar",
        confidence_score=90.0,
        agent_trace=["query_agent"],
        needs_review=False,
    )
    db_session.add(log)
    await db_session.commit()
    await db_session.refresh(log)

    # ── 2. Submit thumbs-down feedback ───────────────────────────────────────
    # Endpoint accepts: POST /api/chat/{chat_log_id}/feedback
    resp = await client.post(
        f"/api/chat/{log.id}/feedback",
        json={"thumbs_up_down": False, "note": "Too high!"},
    )
    assert resp.status_code == 201

    # Refresh log and check needs_review
    await db_session.refresh(log)
    assert log.needs_review is True

    # ── 3. Check Admin Review Queue ──────────────────────────────────────────
    test_user.role = "admin"
    resp = await client.get("/api/admin/review-queue")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["id"] == log.id
    assert data[0]["feedback"]["thumbs_up_down"] is False
    assert data[0]["feedback"]["note"] == "Too high!"

    # ── 4. Resolve/Mark Reviewed ─────────────────────────────────────────────
    resp = await client.patch(f"/api/admin/review-queue/{log.id}/resolve")
    assert resp.status_code == 200

    # Refresh log and check needs_review
    await db_session.refresh(log)
    assert log.needs_review is False

    # Check our resolved log is no longer in the Review Queue
    resp = await client.get("/api/admin/review-queue")
    assert resp.status_code == 200
    data = resp.json()
    review_ids = [item["id"] for item in data]
    assert log.id not in review_ids


@pytest.mark.asyncio
async def test_low_confidence_auto_flags_for_review(
    client: AsyncClient, db_session: AsyncSession, test_user
):
    """
    Submit a query that results in a confidence score < 50,
    assert it automatically gets marked needs_review and appears in the queue.
    """
    mock_result = SupervisorResult(
        final_answer="Low confidence answer",
        sources=[],
        confidence=45.0,  # < 50
        agent_trace=["query_agent"],
        guardrail_verdict=[],
        guardrail_warning=None,
        intent="lookup",
    )

    with patch("app.api.routes.chat.run_supervisor", new=AsyncMock(return_value=mock_result)):
        response = await client.post("/api/chat", json={"query": "Uncertain query"})

    assert response.status_code == 200
    data = response.json()
    log_id = data["chat_log_id"]

    # Verify in DB
    result = await db_session.execute(select(ChatLog).where(ChatLog.id == log_id))
    log = result.scalars().first()
    assert log is not None
    assert log.needs_review is True

    # Check Admin Review Queue
    test_user.role = "admin"
    resp = await client.get("/api/admin/review-queue")
    assert resp.status_code == 200
    queue = resp.json()
    assert any(item["id"] == log_id for item in queue)
