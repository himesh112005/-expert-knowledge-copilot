import json
from unittest.mock import patch

import chromadb
import pytest

from app.agents.supervisor import run_supervisor


@pytest.mark.asyncio
async def test_checklist_generator_integration(db_session):
    """
    Run an RCA query against seeded chunks, assert the response
    includes a non-empty checklist field with at least 3 items.
    """
    # ── 1. Mock ChromaDB with RAG context ──────────────────────────────────
    client = chromadb.EphemeralClient()

    class FakeChromaEmbeddingFunction(chromadb.EmbeddingFunction):
        def name(self):
            return "fake_chroma_ef"

        def __call__(self, input):
            return [[0.0] * 384 for _ in input]

    collection = client.get_or_create_collection(
        "cat_general", embedding_function=FakeChromaEmbeddingFunction()
    )
    collection.add(
        ids=["doc1_p1_c0"],
        documents=[
            "RCA: GT-4500 rotor unbalance. Cause: debris build-up. Fix: Clean rotor blades."
        ],
        metadatas=[
            {
                "doc_id": 999,
                "filename": "rca_guide.txt",
                "page": 1,
                "category": "general",
            }
        ],
    )

    # ── 2. Mock Groq responses ──────────────────────────────────────────────
    rca_narrative = (
        "## Symptom\nGT-4500 rotor unbalance.\n"
        "## Likely Cause(s)\nDebris build-up on the blades.\n"
        "## Supporting Evidence\nVibration readings.\n"
        "## Recommended Fix\nClean rotor blades and verify balance."
    )

    checklist_json = json.dumps(
        [
            "Inspect rotor blades for debris build-up",
            "Wash blades using approved detergent solution",
            "Perform post-cleaning balance check",
        ]
    )

    guardrail_json = json.dumps(
        {
            "verdicts": [
                {
                    "sentence": "Clean rotor blades and verify balance.",
                    "verdict": "SUPPORTED",
                    "reason": "Directly mentioned in context.",
                }
            ]
        }
    )

    def mock_call_groq(system_prompt, user_message, **kwargs):
        if "intent classifier" in system_prompt.lower():
            return "rca"
        if (
            "conduct-rca" in system_prompt
            or "conduct a formal root-cause" in system_prompt.lower()
            or "conducting a formal" in system_prompt.lower()
        ):
            return rca_narrative
        if "checklist" in system_prompt.lower() or "maintenance planner" in system_prompt.lower():
            return checklist_json
        if "fact-checking" in system_prompt or "supported" in system_prompt.lower():
            return guardrail_json
        # Fallback
        return rca_narrative

    # ── 3. Execute supervisor query ──────────────────────────────────────────
    from app.agents.ingest_agent import get_embedding_model

    model = get_embedding_model()

    with (
        patch("app.agents.supervisor.call_groq", side_effect=mock_call_groq),
        patch("app.core.llm.call_groq", side_effect=mock_call_groq),
        patch("app.agents.rca_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.guardrail_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.checklist_generator_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.query_agent._get_chroma_client", return_value=client),
        patch("app.agents.query_agent._get_embedding_model", return_value=model),
    ):

        result = await run_supervisor("Explain the GT-4500 rotor unbalance", db=db_session)

    # ── 4. Assertions ───────────────────────────────────────────────────────
    assert result.intent == "rca"
    assert "checklist_generator" in result.agent_trace
    assert result.checklist is not None
    assert len(result.checklist) >= 3
    assert "Inspect rotor blades for debris build-up" in result.checklist
