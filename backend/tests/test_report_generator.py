"""
Integration tests for Report Generator Agent.
"""

import pytest
from httpx import AsyncClient

from app.models.chat_log import ChatLog
from app.models.conflict_flag import ConflictFlag


@pytest.mark.asyncio
async def test_report_generator_integration(
    client: AsyncClient,
    db_session,
    auth_headers: dict[str, str],
    test_user,
):
    """
    Seed ChatLog rows with known confidence scores and ConflictFlag rows,
    generate a report, and assert metrics and summary reflect the seed counts.
    """
    test_user.role = "admin"
    # 1. Seed 3 ChatLog rows (2 high confidence, 1 low confidence)
    log1 = ChatLog(
        user_id=1,
        query="High confidence turbine question",
        response="Answer 1",
        confidence_score=90.0,
        agent_trace=["query_agent"],
        needs_review=False,
    )
    log2 = ChatLog(
        user_id=1,
        query="Another high confidence question",
        response="Answer 2",
        confidence_score=85.0,
        agent_trace=["query_agent"],
        needs_review=False,
    )
    log3 = ChatLog(
        user_id=1,
        query="Low confidence uncertain query",
        response="Answer 3",
        confidence_score=40.0,
        agent_trace=["query_agent"],
        needs_review=True,
    )
    db_session.add_all([log1, log2, log3])

    # 2. Seed 1 ConflictFlag row
    flag = ConflictFlag(
        document_ids=[1, 2],
        description="Test source conflict",
        resolved=False,
        flag_type="conflict",
    )
    db_session.add(flag)
    await db_session.commit()

    # 3. Call POST /api/admin/reports/generate
    res_gen = await client.post(
        "/api/admin/reports/generate",
        headers=auth_headers,
    )
    assert res_gen.status_code == 200, res_gen.text
    report_data = res_gen.json()

    assert "id" in report_data
    assert "metrics" in report_data
    metrics = report_data["metrics"]
    assert metrics["total_queries"] >= 3
    assert metrics["low_confidence_count"] >= 1
    assert metrics["total_flags"] >= 1

    # 4. Call GET /api/admin/reports
    res_list = await client.get(
        "/api/admin/reports",
        headers=auth_headers,
    )
    assert res_list.status_code == 200
    reports = res_list.json()
    assert len(reports) >= 1

    # 5. Download report PDF
    report_id = report_data["id"]
    res_down = await client.get(
        f"/api/admin/reports/{report_id}/download",
        headers=auth_headers,
    )
    assert res_down.status_code == 200
    assert "application/pdf" in res_down.headers.get("content-type", "")
    assert res_down.content.startswith(b"%PDF")

