from unittest.mock import patch
import pytest

from app.agents.supervisor import run_supervisor
from app.agents.trend_agent import run_trend_agent


@pytest.mark.asyncio
async def test_trend_agent_direct():
    """Verify run_trend_agent analyzes the synthetic failure history CSV."""
    with patch("app.agents.trend_agent.call_groq", return_value="Bearing failure trend is increasing."):
        res = await run_trend_agent("What is the failure trend for bearing wear on GT-4500?")

    assert res["confidence"] > 0
    assert res["trend_direction"] == "increasing"
    assert len(res["forecast_values"]) == 4
    assert res["forecast_values"][0] > 0
    assert "bearing" in res["answer"].lower() or "increasing" in res["answer"].lower()


@pytest.mark.asyncio
async def test_trend_agent_via_supervisor():
    """Verify supervisor routes trend intent queries through trend_agent node."""
    def mock_call_groq(system_prompt, user_message, **kwargs):
        if "intent classifier" in system_prompt.lower():
            return "trend"
        return "Bearing failure trend is increasing."

    with (
        patch("app.agents.supervisor.call_groq", side_effect=mock_call_groq),
        patch("app.core.llm.call_groq", side_effect=mock_call_groq),
        patch("app.agents.trend_agent.call_groq", side_effect=mock_call_groq),
        patch("app.agents.guardrail_agent.call_groq", side_effect=mock_call_groq),
    ):
        res = await run_supervisor(
            "Forecast the failure trend for GT-4500 bearings over the next month."
        )

    assert "trend_agent" in res.agent_trace
    assert res.trend_direction == "increasing"
    assert res.forecast_values is not None
    assert len(res.forecast_values) == 4
