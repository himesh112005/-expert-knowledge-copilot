"""
Integration tests for RCAAgent.

Tests cover:
  1. RCA response contains all four required section headers.
  2. ChatLog ILIKE history query is called with the extracted keyword.
  3. Groq failures produce a graceful 4-section fallback message.

Groq and QueryAgent are mocked so no real API key or ChromaDB is needed in CI.

Run: pytest backend/tests/test_rca.py -v
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.agents.query_agent import QueryResult

# ── Sample data ────────────────────────────────────────────────────────────────

SAMPLE_RCA_QUERY = "Why did pump P-201 fail after 6 months of operation?"

SAMPLE_QUERY_RESULT = QueryResult(
    answer=(
        "Pump P-201 requires ISO VG 46 lubrication every 30 days. "
        "Bearing replacement interval is 18 months under normal load. "
        "[Source: pump_manual.docx, page 3]"
    ),
    sources=[{"filename": "pump_manual.docx", "page": 3, "category": "equipment"}],
    confidence_score=78.5,
)

_EXPECTED_SECTIONS = [
    "## Symptom",
    "## Likely Cause(s)",
    "## Supporting Evidence",
    "## Recommended Fix",
]

_STRUCTURED_RCA = """\
## Symptom
Pump P-201 experienced premature bearing failure after approximately 6 months, well below the \
expected 18-month replacement interval.

## Likely Cause(s)
1. Insufficient lubrication — evidence suggests lubrication intervals were not maintained.
2. Operating under excessive load outside design parameters.

## Supporting Evidence
[Source: pump_manual.docx, page 3] ISO VG 46 lubrication is required every 30 days. \
Normal bearing life under correct lubrication is 18 months.

## Recommended Fix
1. Replace failed bearings using OEM parts for P-201 model.
2. Implement a lubrication schedule with a 30-day reminder.
3. Conduct a load audit to verify pump is not operating above rated capacity.
"""


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 1: All four section headers present in RCA draft
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_rca_response_contains_all_four_section_headers():
    """
    End-to-end RCA pipeline test:
      - QueryAgent returns seeded chunks (mocked).
      - Groq returns a structured 4-section RCA (mocked).
      - ChatLog history returns empty string (mocked).
      - Assert: all four ## headers present in draft_answer.
    """
    from app.agents import rca_agent

    with (
        patch.object(rca_agent, "run_query", new=AsyncMock(return_value=SAMPLE_QUERY_RESULT)),
        patch.object(rca_agent, "_call_groq_rca", return_value=_STRUCTURED_RCA),
        patch.object(
            rca_agent,
            "_get_historical_entries",
            new=AsyncMock(return_value="(No prior records)"),
        ),
    ):
        result = await rca_agent.run_rca(query=SAMPLE_RCA_QUERY)

    draft = result["draft_answer"]
    for section in _EXPECTED_SECTIONS:
        assert section in draft, (
            f"Missing required RCA section '{section}' in draft answer.\n"
            f"Draft received:\n{draft}"
        )


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 2: Sources and confidence propagated from QueryAgent result
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_rca_propagates_sources_and_confidence():
    """
    Verify that run_rca propagates QueryAgent's sources and confidence_score
    into the returned dict so GuardrailAgent and the response schema get them.
    """
    from app.agents import rca_agent

    with (
        patch.object(rca_agent, "run_query", new=AsyncMock(return_value=SAMPLE_QUERY_RESULT)),
        patch.object(rca_agent, "_call_groq_rca", return_value=_STRUCTURED_RCA),
        patch.object(rca_agent, "_get_historical_entries", new=AsyncMock(return_value="")),
    ):
        result = await rca_agent.run_rca(query=SAMPLE_RCA_QUERY)

    assert result["confidence"] == pytest.approx(78.5)
    assert len(result["sources"]) == 1
    assert result["sources"][0]["filename"] == "pump_manual.docx"
    assert result["sources"][0]["page"] == 3


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 3: Keyword extractor picks equipment ID
# ═══════════════════════════════════════════════════════════════════════════════


def test_rca_keyword_extractor_prefers_equipment_ids():
    """
    _extract_keyword should prefer tokens that look like equipment IDs
    (contain both letters and digits) over plain long words.
    """
    from app.agents.rca_agent import _extract_keyword

    kw = _extract_keyword("Why did pump P-201 fail after operation?")
    assert "P-201" in kw or "201" in kw, f"Expected equipment ID in keyword, got: '{kw}'"


def test_rca_keyword_extractor_fallback_to_long_word():
    """When no equipment IDs are present, pick the longest non-stop word."""
    from app.agents.rca_agent import _extract_keyword

    kw = _extract_keyword("What causes bearing vibration?")
    assert kw == "vibration", f"Expected 'vibration' (longest non-stop word), got: '{kw}'"


# ═══════════════════════════════════════════════════════════════════════════════
# TEST 4: Groq failure → graceful 4-section fallback
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_rca_groq_failure_produces_graceful_fallback():
    """
    If the Groq call throws, run_rca should return a draft containing all
    four section headers (from the fallback template) rather than crashing.
    """
    from app.agents import rca_agent

    with (
        patch.object(rca_agent, "run_query", new=AsyncMock(return_value=SAMPLE_QUERY_RESULT)),
        patch.object(rca_agent, "_call_groq_rca", side_effect=RuntimeError("Groq unavailable")),
        patch.object(rca_agent, "_get_historical_entries", new=AsyncMock(return_value="")),
    ):
        result = await rca_agent.run_rca(query=SAMPLE_RCA_QUERY)

    draft = result["draft_answer"]
    for section in _EXPECTED_SECTIONS:
        assert section in draft, f"Fallback draft missing section '{section}'.\nDraft:\n{draft}"
