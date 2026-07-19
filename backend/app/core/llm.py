"""
Shared Groq LLM call utility used by all agents.

Provides a single retrying synchronous call function so retry logic
is not duplicated across supervisor, guardrail, and rca agents.
"""

from __future__ import annotations

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings

logger = logging.getLogger(__name__)


# ── Retrying Groq call ────────────────────────────────────────────────────────


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def call_groq(
    system_prompt: str,
    user_message: str,
    max_tokens: int = 1500,
    temperature: float = 0.1,
) -> str:
    """
    Synchronous Groq API call with up to 3 retries and exponential backoff.
    Returns the raw content string from the model.

    Raises RuntimeError if GROQ_API_KEY is not set.
    """
    if not settings.GROQ_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY is not set. "
            "Add it to your .env file — free key at https://console.groq.com"
        )

    llm = ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model_name=settings.GROQ_MODEL,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=30,
    )
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_message),
    ]
    response = llm.invoke(messages)
    return str(response.content)


# ── JSON extraction helper ────────────────────────────────────────────────────


def parse_json_from_llm(text: str) -> dict:
    """
    Defensively parse JSON from an LLM response.

    Handles:
    - Bare JSON object
    - JSON wrapped in ```json ... ``` markdown fences
    - JSON embedded somewhere in a longer text
    """
    text = text.strip()

    # Strip markdown code fences
    if text.startswith("```"):
        lines = text.splitlines()
        # Remove opening ``` or ```json line and closing ``` line
        inner = []
        for line in lines[1:]:
            if line.strip() == "```":
                break
            inner.append(line)
        text = "\n".join(inner).strip()

    # Try direct parse first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try to find a JSON object anywhere in the text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    # Last resort: return empty structure
    logger.warning("Failed to parse JSON from LLM response: %.200s", text)
    return {}
