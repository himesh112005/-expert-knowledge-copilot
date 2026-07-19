"""
Integration tests for IngestAgent and QueryAgent.

Tests are "real" integration tests:
  - Real SQLite database (aiosqlite)
  - Real ChromaDB EphemeralClient (in-memory vector store)
  - Real SentenceTransformer embeddings (all-MiniLM-L6-v2, runs locally)
  - Mocked Groq API (avoids live API calls in CI)

Run: pytest backend/tests/test_ingest.py -v
"""

from __future__ import annotations

from unittest.mock import patch

import chromadb
import pytest
import pytest_asyncio
from docx import Document as DocxDocument
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.security import get_password_hash
from app.models.document import Document
from app.models.user import User

# ── Known-fact DOCX content ───────────────────────────────────────────────────
KNOWN_FACT = (
    "The maximum operating pressure of valve V-101 is 150 PSI. "
    "Valve V-101 is a ball valve installed on the high-pressure steam line. "
    "Regular inspection of valve V-101 must be performed every 90 days per SOP-MAINT-007. "
    "Exceeding 150 PSI will trigger the pressure relief mechanism and may cause equipment damage."
)


@pytest.fixture(scope="module")
def test_docx_path(tmp_path_factory) -> str:
    """Create a test DOCX file with a known industrial fact for retrieval testing."""
    tmp_dir = tmp_path_factory.mktemp("fixtures")
    docx_path = str(tmp_dir / "test_valve_manual.docx")
    doc = DocxDocument()
    doc.add_heading("Valve Maintenance Manual", level=1)
    doc.add_paragraph(KNOWN_FACT)
    doc.add_paragraph("Lubrication schedule: Apply ISO VG 46 grease to valve stem every 30 days.")
    doc.save(docx_path)
    return docx_path


@pytest.fixture(scope="module")
def chroma_client() -> chromadb.ClientAPI:
    """In-memory ChromaDB for the test module."""
    return chromadb.EphemeralClient()


@pytest.fixture(scope="module")
def module_db_engine():
    """Synchronous engine creation for module-scoped async fixtures."""
    import asyncio

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    async def _create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        return engine

    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(_create())
    finally:
        loop.close()
    return result


@pytest_asyncio.fixture(scope="module")
async def module_db_session(module_db_engine) -> AsyncSession:
    """Persistent session for the whole test module (no rollback between tests)."""
    factory = async_sessionmaker(module_db_engine, expire_on_commit=False)
    async with factory() as session:
        # Seed a test user for FK references
        user = User(
            email="ingest_tester@example.com",
            hashed_password=get_password_hash("pw"),
            role="engineer",
        )
        session.add(user)
        await session.commit()
        yield session


