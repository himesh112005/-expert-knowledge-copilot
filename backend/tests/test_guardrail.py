"""
Integration tests for GuardrailAgent.

Tests cover:
  1. Fabricated claim in draft → UNSUPPORTED verdict, confidence -30, ⚠️ banner.
  2. Partially supported claim → PARTIALLY_SUPPORTED verdict, confidence -15, no banner.
  3. All supported claims → confidence unchanged, no banner, no warning.
  4. Empty chunks → pass-through (no Groq call, no verdict changes).

Groq is mocked so no real API key is needed in CI.

Run: pytest backend/tests/test_guardrail.py -v
"""

from __future__ import annotations

import json

import pytest

from app.agents.guardrail_agent import run_guardrail

# ── Sample data ────────────────────────────────────────────────────────────────

REAL_CHUNK = {
    "text": "Valve V-101 operates at a maximum pressure of 150 PSI on the high-pressure steam line.",
    "filename": "valve_manual.pdf",
    "page": 1,
}

SUPPORTED_SENTENCE = "Valve V-101 operates at 150 PSI."
UNSUPPORTED_SENTENCE = "Valve V-101 was installed in 1987 by XYZ Corp."  # NOT in chunks
PARTIAL_SENTENCE = (
    "Valve V-101 operates at 150 PSI and uses ceramic bearings."  # partially supported
)


# ── Helper: build mock Groq callable ──────────────────────────────────────────


