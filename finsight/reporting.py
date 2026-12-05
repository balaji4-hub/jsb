from io import BytesIO
from html import escape
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from .analytics import rupees

def _register_font():
    candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for path in candidates:
        if path.exists():
            try:
                pdfmetrics.registerFont(TTFont("FinSight", str(path)))
                return "FinSight"
            except Exception:
                pass
    return "Helvetica"

def build_pdf_report(data: dict) -> bytes:
    font = _register_font()
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=17*mm, leftMargin=17*mm, topMargin=18*mm, bottomMargin=18*mm, title="FinSight financial health report")
    base = getSampleStyleSheet()
    title = ParagraphStyle("FS_Title", parent=base["Title"], fontName=font, fontSize=21, leading=25, textColor=colors.HexColor("#14283e"), alignment=TA_LEFT, spaceAfter=3)
    subtitle = ParagraphStyle("FS_Sub", parent=base["Normal"], fontName=font, fontSize=9, leading=13, textColor=colors.HexColor("#607287"), spaceAfter=7)
    h2 = ParagraphStyle("FS_H2", parent=base["Heading2"], fontName=font, fontSize=12, leading=15, textColor=colors.HexColor("#193c31"), spaceBefore=10, spaceAfter=6)
    body = ParagraphStyle("FS_Body", parent=base["BodyText"], fontName=font, fontSize=8.5, leading=12, textColor=colors.HexColor("#34465a"))
    small = ParagraphStyle("FS_Small", parent=body, fontSize=7.5, leading=10, textColor=colors.HexColor("#68798a"))
    story = [Paragraph("FinSight", title), Paragraph("MSME financial health and cash-flow early warning", subtitle)]
    story.append(Paragraph(f"<b>Business:</b> {escape(str(data.get('business','Business')))} &nbsp;&nbsp; <b>Reporting period:</b> {escape(str(data.get('period_start','')))} to {escape(str(data.get('period_end','')))}", body))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Financial profile", h2))
    metrics = data.get("metrics", {})
    metric_rows = [["Indicator", "Value", "Indicator", "Value"]]
    pairs = [
        ("Available cash at period end", metrics.get("available_cash")),
        ("Cash received in period", metrics.get("cash_received")),
        ("Cash outflows in period", metrics.get("cash_outflows")),
        ("Operating expenses paid", metrics.get("operating_expenses_paid")),
        ("Operating profit proxy", metrics.get("operating_profit_proxy")),
        ("Net cash flow", metrics.get("net_cash_flow")),
        ("Receivables", metrics.get("receivables")),
        ("Overdue receivables", metrics.get("overdue_receivables")),
        ("Upcoming repayments · 30 days", metrics.get("upcoming_repayments_30d")),
        ("Total assets ? manually entered", metrics.get("total_assets")),
        ("Total liabilities ? manually entered", metrics.get("total_liabilities")),
        ("Outstanding debt ? manually entered", metrics.get("outstanding_debt")),
    ]
    for i in range(0, len(pairs), 2):
        left = pairs[i]
        right = pairs[i+1] if i+1 < len(pairs) else ("", None)
        metric_rows.append([left[0], rupees(left[1]), right[0], rupees(right[1]) if right[0] else ""])
    metric_table = Table(metric_rows, colWidths=[53*mm, 32*mm, 53*mm, 32*mm], repeatRows=1, hAlign="LEFT")
    metric_table.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#163b31")),("TEXTCOLOR",(0,0),(-1,0),colors.white),
        ("FONTNAME",(0,0),(-1,-1),font),("FONTSIZE",(0,0),(-1,-1),7.5),("LEADING",(0,0),(-1,-1),10),
        ("BACKGROUND",(0,1),(-1,-1),colors.HexColor("#f4f8f6")),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#dce7e1")),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),6),("RIGHTPADDING",(0,0),(-1,-1),6),
        ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
    ]))
    story.append(metric_table)
    coverage = data.get("coverage", {})
    story.append(Paragraph("Source data coverage", h2))
    cover_rows = [["Record type", "Count / range"],
                  ["Transactions", f"{coverage.get('transaction_count',0)} records · {coverage.get('transaction_range','not available')}"],
                  ["Invoices", f"{coverage.get('invoice_count',0)} records"],
                  ["Scheduled repayments", f"{coverage.get('repayment_count',0)} records"],
                  ["Assets / liabilities", f"{coverage.get('asset_count',0)} / {coverage.get('liability_count',0)} manually entered records"],
                  ["Opening balance", "User supplied" if metrics.get("cash_complete") else "Missing · cash position incomplete"]]
    cover = Table(cover_rows, colWidths=[55*mm, 115*mm], repeatRows=1)
    cover.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#edf3f7")),("FONTNAME",(0,0),(-1,-1),font),("FONTSIZE",(0,0),(-1,-1),7.8),("TEXTCOLOR",(0,0),(-1,-1),colors.HexColor("#34465a")),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#dfe6ec")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),6),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5)]))
    story.append(cover)
    story.append(Paragraph("30-day cash-flow outlook", h2))
    forecast_info = data.get("forecast_summary", {})
    if not metrics.get("cash_complete"):
        story.append(Paragraph("Forecast unavailable: enter a verified opening balance before relying on a cash projection.", body))
    else:
        breach = forecast_info.get("first_reserve_breach")
        minimum = forecast_info.get("minimum_cash")
        text = f"Minimum projected closing cash: {rupees(minimum)}. "
        text += "No reserve breach is projected in this horizon." if not breach else f"First projected reserve breach: {escape(str(breach))}."
        story.append(Paragraph(text, body))
    story.append(Paragraph("Warnings and recommended actions", h2))
    warnings = data.get("warnings", [])
    if not warnings:
        story.append(Paragraph("No current rule-based warning was detected from the imported records.", body))
    for item in warnings:
        summary = f"<b>{escape(str(item.get('severity','')))} · {escape(str(item.get('category','')))}</b>"
        if item.get("date"): summary += f" · {escape(str(item['date']))}"
        if item.get("amount") is not None: summary += f" · {escape(rupees(item['amount']))}"
        details = escape(str(item.get("explanation","")))
        evidence = escape(str(item.get("evidence","")))
        action = escape(str(item.get("action","")))
        story.append(KeepTogether([Paragraph(summary, body), Paragraph(details, small), Paragraph(f"<b>Evidence:</b> {evidence}<br/><b>Suggested action:</b> {action}", small), Spacer(1,4)]))
    story.append(Paragraph("Forecast assumptions and limitations", h2))
    for assumption in data.get("assumptions", []):
        story.append(Paragraph("• " + escape(str(assumption)), small))
    story.append(Spacer(1,5))
    story.append(Paragraph("FinSight is a prototype decision-support tool. The forecast is deterministic and assumption-based, not statistically validated. Operating profit is a cash-based proxy. This report is not a lending decision or professional financial advice.", small))
    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont(font,7)
        canvas.setFillColor(colors.HexColor("#7d8a98"))
        canvas.drawString(17*mm,10*mm,"FinSight · illustrative decision support")
        canvas.drawRightString(A4[0]-17*mm,10*mm,f"Page {_doc.page}")
        canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()
