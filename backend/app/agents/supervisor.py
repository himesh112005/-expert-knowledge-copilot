"""
SupervisorAgent — LangGraph StateGraph orchestrating all agents.

Architecture:
    START
      └─► intent_classifier_node
            ├─ [lookup]     ─► query_lookup_node   ─► guardrail_node ─► END
            ├─ [rca]        ─► rca_agent_node       ─► guardrail_node ─► END
            ├─ [trend]      ─► not_implemented_node ─► guardrail_node ─► END
            └─ [compliance] ─► not_implemented_node ─► guardrail_node ─► END

Shared state (AgentState TypedDict):
    query            — original user question
    intent           — classified intent: lookup|rca|trend|compliance
    retrieved_chunks — [{text, filename, page}] used by GuardrailAgent
    draft_answer     — LLM output before guardrail
    sources          — [{filename, page, category}] for citation display
    guardrail_result — {verdicts: list, warning: str|None}
    final_answer     — answer after guardrail (may include ⚠️ banner)
    agent_trace      — ordered list of node names that fired
    confidence       — float 0–100 or None

Every node MUST append its name to agent_trace before returning.
ALL paths pass through guardrail_node — no path bypasses it.
"""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from langgraph.graph import END, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import TypedDict

from app.agents.checklist_generator_agent import checklist_generator_node
from app.agents.compliance_agent import compliance_agent_node
from app.agents.conflict_detector_agent import conflict_detector_node
from app.agents.guardrail_agent import guardrail_node
from app.agents.knowledge_graph_agent import knowledge_graph_node
from app.agents.rca_agent import rca_agent_node
from app.core.llm import call_groq

logger = logging.getLogger(__name__)

# ── Shared state definition ───────────────────────────────────────────────────


class AgentState(TypedDict, total=False):
    query: str
    intent: str
    retrieved_chunks: list
    draft_answer: str
    sources: list
    guardrail_result: Optional[dict]
    final_answer: str
    agent_trace: list
    agent_latencies: list
    confidence: Optional[float]

    db: Any
    checklist: Optional[list[str]]
    covered_steps: Optional[list[str]]
    missing_steps: Optional[list[str]]
    trend_direction: Optional[str]
    forecast_values: Optional[list[float]]


# ── Intent classification ─────────────────────────────────────────────────────

_INTENT_SYSTEM = """\
You are an intent classifier for an industrial maintenance AI system.
Classify the user's query into EXACTLY one of these five labels:

  lookup       — General knowledge retrieval, specification lookup, "how to" procedures,
                 part information, anything that is a direct factual question.
  rca          — Root-cause analysis, failure investigation, "why did X fail",
                 troubleshooting a specific incident or equipment problem.
  trend        — Time-series analysis, forecasting, historical failure trends,
                 predictive maintenance questions about patterns over time.
  compliance   — Regulatory compliance checks, SOP verification, audit questions,
                 whether a procedure meets a specific standard or regulation.
  relationship — Finding associations, connections, parts, or fixes related to components,
                 e.g. "what parts does X have", "what fixes are associated with Y",
                 or components associated with a failure.

Respond with ONLY the single label — no explanation, no punctuation, no other words."""

_VALID_INTENTS = {"lookup", "rca", "trend", "compliance", "relationship"}


def _classify_intent(query: str) -> str:
    """
    Call Groq with a strict classification prompt.
    Parses the response defensively: strips whitespace, lowercases, searches for valid labels,
    and falls back to 'lookup' or heuristic if not matched.
    """
    try:
        raw = call_groq(
            system_prompt=_INTENT_SYSTEM,
            user_message=f"Query: {query}",
            max_tokens=60,
            temperature=0.0,
        )
        cleaned = raw.strip().lower()
        # Direct word match
        first_word = cleaned.split()[0].strip(".,!?;:\"'`") if cleaned else "lookup"
        if first_word in _VALID_INTENTS:
            return first_word

        # Search for valid intents in full response
        for label in ["relationship", "compliance", "trend", "rca", "lookup"]:
            if re.search(rf"\b{label}\b", cleaned):
                return label

        logger.warning(
            "Intent classifier returned unknown label '%s' — falling back to 'lookup'",
            cleaned,
        )
        return "lookup"
    except Exception as exc:
        logger.error("Intent classification failed (%s) — using heuristic fallback", exc)
        q_lower = query.lower()
        if any(w in q_lower for w in ["trend", "forecast", "predict", "over the next"]):
            return "trend"
        if any(w in q_lower for w in ["root cause", "rca", "why did", "failure analysis"]):
            return "rca"
        if any(w in q_lower for w in ["compli", "sop", "missing step", "audit"]):
            return "compliance"
        if any(w in q_lower for w in ["relationship", "associated with", "pathway", "map out"]):
            return "relationship"
        return "lookup"


# ── Graph nodes ───────────────────────────────────────────────────────────────


