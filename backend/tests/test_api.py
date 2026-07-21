"""
Smoke tests for FastAPI health, auth, and chat endpoints.
Uses real SQLite DB (via conftest.py fixtures), not fully mocked sessions.

Run: pytest backend/tests/test_api.py -v
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

# ── Health ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    """GET /health must return 200 with status=ok."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "service" in data


# ── Auth: register + login ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_register_new_user(client: AsyncClient):
    """POST /api/auth/register creates a new user and returns UserResponse."""
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "newuser@example.com",
            "password": "securepass123",
            "role": "viewer",
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["email"] == "newuser@example.com"
    assert data["role"] == "viewer"
    assert "id" in data


@pytest.mark.asyncio
async def test_login_returns_token(client: AsyncClient):
    """POST /api/auth/token with valid credentials returns a JWT access token."""
    # First register
    await client.post(
        "/api/auth/register",
        json={"email": "logintest@example.com", "password": "mypassword"},
    )
    # Then login
    response = await client.post(
        "/api/auth/token",
        data={"username": "logintest@example.com", "password": "mypassword"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password_returns_401(client: AsyncClient):
    """POST /api/auth/token with wrong password must return 401."""
    await client.post(
        "/api/auth/register",
        json={"email": "wrongpw@example.com", "password": "correct"},
    )
    response = await client.post(
        "/api/auth/token",
        data={"username": "wrongpw@example.com", "password": "incorrect"},
    )
    assert response.status_code == 401


# ── Chat: auth required ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_without_auth_returns_401(client: AsyncClient):
    """
    POST /api/chat without Authorization header must return 401.
    The client fixture overrides get_current_user to return test_user,
    so we test with a clean client that has no override.
    """
    from httpx import ASGITransport
    from httpx import AsyncClient as PlainClient

    from app.main import app

    # Temporarily clear overrides so get_current_user runs for real
    saved_overrides = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    try:
        async with PlainClient(transport=ASGITransport(app=app), base_url="http://test") as plain:
            response = await plain.post("/api/chat", json={"query": "test"})
        assert response.status_code == 401
    finally:
        app.dependency_overrides = saved_overrides


@pytest.mark.asyncio
async def test_chat_with_auth_returns_200(client: AsyncClient):
    """
    POST /api/chat with auth (via conftest override) should return 200.
    Mocks run_supervisor to return a SupervisorResult.
    """
    from unittest.mock import AsyncMock, patch

    from app.agents.supervisor import SupervisorResult

    mock_result = SupervisorResult(
        final_answer="Stub answer for testing",
        sources=[{"filename": "spec.pdf", "page": 2}],
        confidence=85.0,
        agent_trace=["intent_classifier", "query_lookup", "guardrail"],
        guardrail_verdict=[],
        guardrail_warning=None,
        intent="lookup",
    )
    with patch("app.api.routes.chat.run_supervisor", new=AsyncMock(return_value=mock_result)):
        response = await client.post("/api/chat", json={"query": "What is the torque spec?"})

    assert response.status_code == 200, response.text
    data = response.json()
    assert "response" in data
    assert data["response"] == "Stub answer for testing"
    assert data["confidence_score"] == 85.0
    assert "chat_log_id" in data
    assert data["agent_trace"] == ["intent_classifier", "query_lookup", "guardrail"]
    assert data["intent"] == "lookup"


@pytest.mark.asyncio
async def test_delete_document_as_admin(client: AsyncClient, db_session: AsyncSession, test_user):
    """
    DELETE /api/admin/documents/{id} must remove the document row and succeed when role=admin.
    """
    from app.models.document import Document

    test_user.role = "admin"
    doc = Document(
        filename="to_delete.pdf",
        status="indexed",
        category="general",
        uploaded_by=test_user.id,
    )
    db_session.add(doc)
    await db_session.commit()
    await db_session.refresh(doc)

    resp = await client.delete(f"/api/admin/documents/{doc.id}")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_list_chat_logs_as_admin(client: AsyncClient, db_session: AsyncSession, test_user):
    """
    GET /api/admin/chat-logs must return paginated chat logs with agent_trace when role=admin.
    """
    from app.models.chat_log import ChatLog

    test_user.role = "admin"
    log = ChatLog(
        user_id=test_user.id,
        query="Why did Pump A overheat?",
        response="Bearing wear detected.",
        confidence_score=92.5,
        agent_trace=["intent_classifier", "rca_agent", "guardrail"],
    )
    db_session.add(log)
    await db_session.commit()

    resp = await client.get("/api/admin/chat-logs")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["query"] == "Why did Pump A overheat?"
    assert data[0]["agent_trace"] == ["intent_classifier", "rca_agent", "guardrail"]


@pytest.mark.asyncio
async def test_admin_dashboard_summary(client: AsyncClient, db_session: AsyncSession, test_user):
    """
    GET /api/admin/dashboard-summary must return aggregated counts and averages for admin dashboard.
    """
    from app.models.chat_log import ChatLog
    from app.models.conflict_flag import ConflictFlag

    test_user.role = "admin"

    log1 = ChatLog(
        user_id=test_user.id,
        query="Dashboard query 1",
        response="Resp 1",
        confidence_score=80.0,
        needs_review=True,
    )
    log2 = ChatLog(
        user_id=test_user.id,
        query="Dashboard query 2",
        response="Resp 2",
        confidence_score=90.0,
        needs_review=False,
    )
    flag1 = ConflictFlag(
        document_ids=[1, 2],
        description="Conflict flag 1",
        flag_type="conflict",
        resolved=False,
    )
    flag2 = ConflictFlag(
        document_ids=[2, 3],
        description="Compliance gap flag 1",
        flag_type="compliance_gap",
        resolved=False,
    )
    db_session.add_all([log1, log2, flag1, flag2])
    await db_session.commit()

    resp = await client.get("/api/admin/dashboard-summary")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_queries"] >= 2
    assert data["average_confidence"] > 0.0
    assert data["flagged_conflicts_total"] >= 2
    assert data["flagged_conflicts_by_type"]["conflict"] >= 1
    assert data["flagged_conflicts_by_type"]["compliance_gap"] >= 1
    assert data["queries_needing_review"] >= 1
    assert data["system_status"] == "all services healthy"
    assert "uptime_seconds" in data
    assert data["uptime_seconds"] >= 0.0


@pytest.mark.asyncio
async def test_agent_latencies_in_chat_and_admin(
    client: AsyncClient, db_session: AsyncSession, test_user
):
    """
    POST /api/chat must return agent_latencies in the response and persist them,
    and GET /api/admin/chat-logs must return agent_latencies.
    """
    test_user.role = "admin"
    resp = await client.post(
        "/api/chat",
        json={"query": "What is the maintenance procedure for turbine blades?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "agent_latencies" in data
    assert isinstance(data["agent_latencies"], list)
    assert len(data["agent_latencies"]) > 0
    for hop in data["agent_latencies"]:
        assert "agent" in hop
        assert "latency_ms" in hop
        assert isinstance(hop["latency_ms"], float) or isinstance(hop["latency_ms"], int)

    # Verify admin chat logs endpoint
    admin_resp = await client.get("/api/admin/chat-logs")
    assert admin_resp.status_code == 200
    admin_data = admin_resp.json()
    assert len(admin_data) > 0
    latest_log = admin_data[0]
    assert "agent_latencies" in latest_log
    assert isinstance(latest_log["agent_latencies"], list)
    assert len(latest_log["agent_latencies"]) > 0


@pytest.mark.asyncio
async def test_delete_document_invalidates_bm25(
    client: AsyncClient, db_session: AsyncSession, test_user
):
    """
    DELETE /api/admin/documents/{id} must invalidate BM25 cache so deleted chunks do not appear in queries.
    """
    from app.models.document import Document
    from app.agents.ingest_agent import _collection_name, get_chroma_client
    from app.agents.query_agent import _get_or_build_bm25, _bm25_cache

    test_user.role = "admin"
    doc = Document(
        filename="bm25_delete_test.txt",
        status="indexed",
        category="bm25_category",
        uploaded_by=test_user.id,
    )
    db_session.add(doc)
    await db_session.commit()
    await db_session.refresh(doc)

    client_chroma = get_chroma_client()
    coll_name = _collection_name("bm25_category")
    coll = client_chroma.get_or_create_collection(name=coll_name)
    coll.upsert(
        ids=[f"{doc.id}_chunk_0"],
        embeddings=[[0.1] * 384],
        documents=["Special unique token xyzzyspecialbm25 for testing deletion cache."],
        metadatas=[
            {
                "doc_id": doc.id,
                "filename": "bm25_delete_test.txt",
                "category": "bm25_category",
                "page": 1,
            }
        ],
    )

    # Populate BM25 cache
    bm25_entry = _get_or_build_bm25(coll_name, coll)
    assert bm25_entry is not None
    assert coll_name in _bm25_cache

    # Delete document via API
    resp = await client.delete(f"/api/admin/documents/{doc.id}")
    assert resp.status_code == 200

    # Cache should be invalidated and chunk removed from ChromaDB
    assert coll_name not in _bm25_cache
    new_bm25 = _get_or_build_bm25(coll_name, coll)
    if new_bm25 is not None:
        assert f"{doc.id}_chunk_0" not in new_bm25.ids


@pytest.mark.asyncio
async def test_reprocess_document(
    client: AsyncClient, db_session: AsyncSession, test_user, tmp_path
):
    """
    PATCH /api/admin/documents/{doc_id}/reprocess must clear old embeddings and re-run ingest cleanly.
    """
    from app.models.document import Document
    from app.agents.ingest_agent import _collection_name, get_chroma_client

    test_user.role = "admin"
    test_file = tmp_path / "reprocess_test.txt"
    test_file.write_text(
        "Valve stem maintenance: check pressure and grease every 30 days.",
        encoding="utf-8",
    )

    doc = Document(
        filename="reprocess_test.txt",
        status="indexed",
        category="reprocess_cat",
        file_path=str(test_file),
        uploaded_by=test_user.id,
    )
    db_session.add(doc)
    await db_session.commit()
    await db_session.refresh(doc)

    client_chroma = get_chroma_client()
    coll_name = _collection_name("reprocess_cat")
    coll = client_chroma.get_or_create_collection(name=coll_name)
    coll.upsert(
        ids=[f"{doc.id}_old_chunk"],
        embeddings=[[0.1] * 384],
        documents=["Old stale chunk before reprocess."],
        metadatas=[
            {
                "doc_id": doc.id,
                "filename": "reprocess_test.txt",
                "category": "reprocess_cat",
                "page": 1,
            }
        ],
    )

    resp = await client.patch(f"/api/admin/documents/{doc.id}/reprocess")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "indexed"

    # Verify old chunk was removed and only new chunk(s) exist
    remaining = coll.get(include=["metadatas"])
    doc_chunk_ids = [
        cid for cid, m in zip(remaining["ids"], remaining["metadatas"]) if m.get("doc_id") == doc.id
    ]
    assert f"{doc.id}_old_chunk" not in doc_chunk_ids
    assert len(doc_chunk_ids) >= 1


@pytest.mark.asyncio
async def test_duplicate_document_upload_warning_and_replace(
    client: AsyncClient, db_session: AsyncSession, test_user, tmp_path
):
    """
    POST /api/upload must warn with 409 if filename+category exists and replace=False,
    and replace existing record/embeddings when replace=True.
    """
    from app.models.document import Document
    from sqlalchemy import select

    test_user.role = "admin"
    file_content = b"Initial document content for duplicate test."
    file1 = ("test_duplicate.txt", file_content, "text/plain")

    # Initial upload
    resp1 = await client.post(
        "/api/upload",
        data={"category": "dup_category", "replace": "false"},
        files={"file": file1},
    )
    assert resp1.status_code == 201
    data1 = resp1.json()
    doc_id = data1["id"]
    assert data1["content_hash"] is not None

    # Duplicate upload without replace=True -> should return 409
    file2 = ("test_duplicate.txt", b"New updated content.", "text/plain")
    resp2 = await client.post(
        "/api/upload",
        data={"category": "dup_category", "replace": "false"},
        files={"file": file2},
    )
    assert resp2.status_code == 409
    assert "already exists" in resp2.json()["detail"]

    # Duplicate upload with replace=True -> should succeed (201) and reuse existing ID
    file3 = ("test_duplicate.txt", b"New updated content.", "text/plain")
    resp3 = await client.post(
        "/api/upload",
        data={"category": "dup_category", "replace": "true"},
        files={"file": file3},
    )
    assert resp3.status_code == 201
    data3 = resp3.json()
    assert data3["id"] == doc_id
    assert data3["content_hash"] != data1["content_hash"]

    # Verify no duplicate rows in database
    result = await db_session.execute(
        select(Document).where(
            Document.filename == "test_duplicate.txt",
            Document.category == "dup_category",
        )
    )
    all_docs = result.scalars().all()
    assert len(all_docs) == 1


@pytest.mark.asyncio
async def test_role_permissions_and_management(
    client: AsyncClient, db_session: AsyncSession, test_user
):
    """
    Verify role-based permissions:
      - technician gets 403 on /api/admin/documents and /api/admin/dashboard-summary
      - plant_manager gets 200 on /api/admin/dashboard-summary but 403 on DELETE /api/admin/documents/1 and /api/admin/users
      - admin can PATCH /api/admin/users/{user_id}/role successfully
    """
    # 1. Test technician restrictions
    test_user.role = "technician"
    resp_tech_docs = await client.get("/api/admin/documents")
    assert resp_tech_docs.status_code == 403
    resp_tech_dash = await client.get("/api/admin/dashboard-summary")
    assert resp_tech_dash.status_code == 403

    # 2. Test plant_manager permissions
    test_user.role = "plant_manager"
    resp_mgr_dash = await client.get("/api/admin/dashboard-summary")
    assert resp_mgr_dash.status_code == 200
    resp_mgr_del = await client.delete("/api/admin/documents/999")
    assert resp_mgr_del.status_code == 403
    resp_mgr_users = await client.get("/api/admin/users")
    assert resp_mgr_users.status_code == 403

    # 3. Test admin changing a user's role
    test_user.role = "admin"
    resp_patch = await client.patch(
        f"/api/admin/users/{test_user.id}/role", json={"role": "safety_officer"}
    )
    assert resp_patch.status_code == 200
    assert resp_patch.json()["role"] == "safety_officer"


@pytest.mark.asyncio
async def test_system_health_endpoint(client: AsyncClient, test_user):
    """
    Verify GET /api/admin/system-health returns db_size, chroma_collection_count, redis_status, uptime_seconds, and error_count.
    """
    test_user.role = "admin"
    resp = await client.get("/api/admin/system-health")
    assert resp.status_code == 200
    data = resp.json()
    assert "db_size" in data
    assert "db_size_bytes" in data
    assert "chroma_collection_count" in data
    assert "chroma_total_chunks" in data
    assert "redis_status" in data
    assert "uptime_seconds" in data
    assert "error_count" in data
    assert isinstance(data["uptime_seconds"], float)
    assert isinstance(data["error_count"], int)
