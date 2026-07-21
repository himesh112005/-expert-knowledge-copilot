"""
ComplianceAgent — Cross-checks procedures against regulatory safety checklists.

Responsibility:
    Given a query classified as "compliance" intent:
      1. Calls QueryAgent (run_query) to retrieve relevant document chunks.
      2. Loads the safety required_steps for the matched category from compliance_checklist_turbine.json.
      3. Calls Groq to compare the procedure chunks against the required safety steps.
      4. If any safety step is missing, creates a ConflictFlag record with flag_type="compliance_gap".
      5. Returns final answer + covered_steps + missing_steps + retrieved_chunks for Guardrail validation.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.query_agent import run_query
from app.core.llm import call_groq, parse_json_from_llm
from app.models.conflict_flag import ConflictFlag

logger = logging.getLogger(__name__)

# ── Prompts ───────────────────────────────────────────────────────────────────

_COMPLIANCE_SYSTEM = """\
You are an expert safety and regulatory compliance auditor for industrial maintenance.
Compare the provided maintenance procedure (reconstructed from retrieved document chunks) against the list of Required Safety/Regulatory Steps.

Identify:
1. Which required steps ARE covered by the procedure.
2. Which required steps ARE MISSING (partially covered is STILL MISSING).

Return ONLY a valid JSON object with this exact format:
{
  "covered_steps": ["step A", "step B"],
  "missing_steps": ["step C", "step D"],
  "summary": "<natural-language summary explaining the compliance status, specifically highlighting what is missing and why it is critical>"
}
Do not return any extra markdown formatting or text outside the JSON block."""

_COMPLIANCE_USER_TEMPLATE = """\
REQUIRED SAFETY STEPS:
{required_steps}

PROCEDURE EXCERPTS:
{procedure_text}

Analyze and identify covered vs missing steps in JSON."""


# ── Load Checklist Seed Data ──────────────────────────────────────────────────


def _load_checklist(category: str) -> list[str]:
    """Load required steps for the given category from seed JSON."""
    file_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "data",
        "compliance_checklist_turbine.json",
    )
    if not os.path.exists(file_path):
        logger.warning("ComplianceAgent: seed checklist file not found at %s", file_path)
        return []

    try:
        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)
            for item in data:
                if item.get("category") == category:
                    return item.get("required_steps", [])
    except Exception as exc:
        logger.error("ComplianceAgent: failed to read checklist JSON (%s)", exc)

    return []


# ── Core Compliance Agent logic ────────────────────────────────────────────────


async def run_compliance_check(
    query: str,
    db: Optional[AsyncSession] = None,
) -> dict[str, Any]:
    """
    Execute the compliance verification flow.
    Retrieves relevant chunks, compares them with category required steps,
    and logs compliance gaps.
    """
    # 1. Retrieve relevant procedure chunks
    query_result = await run_query(query)
    chunks = query_result.retrieved_chunks or []

    if not chunks:
        return {
            "answer": "No documents found to perform compliance verification on.",
            "covered_steps": [],
            "missing_steps": [],
            "retrieved_chunks": [],
            "sources": [],
            "confidence": None,
        }

    # 2. Extract category (default to specs if not clear)
    category = "specs"
    for c in chunks:
        if c.get("category"):
            category = c["category"]
            break

    # 3. Load required steps
    required_steps = _load_checklist(category)
    if not required_steps:
        # Default fallback checklist if category has nothing
        required_steps = _load_checklist("specs") or []

    # 4. Format chunks text for Groq prompt
    procedure_text = "\n\n".join(
        [f"File: {c.get('filename')} (Page {c.get('page')})\n{c.get('text')}" for c in chunks]
    )

    required_steps_str = "\n".join([f"- {step}" for step in required_steps])

    user_msg = _COMPLIANCE_USER_TEMPLATE.format(
        required_steps=required_steps_str, procedure_text=procedure_text
    )

    covered_steps = []
    missing_steps = []
    summary = "Unable to parse compliance audit results."

    # 5. Call Groq for compliance gap analysis
    try:
        raw_response = call_groq(_COMPLIANCE_SYSTEM, user_msg, max_tokens=1000, temperature=0.0)
        parsed = parse_json_from_llm(raw_response)
        covered_steps = [str(s) for s in parsed.get("covered_steps", [])]
        missing_steps = [str(s) for s in parsed.get("missing_steps", [])]
        summary = parsed.get("summary", "")
    except Exception as exc:
        logger.error("ComplianceAgent: Groq call or parse failed (%s)", exc)
        summary = f"Error during safety auditing analysis: {exc}"

    # 6. If compliance gaps exist, persist a ConflictFlag entry with type "compliance_gap"
    if missing_steps and db is not None:
        try:
            doc_ids = list({int(c["doc_id"]) for c in chunks if c.get("doc_id") is not None})
            desc = f"Compliance Gap: Missing safety/regulatory steps in procedure: {', '.join(missing_steps)}. Details: {summary}"
            flag = ConflictFlag(
                document_ids=doc_ids,
                flag_type="compliance_gap",
                description=desc,
                resolved=False,
            )
            db.add(flag)
            await db.commit()
            logger.info(
                "ComplianceAgent: logged compliance gap flag for document IDs %s",
                doc_ids,
            )
        except Exception as exc:
            logger.error("ComplianceAgent: failed to save ConflictFlag to DB (%s)", exc)

    return {
        "answer": summary,
        "covered_steps": covered_steps,
        "missing_steps": missing_steps,
        "retrieved_chunks": chunks,
        "sources": query_result.sources,
        "confidence": query_result.confidence_score,
    }


# ── LangGraph node shim ───────────────────────────────────────────────────────


async def compliance_agent_node(state: dict) -> dict:
    """
    LangGraph node: runs compliance check and populates shared agent state.
    """
    trace = list(state.get("agent_trace", [])) + ["compliance_agent"]
    logger.info("ComplianceAgent executing...")

    result = await run_compliance_check(query=state.get("query", ""), db=state.get("db"))

    return {
        "draft_answer": result["answer"],
        "retrieved_chunks": result["retrieved_chunks"],
        "sources": result["sources"],
        "confidence": result["confidence"],
        "covered_steps": result["covered_steps"],
        "missing_steps": result["missing_steps"],
        "agent_trace": trace,
    }