async def intent_classifier_node(state: AgentState) -> dict:
    """Classify query intent and append self to trace."""
    trace = list(state.get("agent_trace", [])) + ["intent_classifier"]
    intent = _classify_intent(state["query"])
    logger.info("Intent classified as '%s' for query: %.80s…", intent, state["query"])
    return {"intent": intent, "agent_trace": trace}


async def query_lookup_node(state: AgentState) -> dict:
    """
    Route for 'lookup' intent.
    Calls QueryAgent.run_query() and formats its result into state fields.
    """
    from app.agents.query_agent import run_query  # local import to avoid circular

    trace = list(state.get("agent_trace", [])) + ["query_agent"]
    logger.info("QueryAgent executing for: %.80s…", state["query"])

    result = await run_query(state["query"])

    retrieved_chunks = result.retrieved_chunks

    return {
        "draft_answer": result.answer,
        "retrieved_chunks": retrieved_chunks,
        "sources": result.sources,
        "confidence": result.confidence_score,
        "agent_trace": trace,
    }


async def trend_agent_node(state: AgentState) -> dict:
    """Run Trend / Predictive Agent forecasting model."""
    from app.agents.trend_agent import run_trend_agent

    trace = list(state.get("agent_trace", [])) + ["trend_agent"]
    logger.info("TrendAgent executing for: %.80s…", state["query"])

    res = await run_trend_agent(state["query"])

    return {
        "draft_answer": res["answer"],
        "retrieved_chunks": [],
        "sources": res["sources"],
        "confidence": res["confidence"],
        "trend_direction": res.get("trend_direction"),
        "forecast_values": res.get("forecast_values"),
        "agent_trace": trace,
    }


async def not_implemented_node(state: AgentState) -> dict:
    """
    Placeholder for 'trend' and 'compliance' intents.

    Deliberately visible in the live demo — the limitation is surfaced
    to the user rather than silently returning empty content.
    """
    intent = state.get("intent", "unknown")
    node_name = f"not_implemented_{intent}"
    trace = list(state.get("agent_trace", [])) + [node_name]

    message = (
        f"⚠️ **{intent.capitalize()} Analysis** is designed and documented in this system "
        f"but has not been activated in the current release.\n\n"
        f"This capability will be implemented in Phase {'3' if intent == 'trend' else '4'}. "
        f"For now, please rephrase your question as a document lookup query if you need "
        f"immediate information about this topic."
    )

    logger.info("Not-implemented node fired for intent='%s'", intent)

    return {
        "draft_answer": message,
        "retrieved_chunks": [],  # no chunks → guardrail will pass-through
        "sources": [],
        "confidence": None,
        "agent_trace": trace,
    }


# ── Routing function ──────────────────────────────────────────────────────────


def _route_by_intent(state: AgentState) -> str:
    """
    Conditional edge: maps intent to the next node name.
    Unknown intents safely fall through to query_lookup.
    """
    intent = state.get("intent", "lookup")
    routing = {
        "lookup": "query_lookup",
        "rca": "rca_agent",
        "trend": "trend_agent",
        "compliance": "compliance_agent",
        "relationship": "knowledge_graph",
    }
    return routing.get(intent, "query_lookup")


# ── Graph construction ────────────────────────────────────────────────────────

SESSION_ERROR_COUNT = 0


