"""
RCAAgent — Root-Cause Analysis narrative builder.

Responsibility:
    Given a query classified as "rca" intent:
      1. Calls QueryAgent (run_query) to retrieve relevant document chunks.
      2. Queries PostgreSQL ChatLog for recent prior exchanges mentioning the
         same equipment/failure keyword (simple ILIKE on the longest significant
         word in the query — KnowledgeGraphAgent will do deeper NER in Phase 4).
      3. Constructs a structured RCA prompt using the 4-section framework and
         calls Groq to generate the narrative.
      4. Returns draft_answer + retrieved_chunks so the Supervisor can pass
         everything through GuardrailAgent before releasing to the user.

RCA output sections (REQUIRED in every response):
    ## Symptom
    ## Likely Cause(s)
    ## Supporting Evidence
    ## Recommended Fix

Design notes:
    - Does NOT call GuardrailAgent internally — Supervisor does that.
    - run_rca() is importable for direct integration tests (no LangGraph needed).
    - _call_groq_rca is a thin wrapper so tests can patch it cleanly.
    - ChatLog history is best-effort (empty list if DB is unreachable).
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.query_agent import QueryResult, run_query
from app.core.database import AsyncSessionLocal
from app.core.llm import call_groq

logger = logging.getLogger(__name__)

# ── Prompts ───────────────────────────────────────────────────────────────────

_RCA_SYSTEM = """\
You are a senior industrial maintenance engineer conducting a formal Root-Cause Analysis (RCA).
Based ONLY on the provided document context and historical maintenance records, produce a
structured RCA report using EXACTLY these four section headers in this order:

## Symptom
Describe the observed failure, anomaly, or reported problem.

## Likely Cause(s)
List probable root causes in order of likelihood. Be specific and cite evidence.

## Supporting Evidence
For each cause listed, cite the supporting source using [Source: <filename>, page <N>].
If no direct source is available for a claim, explicitly state "No direct source found."

## Recommended Fix
Provide numbered, actionable corrective steps. Include part numbers, torque specs, or
procedure references where available in the source documents.

IMPORTANT: Do not add any section headers beyond the four specified above.
Do not invent information not present in the provided context."""

_RCA_USER_TEMPLATE = """\
DOCUMENT CONTEXT (retrieved maintenance manuals, SOPs, specs):
{context}

HISTORICAL MAINTENANCE RECORDS (prior chat logs mentioning this equipment/failure):
{history}