# ═════════════════════════════════════════════════════════════════════════════
# TEST 1: Ingest a DOCX file → Document.status becomes "indexed"
# ═════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_ingest_docx_creates_indexed_document(
    module_db_session: AsyncSession,
    chroma_client: chromadb.ClientAPI,
    test_docx_path: str,
):
    """
    Verifies the full ingest pipeline:
      1. Creates a Document record in SQLite.
      2. Calls run_ingest() directly (bypasses Celery).
      3. Asserts Document.status == "indexed".
      4. Asserts ChromaDB collection has ≥ 1 chunk.
      5. Asserts chunk metadata contains correct filename and page number.
    """
    from sqlalchemy import select

    from app.agents.ingest_agent import get_embedding_model, run_ingest

    # Create Document record
    doc = Document(
        filename="test_valve_manual.docx",
        status="pending",
        category="valve_maintenance",
        file_path=test_docx_path,
    )
    module_db_session.add(doc)
    await module_db_session.commit()
    await module_db_session.refresh(doc)
    doc_id = doc.id

    # Run the ingest pipeline with real embeddings and ephemeral ChromaDB
    model = get_embedding_model()
    result = await run_ingest(
        document_id=doc_id,
        db=module_db_session,
        chroma_client=chroma_client,
        model=model,
    )

    # ── Assert: pipeline result ────────────────────────────────────────────
    assert result["status"] == "indexed", f"Expected 'indexed', got: {result}"
    assert result["chunks_indexed"] >= 1, "Expected at least 1 chunk to be indexed"
    assert result["error"] is None

    # ── Assert: Document status updated in SQLite ──────────────────────────
    await module_db_session.refresh(doc)
    fresh = (
        (await module_db_session.execute(select(Document).where(Document.id == doc_id)))
        .scalars()
        .first()
    )
    assert fresh is not None
    assert fresh.status == "indexed", f"Document status should be 'indexed', got: {fresh.status}"

    # ── Assert: ChromaDB collection has chunks ────────────────────────────
    coll_name = "cat_valve_maintenance"
    try:
        collection = chroma_client.get_collection(coll_name)
    except Exception:
        # Try normalised name
        collection = None
        for c in chroma_client.list_collections():
            if "valve" in c.name or "maintenance" in c.name:
                collection = chroma_client.get_collection(c.name)
                break
    assert collection is not None, f"ChromaDB collection '{coll_name}' not found"
    count = collection.count()
    assert count >= 1, f"Expected ≥1 chunks in ChromaDB, got {count}"

    # ── Assert: chunk metadata is correct ─────────────────────────────────
    items = collection.get(include=["metadatas"])
    meta_list = items.get("metadatas") or []
    assert len(meta_list) >= 1
    first_meta = meta_list[0]
    assert first_meta.get("doc_id") == doc_id
    assert (
        "valve_manual" in first_meta.get("filename", "").lower()
        or "test" in first_meta.get("filename", "").lower()
    )
    assert first_meta.get("page") == 1


# ═════════════════════════════════════════════════════════════════════════════
# TEST 2: Upload DOCX → query → answer contains known keyword + citation
# ═════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_chat_returns_citation_for_known_question(
    module_db_session: AsyncSession,
    chroma_client: chromadb.ClientAPI,
    test_docx_path: str,
):
    """
    End-to-end retrieval test:
      1. Assumes test_ingest_docx_creates_indexed_document has already run
         (same module_db_session + chroma_client).
      2. Mocks _call_groq_with_retry to return the raw context (echo response).
         This lets us test retrieval quality without a real Groq key.
      3. Calls run_query() for a question about the known fact.
      4. Asserts:
         - The answer contains "150" (the known pressure value).
         - At least one source citation is returned.
         - The confidence score is between 0 and 100.
    """
    from app.agents.ingest_agent import get_embedding_model
    from app.agents.query_agent import run_query

    model = get_embedding_model()

    # Mock Groq to echo back the context — tests retrieval, not LLM generation.
    def mock_groq(context: str, query: str) -> str:
        # Simulate an answer that includes the retrieved context
        return f"Based on the indexed documents: {context[:500]}"

    with patch("app.agents.query_agent._call_groq_with_retry", side_effect=mock_groq):
        result = await run_query(
            query="What is the maximum operating pressure of valve V-101?",
            chroma_client=chroma_client,
            model=model,
        )

    # ── Assert: answer contains the known fact ──────────────────────────────
    assert result.answer, "Answer should not be empty"
    assert "150" in result.answer, f"Expected '150' (PSI value) in answer, got:\n{result.answer}"

    # ── Assert: at least one source citation returned ───────────────────────
    assert len(result.sources) >= 1, f"Expected at least 1 source citation, got: {result.sources}"
    first_source = result.sources[0]
    assert "filename" in first_source
    assert "page" in first_source
    assert first_source["page"] == 1

    # ── Assert: confidence score is valid ──────────────────────────────────
    assert result.confidence_score is not None, "Confidence score should be set"
    assert (
        0 <= result.confidence_score <= 100
    ), f"Confidence score {result.confidence_score} out of [0, 100] range"