def _wrap_with_structured_log(agent_name: str, node_fn):
    @functools.wraps(node_fn)
    async def wrapped(state: AgentState) -> dict:
        global SESSION_ERROR_COUNT
        start_t = time.perf_counter()
        try:
            res = await node_fn(state)
        except Exception:
            SESSION_ERROR_COUNT += 1
            raise

        latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
        query = state.get("query", "")
        query_id = hashlib.md5(query.encode("utf-8")).hexdigest()[:8]
        conf = res.get("confidence", state.get("confidence"))
        log_entry = {
            "agent_name": agent_name,
            "query_id": query_id,
            "latency_ms": latency_ms,
            "confidence": conf,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        try:
            sys.stdout.write(json.dumps(log_entry, ensure_ascii=True) + "\n")
            sys.stdout.flush()
        except Exception:
            pass
        latencies = list(state.get("agent_latencies", [])) + [
            {"agent": agent_name, "latency_ms": latency_ms}
        ]
        res["agent_latencies"] = latencies
        return res

    return wrapped


def _build_graph() -> StateGraph:
    workflow = StateGraph(AgentState)

    # Register nodes with structured JSON logging wrapper
    workflow.add_node(
        "intent_classifier",
        _wrap_with_structured_log("intent_classifier", intent_classifier_node),
    )
    workflow.add_node("query_lookup", _wrap_with_structured_log("query_lookup", query_lookup_node))
    workflow.add_node("rca_agent", _wrap_with_structured_log("rca_agent", rca_agent_node))
    workflow.add_node("trend_agent", _wrap_with_structured_log("trend_agent", trend_agent_node))
    workflow.add_node(
        "not_implemented",
        _wrap_with_structured_log("not_implemented", not_implemented_node),
    )
    workflow.add_node(
        "knowledge_graph",
        _wrap_with_structured_log("knowledge_graph", knowledge_graph_node),
    )
    workflow.add_node(
        "checklist_generator",
        _wrap_with_structured_log("checklist_generator", checklist_generator_node),
    )
    workflow.add_node(
        "compliance_agent",
        _wrap_with_structured_log("compliance_agent", compliance_agent_node),
    )
    workflow.add_node(
        "conflict_detector",
        _wrap_with_structured_log("conflict_detector", conflict_detector_node),
    )
    workflow.add_node("guardrail", _wrap_with_structured_log("guardrail", guardrail_node))

    # Entry point
    workflow.set_entry_point("intent_classifier")

    # Conditional routing from classifier
    workflow.add_conditional_edges(
        "intent_classifier",
        _route_by_intent,
        {
            "query_lookup": "query_lookup",
            "rca_agent": "rca_agent",
            "trend_agent": "trend_agent",
            "not_implemented": "not_implemented",
            "knowledge_graph": "knowledge_graph",
            "compliance_agent": "compliance_agent",
        },
    )

    # All paths converge at conflict_detector
    workflow.add_edge("query_lookup", "conflict_detector")
    workflow.add_edge("rca_agent", "checklist_generator")
    workflow.add_edge("checklist_generator", "conflict_detector")
    workflow.add_edge("trend_agent", "conflict_detector")
    workflow.add_edge("compliance_agent", "conflict_detector")
    workflow.add_edge("not_implemented", "conflict_detector")
    workflow.add_edge("knowledge_graph", "conflict_detector")

    # Conflict detector routes to guardrail
    workflow.add_edge("conflict_detector", "guardrail")

    # Guardrail always terminates
    workflow.add_edge("guardrail", END)

    return workflow.compile()


# Lazy-compiled singleton — avoids import-time graph construction
_graph = None


def _get_graph():
    global _graph
    if _graph is None:
        _graph = _build_graph()
    return _graph


# ── Public result dataclass ───────────────────────────────────────────────────


@dataclass
class SupervisorResult:
    final_answer: str
    sources: list = field(default_factory=list)
    confidence: Optional[float] = None
    agent_trace: list = field(default_factory=list)
    agent_latencies: list = field(default_factory=list)
    guardrail_verdict: Optional[list] = None
    guardrail_warning: Optional[str] = None
    intent: str = "lookup"
    checklist: Optional[list[str]] = None
    covered_steps: Optional[list[str]] = None
    missing_steps: Optional[list[str]] = None
    trend_direction: Optional[str] = None
    forecast_values: Optional[list] = None


# ── Public entry point ────────────────────────────────────────────────────────


async def run_supervisor(query: str, db: Optional[AsyncSession] = None) -> SupervisorResult:
    """
    Execute the full multi-agent pipeline for a user query.

    Args:
        query: Natural-language question from the chat UI.
        db:    Optional active DB session.

    Returns:
        SupervisorResult with final_answer, sources, confidence,
        agent_trace, guardrail_verdict, and guardrail_warning.
    """
    initial_state: AgentState = {
        "query": query,
        "intent": "",
        "retrieved_chunks": [],
        "draft_answer": "",
        "sources": [],
        "guardrail_result": None,
        "final_answer": "",
        "agent_trace": [],
        "agent_latencies": [],
        "confidence": None,
        "db": db,
    }

    graph = _get_graph()
    try:
        result_state: AgentState = await graph.ainvoke(initial_state)
    except Exception as exc:
        logger.exception("Supervisor graph execution failed: %s", exc)
        return SupervisorResult(
            final_answer=(
                "⚠️ An internal error occurred in the agent pipeline. "
                f"Please try again or contact support. (Error: {exc})"
            ),
            agent_trace=["supervisor_error"],
            agent_latencies=[{"agent": "supervisor_error", "latency_ms": 0.0}],
        )

    guardrail_result = result_state.get("guardrail_result") or {}

    return SupervisorResult(
        final_answer=result_state.get("final_answer", result_state.get("draft_answer", "")),
        sources=result_state.get("sources", []),
        confidence=result_state.get("confidence"),
        agent_trace=result_state.get("agent_trace", []),
        agent_latencies=result_state.get("agent_latencies", []),
        guardrail_verdict=guardrail_result.get("verdicts"),
        guardrail_warning=guardrail_result.get("warning"),
        intent=result_state.get("intent", "lookup"),
        checklist=result_state.get("checklist"),
        covered_steps=result_state.get("covered_steps"),
        missing_steps=result_state.get("missing_steps"),
        trend_direction=result_state.get("trend_direction"),
        forecast_values=result_state.get("forecast_values"),
    )


# ── LangGraph node shim (for direct graph wiring in tests) ───────────────────


def supervisor_node(state: dict) -> dict:
    """Legacy shim — prefer run_supervisor() for new code."""
    import asyncio

    result = asyncio.run(run_supervisor(state.get("query", "")))
    state["final_answer"] = result.final_answer
    state["agent_trace"] = result.agent_trace
    state["agent_latencies"] = result.agent_latencies
    state["confidence_score"] = result.confidence
    return state
