import json
from unittest.mock import patch

import chromadb
import pytest
from sqlalchemy import select

from app.agents.supervisor import run_supervisor
from app.models.conflict_flag import ConflictFlag
from app.models.document import Document


@pytest.mark.asyncio
async def test_compliance_agent_integration(db_session):
    from sqlalchemy import delete

    # Clear out any previous flags committed during other tests
    await db_session.execute(delete(ConflictFlag))
    await db_session.commit()

    """
    Seed a document with chunks covering 4 of 6 required steps.
    Run a compliance query through supervisor, asserting missing_steps
    contains exactly the 2 uncovered items and a ConflictFlag is created.
    """
    # ── 1. Create a dummy document in DB ────────────────────────────────────
    doc = Document(
        filename="compressor_sop.txt",
        status="pending",
        category="specs",
        file_path="sop_dummy.txt",
    )
    db_session.add(doc)
    await db_session.commit()
    await db_session.refresh(doc)

    # ── 2. Add chunk to ChromaDB ────────────────────────────────────────────
    client = chromadb.EphemeralClient()

    class FakeChromaEmbeddingFunction(chromadb.EmbeddingFunction):
        def name(self):
            return "fake_chroma_ef"

        def __call__(self, input):
            return [[0.0] * 384 for _ in input]

    collection = client.get_or_create_collection(
        "cat_specs", embedding_function=FakeChromaEmbeddingFunction()
    )
    collection.add(
        ids=[f"doc{doc.id}_p1_c0"],
        documents=[
            "SOP: Verify lockout/tagout (LOTO) before inspection. Use correct PPE (glasses/gloves). "
            "Inspect and apply grease to O-ring lubrication seals. Finally, check torque specs."
        ],
        metadatas=[
            {
                "doc_id": doc.id,
                "filename": "compressor_sop.txt",
                "page": 1,
                "category": "specs",
            }
        ],
    )

    # ── 3. Mock Groq responses ──────────────────────────────────────────────
    compliance_json = json.dumps(
        {
            "covered_steps": [
                "Lockout/tagout verification before inspection",
                "PPE requirement confirmation",
                "O-ring lubrication check",
                "Torque spec verification",
            ],
            "missing_steps": [
                "Post-maintenance vibration test logged",
                "Shaft alignment measurement",
            ],
            "summary": "The procedure is missing post-maintenance vibration logging and shaft alignment measurement.",
        }
    )

    guardrail_json = json.dumps(
        {
            "verdicts": [
                {
                    "sentence": "The procedure is missing post-maintenance vibration logging.",
                    "verdict": "SUPPORTED",
                    "reason": "Directly supported.",
                }
            ]
        }
    )

    def mock_call_groq(system_prompt, user_message, **kwargs):
        if "intent classifier" in system_prompt.lower():
            return "compliance"
        if (
            "safety and regulatory compliance auditor" in system_prompt.lower()
            or "compliance_agent" in system_prompt.lower()
            or "regulatory safety" in system_prompt.lower()
        ):
            return compliance_json
        if "fact-checking" in system_prompt or "supported" in system_prompt.lower():
            return guardrail_json
        return "compliance"

    # ── 4. Execute supervisor query ──────────────────────────────────────────
    from app.agents.ingest_agent import get_embedding_model

    model = get_embedding_model()

    with (
        patch("app.agents.supervisor.call_groq", side_effect=mock_call_groq),
        patch("app.core.llm.call_groq", side_effect=mock_call_groq),
        patch("app.agents.compliance_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.guardrail_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.query_agent._get_chroma_client", return_value=client),
        patch("app.agents.query_agent._get_embedding_model", return_value=model),
    ):

        result = await run_supervisor("Is the compressor SOP compliant?", db=db_session)

    # ── 5. Assertions ───────────────────────────────────────────────────────
    assert result.intent == "compliance"
    assert "compliance_agent" in result.agent_trace
    assert result.covered_steps is not None
    assert len(result.covered_steps) == 4
    assert result.missing_steps is not None
    assert len(result.missing_steps) == 2
    assert "Post-maintenance vibration test logged" in result.missing_steps
    assert "Shaft alignment measurement" in result.missing_steps

    # Verify a ConflictFlag of type compliance_gap was created in DB
    db_result = await db_session.execute(select(ConflictFlag))
    flags = db_result.scalars().all()
    assert len(flags) == 1
    flag = flags[0]
    assert flag.flag_type == "compliance_gap"
    assert flag.resolved is False
    assert doc.id in flag.document_ids
    assert "Post-maintenance vibration test logged" in flag.description
