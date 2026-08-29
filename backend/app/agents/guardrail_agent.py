"""
GuardrailAgent — Claim verification gate before every answer reaches the user.

Responsibility:
    Every answer produced by any agent (QueryAgent, RCAAgent, or placeholders) MUST
    pass through the GuardrailAgent before being returned to the user.

Pipeline:
    1. If no retrieved_chunks are provided (e.g., "not implemented" messages),
       pass through without a Groq call — canned system messages are trusted.
    2. Split the draft answer into individual sentences.
    3. Make a single Groq call asking it to classify each sentence as:
         SUPPORTED        — directly present or clearly implied by source context.
         UNSUPPORTED      — not found in source context or contradicts it.
         PARTIALLY_SUPPORTED — partly supported; additional unsourced claims present.
    4. Adjust confidence and banner:
         Any UNSUPPORTED  → prepend ⚠️ warning banner, drop confidence by 30 pts.
         Any PARTIALLY_SUPPORTED → drop confidence by 15 pts (no banner).
    5. Return: final_answer (with optional banner), verdicts list,
       adjusted confidence, warning string (None if no issues).

Design notes:
    - Groq is called once regardless of how many claims are in the answer.
    - JSON parsing is defensive; on parse failure the draft answer is returned
      unchanged (conservative pass-through, logged as a warning).
    - This module exposes run_guardrail() for direct testing and a
      guardrail_node() shim for the LangGraph graph.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.core.llm import call_groq, parse_json_from_llm

logger = logging.getLogger(__name__)

# ── Prompts ───────────────────────────────────────────────────────────────────

_GUARDRAIL_SYSTEM = """\
You are a rigorous fact-checking agent for an industrial maintenance AI system.
Your job is to verify whether each sentence in a draft answer is supported by the
provided source context.

For EACH sentence in the draft answer, classify it as one of:
  SUPPORTED            — The claim is directly stated or clearly implied by the source context.
  UNSUPPORTED          — The claim is absent from or contradicted by the source context.
  PARTIALLY_SUPPORTED  — The claim is partly in the source but contains additional unsourced assertions.

Return ONLY a valid JSON object in exactly this format — no other text:
{
  "verdicts": [
    {
      "sentence": "<exact sentence text>",
      "verdict": "<SUPPORTED|UNSUPPORTED|PARTIALLY_SUPPORTED>",
      "reason": "<one-sentence explanation>"
    }
  ]
}"""

_GUARDRAIL_USER_TEMPLATE = """\
SOURCE CONTEXT (ground truth — only information here may be cited as fact):
{context}

DRAFT ANSWER TO VERIFY:
{draft_answer}"""

_WARNING_BANNER = (
    "⚠️ **Verification Notice**: One or more claims in this answer could not be fully "
    "verified against the source documents. Please cross-check before acting on this information.\n\n"
)

# ── Context formatter ─────────────────────────────────────────────────────────


def _format_chunks_for_guardrail(chunks: list[dict]) -> str:
    """Convert retrieved_chunks list into a compact context string."""
    if not chunks:
        return "(no source context provided)"
    parts = []
    for i, c in enumerate(chunks, start=1):
        text = c.get("text", "")
        src = f"{c.get('filename', 'unknown')}, page {c.get('page', '?')}"
        parts.append(f"[{i}] [{src}]\n{text}")
    return "\n\n".join(parts)


# ── Core guardrail logic ──────────────────────────────────────────────────────


async def run_guardrail(
    draft_answer: str,
    retrieved_chunks: list[dict],
    confidence: Optional[float],
    *,
    # Injected in tests to skip real Groq call
    _groq_callable=None,
) -> dict:
    """
    Run the guardrail verification pipeline.

    Args:
        draft_answer:     The LLM-generated answer to verify.
        retrieved_chunks: Source chunks used to generate the answer.
                          Empty list = pass-through (no verification performed).
        confidence:       Current confidence score (0–100 or None).
        _groq_callable:   Optional override for the Groq call (used in tests).

    Returns:
        {
            "final_answer":  str,
            "verdicts":      list[dict],   # per-sentence verdicts
            "confidence":    float | None,
            "warning":       str | None,   # warning banner text or None
        }
    """
    # ── Pass-through: no source context to verify against ────────────────────
    if not retrieved_chunks or not draft_answer.strip():
        logger.debug("Guardrail: no chunks to verify against — passing through.")
        return {
            "final_answer": draft_answer,
            "verdicts": [],
            "confidence": confidence,
            "warning": None,
        }

    context = _format_chunks_for_guardrail(retrieved_chunks)
    user_msg = _GUARDRAIL_USER_TEMPLATE.format(
        context=context,
        draft_answer=draft_answer,
    )

    # ── Call Groq (or override in tests) ─────────────────────────────────────
    groq_fn = _groq_callable or (lambda u: call_groq(_GUARDRAIL_SYSTEM, u, max_tokens=1000))
    try:
        raw_response = groq_fn(user_msg)
        parsed = parse_json_from_llm(raw_response)
        verdicts: list[dict] = parsed.get("verdicts", [])
    except Exception as exc:
        logger.warning("Guardrail: failed to parse Groq response (%s) — passing through.", exc)
        return {
            "final_answer": draft_answer,
            "verdicts": [],
            "confidence": confidence,
            "warning": None,
        }

    # ── Evaluate verdicts ─────────────────────────────────────────────────────
    has_unsupported = any(v.get("verdict") == "UNSUPPORTED" for v in verdicts)
    has_partial = any(v.get("verdict") == "PARTIALLY_SUPPORTED" for v in verdicts)

    adjusted_confidence = confidence
    warning: Optional[str] = None
    final_answer = draft_answer

    if has_unsupported:
        warning = _WARNING_BANNER
        final_answer = _WARNING_BANNER + draft_answer
        if adjusted_confidence is not None:
            adjusted_confidence = max(0.0, adjusted_confidence - 30.0)

    elif has_partial:
        if adjusted_confidence is not None:
            adjusted_confidence = max(0.0, adjusted_confidence - 15.0)

    logger.info(
        "Guardrail verdict: unsupported=%s partial=%s confidence=%s→%s",
        has_unsupported,
        has_partial,
        confidence,
        adjusted_confidence,
    )

    return {
        "final_answer": final_answer,
        "verdicts": verdicts,
        "confidence": (round(adjusted_confidence, 1) if adjusted_confidence is not None else None),
        "warning": warning,
    }


# ── LangGraph node shim ───────────────────────────────────────────────────────


async def guardrail_node(state: dict) -> dict:
    """
    LangGraph node: runs run_guardrail() and merges results back into state.
    Appends 'guardrail' to agent_trace.
    """
    trace = list(state.get("agent_trace", [])) + ["guardrail"]

    result = await run_guardrail(
        draft_answer=state.get("draft_answer", ""),
        retrieved_chunks=state.get("retrieved_chunks", []),
        confidence=state.get("confidence"),
    )

    return {
        "final_answer": result["final_answer"],
        "guardrail_result": {
            "verdicts": result["verdicts"],
            "warning": result["warning"],
        },
        "confidence": result["confidence"],
        "agent_trace": trace,
    }
