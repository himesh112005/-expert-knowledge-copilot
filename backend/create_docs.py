import os
import docx
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

os.makedirs("/app/sample_docs", exist_ok=True)

# 1. Create valve_maintenance.docx
doc = docx.Document()
doc.add_heading("VALVE MAINTENANCE SPECIFICATIONS AND OPERATING PROCEDURES", level=1)
doc.add_paragraph(
    "1. Maximum Operating Limits: High-pressure valve header and valve stems have a maximum allowable operating pressure limit of 1,850 PSI."
)
doc.add_paragraph(
    "2. Grease Maintenance Intervals: Valve stem lubrication and grease maintenance intervals must occur every 60 days using high-temperature Synthetic Polyurea grease."
)
doc.add_paragraph(
    "3. Safety & Compliance: Mandatory dual-signoff on Lockout/Tagout isolation sheet before pressurization is required per ISO-14001 and OSHA lockout/tagout safety protocols."
)
doc.save("/app/sample_docs/valve_maintenance.docx")
print("Created /app/sample_docs/valve_maintenance.docx")

# 2. Create pump_specs.pdf
c = canvas.Canvas("/app/sample_docs/pump_specs.pdf", pagesize=letter)
c.setFont("Helvetica-Bold", 14)
c.drawString(50, 750, "TURBINE FEED PUMPS - TECHNICAL SPECIFICATIONS AND LIMITS")
c.setFont("Helvetica", 11)
c.drawString(
    50,
    720,
    "1. Maximum Operating Limits: Main turbine feed pumps have a maximum allowable",
)
c.drawString(
    70,
    705,
    "operating pressure limit of 2,400 PSI and a maximum thermal limit of 185 deg C.",
)
c.drawString(
    50,
    680,
    "2. Grease & Maintenance Intervals: Feed pump bearing assemblies require inspection",
)
c.drawString(70, 665, "and Synthetic Polyurea grease application every 60 days.")
c.drawString(
    50,
    640,
    "3. Interlocks & Sensor Topology: Thermal trip sensors interlock directly with the",
)
c.drawString(
    70,
    625,
    "main pump shutoff relay at 190 deg C to prevent catastrophic seal failure.",
)
c.save()
print("Created /app/sample_docs/pump_specs.pdf")
