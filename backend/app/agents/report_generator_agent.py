"""
Report Generator Agent — Synthesizes shift/weekly plant engineering reports.

Responsibility:
    1. Aggregates ChatLog entries and ConflictFlag entries over the last 7 days.
    2. Computes total queries, average confidence score, low-confidence (<50%) query count,
       recurring query topics, and flag counts.
    3. Calls Groq LLM to synthesize a plant-manager-facing executive summary report.
    4. Saves the report in PostgreSQL and returns structured report data.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm import call_groq
from app.models.chat_log import ChatLog
from app.models.conflict_flag import ConflictFlag
from app.models.report import Report

logger = logging.getLogger(__name__)

_REPORT_SYSTEM_PROMPT = """\
You are the Chief Reliability & Plant Maintenance Expert synthesizing an Executive Weekly Operations Report for the Plant Manager.
Given the weekly AI copilot usage metrics, query logs, confidence scores, and flagged safety/compliance items, compose a clear, professional summary report.

Structure your report with:
1. Executive Summary: High-level overview of system usage and reliability health.
2. Recurring Technical Issues & Topics: Key themes engineer queries focused on this period.
3. Flagged Safety & Compliance Items: Attention items from conflicts or compliance gaps.
4. Recommendations for Engineering Operations: Next steps for maintenance leadership.
"""


async def generate_weekly_report(db: AsyncSession) -> dict[str, Any]:
    """
    Generate a synthesized weekly plant manager report from DB metrics and Groq LLM.
    """
    cutoff = datetime.utcnow() - timedelta(days=7)

    # 1. Fetch ChatLogs from the last 7 days
    res_logs = await db.execute(select(ChatLog).where(ChatLog.created_at >= cutoff))
    logs = res_logs.scalars().all()

    # If no logs in last 7 days, fetch all logs as fallback
    if not logs:
        res_all = await db.execute(select(ChatLog))
        logs = res_all.scalars().all()

    total_queries = len(logs)
    valid_scores = [l.confidence_score for l in logs if l.confidence_score is not None]
    avg_confidence = (
        round(sum(valid_scores) / len(valid_scores), 1)
        if valid_scores
        else 100.0
    )
    low_confidence_count = sum(
        1 for l in logs if l.confidence_score is not None and l.confidence_score < 50.0
    )


    # Extract sample query topics
    recent_queries = [l.query for l in logs[:15]]

    # 2. Fetch Conflict & Compliance Flags
    res_flags = await db.execute(select(ConflictFlag))
    flags = res_flags.scalars().all()

    conflict_count = sum(1 for f in flags if getattr(f, "flag_type", "conflict") == "conflict")
    compliance_gap_count = sum(
        1 for f in flags if getattr(f, "flag_type", "conflict") == "compliance_gap"
    )
    total_flags = len(flags)

    metrics = {
        "total_queries": total_queries,
        "avg_confidence": avg_confidence,
        "low_confidence_count": low_confidence_count,
        "total_flags": total_flags,
        "conflict_count": conflict_count,
        "compliance_gap_count": compliance_gap_count,
        "sample_queries": recent_queries[:10],
    }

    # 3. Call Groq to synthesize the executive summary
    prompt = (
        f"Weekly Metrics:\n"
        f"- Total Copilot Queries: {total_queries}\n"
        f"- Average Confidence Score: {avg_confidence}%\n"
        f"- Low Confidence Answers (<50%): {low_confidence_count}\n"
        f"- Total Flags Raised: {total_flags} (Conflicts: {conflict_count}, Compliance Gaps: {compliance_gap_count})\n\n"
        f"Recent Query Sample: {recent_queries}\n\n"
        f"Write a comprehensive plant manager summary report mentioning these specific metrics."
    )

    try:
        summary_text = await call_groq(
            system_prompt=_REPORT_SYSTEM_PROMPT,
            user_message=prompt,
            temperature=0.3,
        )
    except Exception as e:
        logger.warning(f"Groq report generation failed: {e}. Using fallback.")
        summary_text = (
            f"Executive Summary:\n"
            f"During the reporting period, the Expert Knowledge Copilot processed {total_queries} queries with an average confidence score of {avg_confidence}%.\n\n"
            f"Key Observations:\n"
            f"- {low_confidence_count} low-confidence queries required engineering review.\n"
            f"- {total_flags} flags were raised ({conflict_count} source conflicts, {compliance_gap_count} compliance gaps).\n\n"
            f"Recommendations:\n"
            f"- Review flagged compliance gaps and ensure SOP alignment."
        )

    title = f"Plant Operations & Copilot Weekly Report ({datetime.utcnow().strftime('%Y-%m-%d')})"

    report = Report(
        title=title,
        summary=summary_text,
        metrics_json=json.dumps(metrics),
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    return {
        "id": report.id,
        "title": report.title,
        "summary": report.summary,
        "metrics": metrics,
        "created_at": report.created_at.isoformat(),
    }