def _make_groq_mock(verdicts: list[dict]) -> callable:
    """Return a sync callable that returns a JSON string with the given verdicts."""
    payload = json.dumps({"verdicts": verdicts})
    return lambda user_msg: payload  # noqa: ARG001


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 1: Fabricated claim → UNSUPPORTED, confidence drops 30, banner shown
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_guardrail_flags_unsupported_claim_and_reduces_confidence():
    """
    Feed the guardrail a draft answer containing a completely fabricated sentence
    (not present in retrieved_chunks). Assert:
      - At least one verdict has UNSUPPORTED.
      - Warning banner is set.
      - Confidence is reduced by 30 points.
      - The banner text is prepended to final_answer.
    """
    draft = f"{SUPPORTED_SENTENCE} {UNSUPPORTED_SENTENCE}"
    chunks = [REAL_CHUNK]
    initial_confidence = 80.0

    mock_groq = _make_groq_mock(
        [
            {
                "sentence": SUPPORTED_SENTENCE,
                "verdict": "SUPPORTED",
                "reason": "Directly stated in chunk",
            },
            {
                "sentence": UNSUPPORTED_SENTENCE,
                "verdict": "UNSUPPORTED",
                "reason": "Not found in source context",
            },
        ]
    )

    result = await run_guardrail(
        draft_answer=draft,
        retrieved_chunks=chunks,
        confidence=initial_confidence,
        _groq_callable=mock_groq,
    )

    # ── Assert: UNSUPPORTED verdict present ────────────────────────────────
    verdicts = result["verdicts"]
    assert any(
        v["verdict"] == "UNSUPPORTED" for v in verdicts
    ), f"Expected an UNSUPPORTED verdict, got: {verdicts}"

    # ── Assert: confidence dropped by 30 ──────────────────────────────────
    assert result["confidence"] == pytest.approx(
        50.0
    ), f"Expected confidence 50.0 (80 - 30), got: {result['confidence']}"

    # ── Assert: warning banner set and prepended to final_answer ──────────
    assert result["warning"] is not None, "Warning should be set for UNSUPPORTED claims"
    assert result["final_answer"].startswith(
        "⚠️"
    ), f"Final answer should start with the warning banner, got: {result['final_answer'][:80]}"


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 2: Partially supported claim → confidence drops 15, no banner
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_guardrail_partially_supported_drops_confidence_without_banner():
    """
    Draft answer contains a sentence that is only partially supported.
    Assert:
      - PARTIALLY_SUPPORTED verdict returned.
      - Confidence drops by 15 (not 30).
      - Warning is None (no banner for partial).
      - final_answer does NOT start with the warning banner.
    """
    draft = PARTIAL_SENTENCE
    initial_confidence = 70.0

    mock_groq = _make_groq_mock(
        [
            {
                "sentence": PARTIAL_SENTENCE,
                "verdict": "PARTIALLY_SUPPORTED",
                "reason": "Pressure is in source but ceramic bearings not mentioned",
            },
        ]
    )

    result = await run_guardrail(
        draft_answer=draft,
        retrieved_chunks=[REAL_CHUNK],
        confidence=initial_confidence,
        _groq_callable=mock_groq,
    )

    # Confidence drops by 15
    assert result["confidence"] == pytest.approx(
        55.0
    ), f"Expected 55.0 (70 - 15), got: {result['confidence']}"
    # No warning banner
    assert result["warning"] is None, "No banner expected for PARTIALLY_SUPPORTED only"
    assert not result["final_answer"].startswith(
        "⚠️"
    ), "Final answer should not have banner for partial-only verdict"


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 3: All claims supported → confidence unchanged, no banner
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_guardrail_all_supported_leaves_confidence_unchanged():
    """When all verdicts are SUPPORTED, confidence and answer are unchanged."""
    initial_confidence = 92.0
    mock_groq = _make_groq_mock(
        [
            {
                "sentence": SUPPORTED_SENTENCE,
                "verdict": "SUPPORTED",
                "reason": "Directly stated",
            },
        ]
    )

    result = await run_guardrail(
        draft_answer=SUPPORTED_SENTENCE,
        retrieved_chunks=[REAL_CHUNK],
        confidence=initial_confidence,
        _groq_callable=mock_groq,
    )

    assert result["confidence"] == pytest.approx(92.0)
    assert result["warning"] is None
    assert result["final_answer"] == SUPPORTED_SENTENCE


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 4: No chunks → pass-through, no Groq call
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_guardrail_passthrough_when_no_chunks():
    """
    When retrieved_chunks is empty (e.g. 'not implemented' messages),
    the guardrail should return the draft unchanged without calling Groq.
    """
    draft = "This capability is not yet implemented."
    call_count = 0

    def counting_mock(user_msg: str) -> str:
        nonlocal call_count
        call_count += 1
        return json.dumps({"verdicts": []})

    result = await run_guardrail(
        draft_answer=draft,
        retrieved_chunks=[],  # ← empty
        confidence=None,
        _groq_callable=counting_mock,
    )

    assert call_count == 0, "Groq should NOT be called when chunks are empty"
    assert result["final_answer"] == draft
    assert result["verdicts"] == []
    assert result["warning"] is None


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 5: Groq returns invalid JSON → graceful pass-through
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_guardrail_handles_invalid_groq_json_gracefully():
    """If Groq returns garbage, guardrail should pass through the draft unchanged."""
    bad_groq = lambda _: "This is not valid JSON at all"  # noqa: E731

    result = await run_guardrail(
        draft_answer=SUPPORTED_SENTENCE,
        retrieved_chunks=[REAL_CHUNK],
        confidence=75.0,
        _groq_callable=bad_groq,
    )

    # Should still return a valid result (pass-through)
    assert result["final_answer"] == SUPPORTED_SENTENCE
    assert result["confidence"] == 75.0
    assert result["verdicts"] == []
    assert result["warning"] is None


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 6: End-to-end Guardrail/Supervisor fact-checking regression test
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_guardrail_regression_end_to_end(db_session):
    """
    Ingest a short doc with one clear fact, ask about that fact,
    assert confidence_score > 70 and no guardrail warning banner appears.
    """
    import os
    import tempfile
    from unittest.mock import patch

    import chromadb
    from docx import Document as DocxDocument

    from app.agents.ingest_agent import get_embedding_model, run_ingest
    from app.agents.supervisor import run_supervisor
    from app.models.document import Document

    client = chromadb.EphemeralClient()
    model = get_embedding_model()
    tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
    tmp.close()

    try:
        doc = DocxDocument()
        doc.add_paragraph("The maximum operating pressure of valve V-101 is 150 PSI.")
        doc.save(tmp.name)

        d = Document(filename="t.docx", status="pending", category="valves", file_path=tmp.name)
        db_session.add(d)
        await db_session.commit()
        await db_session.refresh(d)

        await run_ingest(d.id, db_session, client, model)

        # Mock the Groq call in QueryAgent to return the fact
        mock_answer = (
            "The maximum operating pressure of valve V-101 is 150 PSI [Source: t.docx, page 1]."
        )

        # Mock the Groq call in GuardrailAgent to return SUPPORTED verdict
        mock_guardrail_json = json.dumps(
            {
                "verdicts": [
                    {
                        "sentence": "The maximum operating pressure of valve V-101 is 150 PSI [Source: t.docx, page 1].",
                        "verdict": "SUPPORTED",
                        "reason": "Directly stated in the source text.",
                    }
                ]
            }
        )

        # We will patch call_groq to return the query answer or the guardrail verdict depending on the system prompt
        def mock_call_groq(system_prompt, user_message, **kwargs):
            if (
                "fact-checking" in system_prompt
                or "verdict" in system_prompt.lower()
                or "supported" in system_prompt.lower()
            ):
                return mock_guardrail_json
            return mock_answer

        with (
            patch("app.agents.supervisor.call_groq", side_effect=mock_call_groq),
            patch("app.agents.query_agent._call_groq_with_retry", return_value=mock_answer),
            patch("app.agents.guardrail_agent.call_groq", side_effect=mock_call_groq),
            patch("app.agents.query_agent._get_chroma_client", return_value=client),
            patch("app.agents.query_agent._get_embedding_model", return_value=model),
        ):

            result = await run_supervisor("What is the maximum operating pressure of valve V-101?")

        assert result.confidence is not None
        assert result.confidence > 70.0
        assert result.guardrail_warning is None
        assert "Verification Notice" not in result.final_answer
        assert "150 PSI" in result.final_answer

    finally:
        os.remove(tmp.name)
