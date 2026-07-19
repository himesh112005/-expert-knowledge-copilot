"""
ChecklistGeneratorAgent — Generates actionable maintenance checklists from RCA reports.

Responsibility:
    Runs automatically right after RCA Agent produces a root-cause narrative.
    Derives 5-8 concrete, actionable checklist items from the Recommended Fix and Likely Cause sections.
    Returns the checklist as a JSON list of strings.
"""

from __future__ import annotations

import logging

from app.core.llm import call_groq, parse_json_from_llm

logger = logging.getLogger(__name__)

# ── Prompts ───────────────────────────────────────────────────────────────────

_CHECKLIST_SYSTEM = """\
You are an expert maintenance planner.
Given a Root-Cause Analysis (RCA) report, generate a next-inspection checklist.
Create exactly 5 to 8 concrete, highly actionable checklist items based on the "Recommended Fix" and "Likely Cause(s)" sections.

Each checklist item must be:
- A short, clear, imperative sentence (e.g., "Inspect bearing housing for wear at 500-hour interval").
- Specific to the parts, measurements, or procedures described in the RCA.

Return ONLY a valid JSON array of strings. Do not include markdown formatting or extra text outside the JSON block.
Example output:
[
  "Inspect bearing housing for wear at 500-hour interval",
  "Measure shaft runout before final assembly",
  "Clean detergent nozzles using fresh water flush"
]"""

_CHECKLIST_USER_TEMPLATE = """\
ROOT-CAUSE ANALYSIS REPORT:
{rca_report}

Generate the 5-8 item next-inspection checklist as a JSON array of strings."""


# ── Core checklist generation ─────────────────────────────────────────────────


async def run_checklist_generator(rca_report: str) -> list[str]:
    """
    Generate checklist items from an RCA report text.
    """
    if not rca_report.strip():
        return []

    user_msg = _CHECKLIST_USER_TEMPLATE.format(rca_report=rca_report)

    try:
        raw_response = call_groq(_CHECKLIST_SYSTEM, user_msg, max_tokens=800, temperature=0.0)
        parsed = parse_json_from_llm(raw_response)
        if isinstance(parsed, list):
            # Ensure all items are strings
            return [str(item) for item in parsed if item]
        elif isinstance(parsed, dict) and "checklist" in parsed:
            # Handle dictionary wrapped formats
            val = parsed["checklist"]
            if isinstance(val, list):
                return [str(item) for item in val if item]
    except Exception as exc:
        logger.warning("ChecklistGenerator: LLM call or parse failed (%s)", exc)

    return []


# ── LangGraph node shim ───────────────────────────────────────────────────────


async def checklist_generator_node(state: dict) -> dict:
    """
    LangGraph node: runs only if intent is 'rca'.
    Appends 'checklist_generator' to agent_trace and populates the checklist state.
    """
    trace = list(state.get("agent_trace", []))
    intent = state.get("intent", "")

    if intent != "rca":
        return {}

    trace = trace + ["checklist_generator"]
    logger.info("ChecklistGeneratorAgent executing...")

    checklist = await run_checklist_generator(state.get("draft_answer", ""))

    return {
        "checklist": checklist,
        "agent_trace": trace,
    }
