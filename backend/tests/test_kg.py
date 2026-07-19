import json
import os
from unittest.mock import patch

import pytest

from app.agents.knowledge_graph_agent import (
    _get_graph_path,
    load_graph,
    update_knowledge_graph_from_chunks,
)
from app.agents.supervisor import run_supervisor


@pytest.mark.asyncio
async def test_knowledge_graph_agent_integration(db_session):
    """
    Ingest a chunk mentioning 'GT-4500 turbine' and 'bearing failure',
    ask 'what failures are associated with the GT-4500', and assert
    the response surfaces the bearing failure from the graph.
    """
    category = "specs"
    chunk_text = "The GT-4500 turbine has been experiencing critical bearing failure."

    # Cleanup any pre-existing test graph
    graph_path = _get_graph_path(category)
    if os.path.exists(graph_path):
        os.remove(graph_path)

    # ── 1. Update/populate knowledge graph ──────────────────────────────────
    update_knowledge_graph_from_chunks([chunk_text], category=category)

    # Assert that graph was populated correctly
    G = load_graph(category)
    assert G.has_node("gt-4500")
    bearing_node = next(node for node in G.nodes if "bearing failure" in node)
    assert G.has_edge("gt-4500", bearing_node)

    # ── 2. Mock Groq responses ──────────────────────────────────────────────
    mock_answer = "Based on the knowledge graph, the failures associated with the GT-4500 turbine is bearing failure."

    guardrail_json = json.dumps(
        {
            "verdicts": [
                {
                    "sentence": mock_answer,
                    "verdict": "SUPPORTED",
                    "reason": "Supported by knowledge graph sources.",
                }
            ]
        }
    )

    def mock_call_groq(system_prompt, user_message, **kwargs):
        if "intent classifier" in system_prompt.lower():
            return "relationship"
        if "fact-checking" in system_prompt or "supported" in system_prompt.lower():
            return guardrail_json
        # Otherwise relationship query answer
        return mock_answer

    # ── 3. Execute supervisor query ──────────────────────────────────────────
    with (
        patch("app.agents.supervisor.call_groq", side_effect=mock_call_groq),
        patch("app.core.llm.call_groq", side_effect=mock_call_groq),
        patch("app.agents.guardrail_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.knowledge_graph_agent.call_groq", side_effect=mock_call_groq),
    ):

        result = await run_supervisor(
            "What failures are associated with the GT-4500?", db=db_session
        )

    # ── 4. Assertions ───────────────────────────────────────────────────────
    # Assert final answer matches mocked output
    assert "bearing failure" in result.final_answer
    assert "GT-4500" in result.final_answer

    # Assert agent trace includes knowledge_graph_agent
    assert "knowledge_graph_agent" in result.agent_trace

    # Assert confidence is 100.0 because it successfully traversed the graph
    assert result.confidence == 100.0

    # Cleanup graph
    if os.path.exists(graph_path):
        os.remove(graph_path)