INCIDENT QUERY / FAILURE DESCRIPTION:
{query}"""

# ── Keyword extractor ─────────────────────────────────────────────────────────

_STOP_WORDS = frozenset(
    {
        "what",
        "why",
        "when",
        "how",
        "does",
        "did",
        "the",
        "and",
        "for",
        "this",
        "that",
        "with",
        "from",
        "have",
        "been",
        "could",
        "would",
        "should",
        "fail",
        "failed",
        "failure",
        "issue",
        "problem",
        "error",
        "there",
        "cause",
        "reason",
        "about",
        "help",
        "need",
        "want",
    }
)


def _extract_keyword(query: str) -> str:
    """
    Extract the most likely equipment/component keyword from a query.
    Strategy: pick the longest word > 3 chars that is not a stop word.
    Falls back to the whole query if nothing qualifies.
    """
    words = re.findall(r"[a-zA-Z0-9_\-]+", query)
    candidates = [w for w in words if len(w) > 3 and w.lower() not in _STOP_WORDS]
    if not candidates:
        return query[:50]
    # Prefer words that look like equipment IDs (e.g., "P-201", "V-101")
    equipment_ids = [w for w in candidates if re.search(r"\d", w)]
    if equipment_ids:
        return equipment_ids[0]
    # Otherwise pick longest
    return max(candidates, key=len)


# ── Historical ChatLog query ──────────────────────────────────────────────────


async def _get_historical_entries(db: AsyncSession, query: str, limit: int = 3) -> str:
    """
    Query the ChatLog table for prior Q&A entries mentioning the same keyword.
    Returns a formatted string (or an empty-history notice).
    """
    keyword = _extract_keyword(query)
    try:
        from app.models.chat_log import ChatLog  # avoid circular import at module level

        result = await db.execute(
            select(ChatLog)
            .where(
                or_(
                    ChatLog.query.ilike(f"%{keyword}%"),
                    ChatLog.response.ilike(f"%{keyword}%"),
                )
            )
            .order_by(ChatLog.created_at.desc())
            .limit(limit)
        )
        logs = result.scalars().all()
        if not logs:
            return f"(No prior maintenance records found mentioning '{keyword}')"

        entries = []
        for log in logs:
            entries.append(
                f"[Prior query] {log.query}\n"
                f"[Prior answer excerpt] {(log.response or '')[:300]}…"
            )
        return "\n\n".join(entries)

    except Exception as exc:
        logger.warning("RCA: ChatLog history query failed: %s", exc)
        return "(Historical records unavailable)"


# ── Groq wrapper (patchable in tests) ────────────────────────────────────────


def _call_groq_rca(context: str, history: str, query: str) -> str:
    """Thin wrapper around call_groq for clean test patching."""
    user_msg = _RCA_USER_TEMPLATE.format(context=context, history=history, query=query)
    return call_groq(_RCA_SYSTEM, user_msg, max_tokens=2000, temperature=0.15)


# ── Context formatter ─────────────────────────────────────────────────────────


def _format_query_result_context(result: QueryResult) -> str:
    """Format QueryResult into a numbered context string for the RCA prompt."""
    if not result.sources:
        return "(No document context retrieved)"
    # The raw context was already built inside run_query — we reconstruct it
    # from the sources list for the RCA prompt header.
    header = f"Retrieved from {len(result.sources)} source(s): "
    header += ", ".join(f"{s.get('filename','?')} p.{s.get('page','?')}" for s in result.sources)
    return f"{header}\n\n{result.answer}"


# ── Core RCA logic (async, testable without Celery/LangGraph) ─────────────────


async def run_rca(
    query: str,
    chroma_client=None,
    model=None,
    db: Optional[AsyncSession] = None,
) -> dict:
    """
    Execute the full RCA pipeline for a query classified as 'rca'.

    Args:
        query:        The user's failure/incident description.
        chroma_client: Override ChromaDB client (for tests).
        model:        Override embedding model (for tests).
        db:           Async session for ChatLog history. If None, a new
                      session is opened from AsyncSessionLocal.

    Returns:
        {
            "draft_answer":      str,   — structured RCA text (4 sections)
            "retrieved_chunks":  list[dict],
            "sources":           list[dict],
            "confidence":        float | None,
        }
    """
    # 1. Retrieve relevant document context via QueryAgent
    logger.info("RCA: retrieving context for query: %.80s…", query)
    query_result: QueryResult = await run_query(
        query=query,
        chroma_client=chroma_client,
        model=model,
    )

    context = _format_query_result_context(query_result)

    # 2. Retrieve historical ChatLog entries
    if db is not None:
        history = await _get_historical_entries(db, query)
    else:
        async with AsyncSessionLocal() as session:
            history = await _get_historical_entries(session, query)

    # 3. Call Groq to generate structured RCA narrative
    logger.info("RCA: calling Groq for structured narrative…")
    try:
        draft_answer = _call_groq_rca(context=context, history=history, query=query)
    except Exception as exc:
        logger.error("RCA: Groq call failed: %s", exc)
        draft_answer = (
            "## Symptom\nUnable to generate RCA — LLM call failed.\n\n"
            "## Likely Cause(s)\nPlease check GROQ_API_KEY and retry.\n\n"
            "## Supporting Evidence\nN/A\n\n"
            "## Recommended Fix\nCheck API configuration and retry."
        )

    retrieved_chunks = query_result.retrieved_chunks

    return {
        "draft_answer": draft_answer,
        "retrieved_chunks": retrieved_chunks,
        "sources": query_result.sources,
        "confidence": query_result.confidence_score,
    }


# ── LangGraph node shim ───────────────────────────────────────────────────────


async def rca_agent_node(state: dict) -> dict:
    """
    LangGraph node: runs run_rca() and merges results back into state.
    Appends 'rca_agent' to agent_trace.
    """
    trace = list(state.get("agent_trace", [])) + ["rca_agent"]

    result = await run_rca(query=state.get("query", ""))

    return {
        "draft_answer": result["draft_answer"],
        "retrieved_chunks": result["retrieved_chunks"],
        "sources": result["sources"],
        "confidence": result["confidence"],
        "agent_trace": trace,
    }
