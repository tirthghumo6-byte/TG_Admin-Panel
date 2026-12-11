import csv
import io
from datetime import datetime
from typing import Any, Dict, List
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from openpyxl import Workbook


def rows_to_csv_bytes(headers: List[str], rows: List[List[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def rows_to_xlsx_bytes(sheet_title: str, headers: List[str], rows: List[List[Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def generate_pnl_pdf_bytes(batch_data: Dict[str, Any]) -> bytes:
    """Generate a clean P&L & Settlement Audit PDF for a completed batch."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    nl = {"new_x": XPos.LMARGIN, "new_y": YPos.NEXT}

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "TirthGhumo - Batch P&L & Settlement Audit", **nl)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Generated At: {datetime.now().strftime('%Y-%m-%d %H:%M')}", **nl)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, f"Batch: {batch_data['title']} ({batch_data['batchCode']})", **nl)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Circuit: {batch_data['circuit']} | Season: {batch_data['seasonLabel']}", **nl)
    pdf.cell(0, 6, f"Dates: {batch_data['completedRangeLabel']} | Pax Served: {batch_data['paxServed']}", **nl)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Financial Summary (INR)", **nl)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(90, 7, "Gross Revenue", border=1)
    pdf.cell(60, 7, f"INR {batch_data['grossRevenueInr']:,}", border=1, **nl)
    pdf.cell(90, 7, "Vendor & Operations Cost", border=1)
    pdf.cell(60, 7, f"INR {batch_data['vendorCostInr']:,}", border=1, **nl)
    pdf.cell(90, 7, "Net Revenue / Surplus", border=1)
    pdf.cell(60, 7, f"INR {batch_data['netRevenueInr']:,}", border=1, **nl)
    pdf.cell(90, 7, "Settlement Status", border=1)
    pdf.cell(60, 7, str(batch_data["settlementStatus"]).upper(), border=1, **nl)
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Crew Scorecard & Pilgrim Feedback", **nl)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Trip Leader: {batch_data['leaderName']} (Rating: {batch_data['leaderRating'] or 'N/A'})", **nl)
    pdf.cell(0, 6, f"Saarthi Guide: {batch_data['saarthiName']} (Rating: {batch_data['saarthiRating'] or 'N/A'})", **nl)
    pdf.cell(0, 6, f"Overall Batch Rating: {batch_data['rating'] or 'N/A'} / 5.0 ({batch_data['reviewCount']} reviews)", **nl)

    review = batch_data.get("highlightedReview")
    if review:
        pdf.ln(3)
        pdf.multi_cell(0, 6, f'Highlighted Pilgrim Review: "{review}"')

    output = pdf.output()
    return bytes(output) if isinstance(output, (bytearray, bytes)) else str(output).encode("latin-1")
