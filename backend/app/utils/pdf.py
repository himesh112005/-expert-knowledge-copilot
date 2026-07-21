"""
PDF helper utility using ReportLab to render professional Executive Weekly Reports.
"""

from io import BytesIO
from datetime import datetime
from typing import Any
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_report_pdf(
    title: str, summary_text: str, metrics: dict[str, Any], created_at: datetime
) -> bytes:
    """
    Synthesize and render the report summary and operational metrics into a clean,
    well-styled PDF document (`%PDF-1...`).
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=54,
        leftMargin=54,
        topMargin=54,
        bottomMargin=54,
    )

    styles = getSampleStyleSheet()

    # Custom styling definitions
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0F172A"),  # Slate 900
        spaceAfter=12,
    )

    subtitle_style = ParagraphStyle(
        "DocSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),  # Slate 600
        spaceAfter=20,
    )

    h2_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1E3A8A"),  # Navy/Blue 900
        spaceBefore=14,
        spaceAfter=8,
        keepWithNext=True,
    )

    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        leading=14.5,
        textColor=colors.HexColor("#334155"),  # Slate 700
        spaceAfter=8,
    )

    table_text_style = ParagraphStyle(
        "TableText",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#1E293B"),
    )

    table_header_style = ParagraphStyle(
        "TableHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=13,
        textColor=colors.white,
    )

    story = []

    # Title & Timestamp
    story.append(Paragraph(title, title_style))
    created_str = (
        created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
        if hasattr(created_at, "strftime")
        else str(created_at)
    )
    story.append(Paragraph(f"Generated At: {created_str}", subtitle_style))

    # Key Operational Metrics Section
    story.append(Paragraph("Key Operational Metrics", h2_style))

    metrics_data = [
        [
            Paragraph("Metric Description", table_header_style),
            Paragraph("Value", table_header_style),
        ],
        [
            Paragraph("Total Copilot Queries Processed", table_text_style),
            Paragraph(str(metrics.get("total_queries", 0)), table_text_style),
        ],
        [
            Paragraph("Average Answer Confidence Score", table_text_style),
            Paragraph(f"{metrics.get('avg_confidence', 100.0)}%", table_text_style),
        ],
        [
            Paragraph("Low Confidence Queries (<50%)", table_text_style),
            Paragraph(str(metrics.get("low_confidence_count", 0)), table_text_style),
        ],
        [
            Paragraph("Total Flags Raised", table_text_style),
            Paragraph(str(metrics.get("total_flags", 0)), table_text_style),
        ],
        [
            Paragraph("&nbsp;&nbsp;&bull; Source Contradictions (Conflicts)", table_text_style),
            Paragraph(str(metrics.get("conflict_count", 0)), table_text_style),
        ],
        [
            Paragraph("&nbsp;&nbsp;&bull; Safety/Compliance Gaps", table_text_style),
            Paragraph(str(metrics.get("compliance_gap_count", 0)), table_text_style),
        ],
    ]

    t = Table(metrics_data, colWidths=[330, 174])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (1, 0), colors.HexColor("#1E3A8A")),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.HexColor("#F8FAFC"), colors.HexColor("#F1F5F9")],
                ),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
                ("TOPPADDING", (0, 1), (-1, -1), 5),
            ]
        )
    )
    story.append(t)
    story.append(Spacer(1, 14))

    # Executive Summary & Recommendations Section
    story.append(Paragraph("Executive Summary & Details", h2_style))

    # Parse and structure paragraphs safely
    paragraphs = summary_text.split("\n")
    for p in paragraphs:
        p = p.strip()
        if not p:
            continue

        lower_p = p.lower()
        is_header = False
        if (
            lower_p.startswith("1.")
            or lower_p.startswith("2.")
            or lower_p.startswith("3.")
            or lower_p.startswith("4.")
            or lower_p.startswith("executive summary")
            or lower_p.startswith("recurring technical")
            or lower_p.startswith("flagged safety")
            or lower_p.startswith("recommendations for")
            or (p.endswith(":") and len(p) < 65)
        ):
            is_header = True

        if is_header:
            story.append(Spacer(1, 8))
            story.append(Paragraph(p, h2_style))
        else:
            if p.startswith("-") or p.startswith("*"):
                p_text = p[1:].strip()
                story.append(Paragraph(f"&bull; {p_text}", body_style))
            else:
                story.append(Paragraph(p, body_style))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
