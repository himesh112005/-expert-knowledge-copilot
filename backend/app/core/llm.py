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


def _invoke_with_fallback(system_prompt: str, user_message: str, max_tokens: int, temperature: float) -> str:
    candidate_models = [
        settings.GROQ_MODEL,
        "qwen/qwen3.8-27b",
        "groq/compound-mini",
        "qwen/qwen3.6-27b",
        "openai/gpt-oss-120b",
    ]
    # Remove duplicates while preserving order
    seen = set()
    models = [m for m in candidate_models if m and not (m in seen or seen.add(m))]

    last_error = None
    for model in models:
        try:
            llm = ChatGroq(
                api_key=settings.GROQ_API_KEY,
                model_name=model,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=15,
                max_retries=1,
            )
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_message),
            ]
            response = llm.invoke(messages)
            content = str(response.content).strip()
            if not content:
                logger.warning("Groq model '%s' returned empty content. Trying next candidate...", model)
                continue
            return content
        except Exception as e:
            last_error = e
            logger.warning("Groq model '%s' failed: %s. Trying next candidate...", model, e)
            continue
    raise last_error or RuntimeError("All Groq candidate models failed.")


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=1, max=3),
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

    return _invoke_with_fallback(system_prompt, user_message, max_tokens, temperature)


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
