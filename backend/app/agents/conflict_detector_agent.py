"""
ConflictDetectorAgent — Specification contradiction detection node.

Responsibility:
    Runs automatically when Query Agent's retrieval returns chunks from 2+ different source documents.
    Groups retrieved chunks by source document and makes a Groq call asking if they contradict.
    If a conflict is found, creates a ConflictFlag record in PostgreSQL and appends a warning to the response.
"""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.llm import call_groq, parse_json_from_llm
from app.models.conflict_flag import ConflictFlag

logger = logging.getLogger(__name__)

# ── Prompts ───────────────────────────────────────────────────────────────────

_CONFLICT_SYSTEM = """\
You are an expert fact-checking assistant for industrial maintenance.
Your job is to identify if the provided excerpts from different documents contain any contradicting facts, specs, numbers, or instructions about the same subject.

Compare the excerpts carefully:
- Look for differing torque values, pressures, temperatures, parts, lubrication schedules, or procedural steps for the same component.
- Do NOT flag simple differences of topic (e.g. one document discusses lubrication while another discusses vibration) as conflicts. They must be contradictory claims about the same subject.

Return ONLY a valid JSON object in this exact format:
{
  "conflict_detected": true,
  "description": "<detailed description of the conflict, quoting which sources disagree and what they say>"
}
If no conflict or contradiction is found, return:
{
  "conflict_detected": false,
  "description": ""
}"""

_CONFLICT_USER_TEMPLATE = """\
EXCERPTS TO COMPARE:
{excerpts}

Check if these excerpts contain contradicting facts, specs, numbers, or instructions about the same subject."""


# ── Context formatter ─────────────────────────────────────────────────────────


def _format_chunks_by_source(chunks: list[dict]) -> str:
    """Group chunks by filename and format them for comparison."""
    grouped: dict[str, list[str]] = {}
    for c in chunks:
        fn = c.get("filename", "unknown")
        pg = c.get("page", "?")
        text = c.get("text", "").strip()
        if text:
            grouped.setdefault(fn, []).append(f"(Page {pg}): {text}")

    parts = []
    for fn, lines in grouped.items():
        doc_content = "\n".join(lines)
        parts.append(f"DOCUMENT: {fn}\n{doc_content}")
    return "\n\n=========================================\n\n".join(parts)


# ── Core contradiction logic ──────────────────────────────────────────────────


async def run_conflict_detector(
    retrieved_chunks: list[dict],
    draft_answer: str,
    db: Optional[AsyncSession] = None,
) -> dict:
    """
    Run the contradiction check if chunks from 2+ different files are present.

    Args:
        retrieved_chunks: Chunks retrieved by QueryAgent.
        draft_answer:     The current draft answer.
        db:               Optional active DB session. If None, a new one is opened.

    Returns:
        {
            "draft_answer": str,  # prepended with warning if conflict found
            "conflict_found": bool,
            "conflict_description": str | None,
        }
    """
    # ── Verify if we have chunks from 2+ distinct source documents ───────────
    if not retrieved_chunks:
        return {
            "draft_answer": draft_answer,
            "conflict_found": False,
            "conflict_description": None,
        }

    filenames = {c.get("filename") for c in retrieved_chunks if c.get("filename")}
    if len(filenames) < 2:
        logger.debug(
            "ConflictDetector: only %d source files retrieved — skipping check.",
            len(filenames),
        )
        return {
            "draft_answer": draft_answer,
            "conflict_found": False,
            "conflict_description": None,
        }

    # Format chunks grouped by source
    excerpts_str = _format_chunks_by_source(retrieved_chunks)
    user_msg = _CONFLICT_USER_TEMPLATE.format(excerpts=excerpts_str)

    try:
        raw_response = call_groq(_CONFLICT_SYSTEM, user_msg, max_tokens=1000, temperature=0.0)
        parsed = parse_json_from_llm(raw_response)
        conflict_detected = parsed.get("conflict_detected", False)
        description = parsed.get("description", "")
    except Exception as exc:
        logger.warning("ConflictDetector: LLM call or parse failed (%s) — skipping.", exc)
        return {
            "draft_answer": draft_answer,
            "conflict_found": False,
            "conflict_description": None,
        }

    if not conflict_detected or not description.strip():
        return {
            "draft_answer": draft_answer,
            "conflict_found": False,
            "conflict_description": None,
        }

    logger.info("ConflictDetector: contradiction detected: %s", description)

    # Extract all unique doc_ids involved in the conflict
    doc_ids = list({int(c["doc_id"]) for c in retrieved_chunks if c.get("doc_id") is not None})

    # Create ConflictFlag row in DB
    try:
        flag = ConflictFlag(
            document_ids=doc_ids,
            description=description,
            resolved=False,
        )
        if db is not None:
            db.add(flag)
            await db.commit()
        else:
            async with AsyncSessionLocal() as session:
                session.add(flag)
                await session.commit()
    except Exception as exc:
        logger.error("ConflictDetector: failed to save ConflictFlag to DB (%s)", exc)

    # Prepend warning banner to draft answer
    warning_banner = (
        "⚠️ **Conflict Warning**: Excerpts from different sources conflict on this topic:\n"
        f"{description}\n\n"
    )
    final_answer = warning_banner + draft_answer

    return {
        "draft_answer": final_answer,
        "conflict_found": True,
        "conflict_description": description,
    }


# ── LangGraph node shim ───────────────────────────────────────────────────────


async def conflict_detector_node(state: dict) -> dict:
    """
    LangGraph node: runs run_conflict_detector and updates draft_answer.
    Appends 'conflict_detector' to agent_trace.
    """
    trace = list(state.get("agent_trace", [])) + ["conflict_detector"]

    result = await run_conflict_detector(
        retrieved_chunks=state.get("retrieved_chunks", []),
        draft_answer=state.get("draft_answer", ""),
        db=state.get("db"),
    )

    return {
        "draft_answer": result["draft_answer"],
        "agent_trace": trace,
    }
