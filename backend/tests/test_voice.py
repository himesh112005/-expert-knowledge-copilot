"""
Integration tests for Voice Agent & /api/voice/transcribe endpoint.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_voice_transcribe_endpoint(
    client: AsyncClient,
    auth_headers: dict[str, str],
):
    """
    POST /api/voice/transcribe with mock audio bytes should return
    both transcription string and supervisor multi-agent ChatResponse.
    """
    mock_audio = (
        b"MOCK_AUDIO:What is the Routine Visual Inspection interval for the GT-4500 turbine?"
    )
    files = {
        "file": ("voice_query.wav", mock_audio, "audio/wav"),
    }

    res = await client.post(
        "/api/voice/transcribe",
        headers=auth_headers,
        files=files,
    )
    assert res.status_code == 200, res.text
    data = res.json()

    assert "transcription" in data
    assert "response" in data

    assert (
        data["transcription"]
        == "What is the Routine Visual Inspection interval for the GT-4500 turbine?"
    )

    chat_resp = data["response"]
    assert "response" in chat_resp
    assert "agent_trace" in chat_resp
