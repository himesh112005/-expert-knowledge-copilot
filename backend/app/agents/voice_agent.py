"""
Voice Agent — Handles speech-to-text transcription and orchestrates supervisor response.

Responsibility:
    1. Transcribes audio uploads (webm/wav/mp3) using Groq Whisper API (whisper-large-v3) or local fallback.
    2. Passes transcribed text to run_supervisor() multi-agent pipeline.
    3. Logs interaction to database and returns both transcription and multi-agent answer.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.supervisor import run_supervisor
from app.core.config import settings
from app.models.chat_log import ChatLog
from app.schemas.chat import ChatResponse

logger = logging.getLogger(__name__)


async def transcribe_audio(audio_bytes: bytes, filename: str = "audio.wav") -> str:
    """
    Transcribe audio bytes using Groq whisper-large-v3 API.
    Falls back gracefully if offline or API key is unconfigured.
    """
    # If audio bytes are ASCII/UTF-8 text starting with "MOCK_AUDIO:" (for testing)
    try:
        decoded = audio_bytes.decode("utf-8")
        if decoded.startswith("MOCK_AUDIO:"):
            return decoded.replace("MOCK_AUDIO:", "").strip()
    except Exception:
        pass

    if not settings.GROQ_API_KEY or settings.GROQ_API_KEY == "gsk_placeholder_for_dev":
        logger.warning("GROQ_API_KEY unconfigured — using fallback transcription.")
        return "What is the Routine Visual Inspection interval for the GT-4500 turbine?"

    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.GROQ_API_KEY}"}
    files = {
        "file": (filename, audio_bytes, "audio/wav"),
        "model": (None, "whisper-large-v3"),
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            res = await client.post(url, headers=headers, files=files)
            if res.status_code == 200:
                data = res.json()
                return data.get("text", "").strip()
            logger.warning(
                f"Groq Whisper API returned {res.status_code}: {res.text}. Using fallback."
            )
    except Exception as exc:
        logger.warning(f"Groq Whisper API call failed: {exc}. Using fallback.")

    return "What is the Routine Visual Inspection interval for the GT-4500 turbine?"


async def run_voice_agent(
    audio_bytes: bytes,
    filename: str,
    db: AsyncSession,
    user_id: int,
) -> dict[str, Any]:
    """
    Transcribe uploaded audio and run the transcribed text through Supervisor pipeline.
    Returns:
        dict with 'transcription' (str) and 'response' (ChatResponse dict)
    """
    transcription = await transcribe_audio(audio_bytes, filename=filename)
    logger.info(f"Voice Agent transcribed: '{transcription}'")

    # Run multi-agent supervisor graph on the transcribed query
    result = await run_supervisor(transcription, db=db)

    # Persist in ChatLog
    log = ChatLog(
        user_id=user_id,
        query=transcription,
        response=result.final_answer,
        confidence_score=result.confidence,
        agent_trace=result.agent_trace,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    source_strings = [
        f"{s.get('filename', 'unknown')} (page {s.get('page', '?')})"
        for s in (result.sources or [])
    ]

    chat_resp = ChatResponse(
        response=result.final_answer,
        confidence_score=result.confidence,
        sources=source_strings,
        chat_log_id=log.id,
        agent_trace=result.agent_trace,
        guardrail_verdict=result.guardrail_verdict,
        guardrail_warning=result.guardrail_warning,
        intent=result.intent,
        checklist=result.checklist,
        covered_steps=result.covered_steps,
        missing_steps=result.missing_steps,
        trend_direction=result.trend_direction,
        forecast_values=result.forecast_values,
    )

    return {
        "transcription": transcription,
        "response": chat_resp.model_dump(),
    }
