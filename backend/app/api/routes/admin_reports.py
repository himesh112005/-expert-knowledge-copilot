"""
Admin routes for Report Generator Agent.
"""

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.report_generator_agent import generate_weekly_report
from app.api.routes.admin import require_admin_or_manager
from app.core.database import get_db
from app.models.report import Report
from app.models.user import User
from app.utils.pdf import generate_report_pdf

router = APIRouter(prefix="/admin/reports", tags=["Admin Reports"])


@router.post("/generate")
async def create_report(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_or_manager),
) -> dict[str, Any]:
    """Generate a fresh weekly plant operations summary report."""
    return await generate_weekly_report(db)


@router.get("")
async def list_reports(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_or_manager),
) -> list[dict[str, Any]]:
    """List all generated reports."""
    result = await db.execute(select(Report).order_by(Report.created_at.desc()))
    reports = result.scalars().all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "summary": r.summary,
            "metrics": json.loads(r.metrics_json) if r.metrics_json else {},
            "created_at": r.created_at.isoformat(),
        }
        for r in reports
    ]


@router.get("/{report_id}/download")
async def download_report(
    report_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin_or_manager),
):
    """Download a clean, professionally styled PDF version of the report."""
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalars().first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    metrics = json.loads(report.metrics_json) if report.metrics_json else {}
    pdf_bytes = generate_report_pdf(
        title=report.title,
        summary_text=report.summary,
        metrics=metrics,
        created_at=report.created_at,
    )

    date_str = (
        report.created_at.strftime("%Y-%m-%d")
        if hasattr(report.created_at, "strftime")
        else str(report.id)
    )
    filename = f"report_{date_str}_{report.id}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
