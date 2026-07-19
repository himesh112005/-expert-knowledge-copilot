import json
from unittest.mock import patch

import chromadb
import pytest

from app.agents.supervisor import run_supervisor
from app.models.conflict_flag import ConflictFlag
from app.models.document import Document


@pytest.mark.asyncio
async def test_conflict_detector_agent_integration(db_session):
    from sqlalchemy import delete, select

    from app.agents.ingest_agent import get_embedding_model

    # Clear out any previous flags committed during other tests
    await db_session.execute(delete(ConflictFlag))
    await db_session.commit()

    # ── 1. Create two test documents in DB ──────────────────────────────────
    doc1 = Document(filename="doc1.txt", status="pending", category="specs", file_path="dummy1.txt")
    doc2 = Document(filename="doc2.txt", status="pending", category="specs", file_path="dummy2.txt")
    db_session.add(doc1)
    db_session.add(doc2)
    await db_session.commit()
    await db_session.refresh(doc1)
    await db_session.refresh(doc2)

    # ── 2. Add contradicting chunks to ChromaDB ─────────────────────────────
    client = chromadb.EphemeralClient()
    model = get_embedding_model()

    class FakeChromaEmbeddingFunction(chromadb.EmbeddingFunction):
        def name(self):
            return "fake_chroma_ef"

        def __call__(self, input):
            return [[0.0] * 384 for _ in input]


    # Manually index chunks with doc_ids into our mock Chroma EphemeralClient
    collection = client.get_or_create_collection(
        "cat_specs", embedding_function=FakeChromaEmbeddingFunction()
    )

    # Chunk 1
    collection.add(
        ids=[f"doc{doc1.id}_p1_c0"],
        documents=["The stage 1 compressor bolt torque spec is 40 Nm."],
        metadatas=[{"doc_id": doc1.id, "filename": "doc1.txt", "page": 1, "category": "specs"}],
    )
    # Chunk 2
    collection.add(
        ids=[f"doc{doc2.id}_p1_c0"],
        documents=["The stage 1 compressor bolt torque spec is 60 Nm."],
        metadatas=[{"doc_id": doc2.id, "filename": "doc2.txt", "page": 1, "category": "specs"}],
    )

    # ── 3. Mock Groq responses ──────────────────────────────────────────────
    mock_answer = "The torque spec for the stage 1 compressor bolt is 40 Nm or 60 Nm."

    conflict_json = json.dumps(
        {
            "conflict_detected": True,
            "description": "doc1.txt specifies 40 Nm, whereas doc2.txt specifies 60 Nm.",
        }
    )

    guardrail_json = json.dumps(
        {
            "verdicts": [
                {
                    "sentence": mock_answer,
                    "verdict": "SUPPORTED",
                    "reason": "Directly supported by the source text.",
                }
            ]
        }
    )

    def mock_call_groq(system_prompt, user_message, **kwargs):
        if "conflict" in system_prompt.lower() or "contradicting" in system_prompt.lower():
            return conflict_json
        if "fact-checking" in system_prompt or "supported" in system_prompt.lower():
            return guardrail_json
        # Otherwise query answer
        return mock_answer

    # ── 4. Execute supervisor query ──────────────────────────────────────────
    with (
        patch("app.agents.supervisor.call_groq", side_effect=mock_call_groq),
        patch("app.core.llm.call_groq", side_effect=mock_call_groq),
        patch("app.agents.guardrail_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.conflict_detector_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.query_agent._get_chroma_client", return_value=client),
        patch("app.agents.query_agent._get_embedding_model", return_value=model),
    ):

        result = await run_supervisor(
            "What is the torque spec for the stage 1 compressor bolt?", db=db_session
        )

    # ── 5. Assertions ───────────────────────────────────────────────────────
    # Assert final answer includes the conflict warning banner
    assert "Conflict Warning" in result.final_answer
    assert "doc1.txt specifies 40 Nm" in result.final_answer

    # Assert agent trace contains conflict_detector
    assert "conflict_detector" in result.agent_trace

    # Assert ConflictFlag row is created in DB
    db_result = await db_session.execute(select(ConflictFlag))
    flags = db_result.scalars().all()
    assert len(flags) == 1
    assert flags[0].resolved is False
    assert "doc1.txt specifies 40 Nm" in flags[0].description
    assert doc1.id in flags[0].document_ids
    assert doc2.id in flags[0].document_ids
