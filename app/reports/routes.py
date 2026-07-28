import csv
import io
import datetime
from flask import Blueprint, render_template, request, make_response, redirect, url_for
from flask_login import login_required, current_user
from app.reports.service import ReportService
from app.reports.insights import InsightsService
from app.models import Transaction

reports = Blueprint('reports', __name__)


@reports.route('/')
@reports.route('/dashboard')
@login_required
def dashboard():
    """
    Main dashboard.  Defaults to the current month/year.
    The user can navigate to other months via ?year=2025&month=3 query params.

    The route stays thin: it gathers data from ReportService (raw figures)
    and InsightsService (interpreted KPIs, alerts, trend) and hands it to the
    template.
    """
    today = datetime.date.today()
    year  = int(request.args.get('year',  today.year))
    month = int(request.args.get('month', today.month))

    # Clamp month to valid range
    month = max(1, min(12, month))

    uid = current_user.user_id
    summary  = ReportService.get_monthly_summary(uid, year, month)
    monthly  = ReportService.get_monthly_totals(uid, year)
    savings  = ReportService.get_savings_to_date(uid, year, month)
    budgets  = ReportService.get_budget_status(uid, year, month)
    insights = InsightsService.dashboard_insights(uid, year, month)
    trend    = InsightsService.spending_trend(uid, months=6)

    return render_template('dashboard/index.html',
                           summary=summary,
                           monthly=monthly,
                           savings=savings,
                           budgets=budgets,
                           insights=insights,
                           trend=trend,
                           year=year,
                           month=month,
                           month_name=datetime.date(year, month, 1).strftime('%B'))


@reports.route('/export/csv')
@login_required
def export_csv():
    """
    FR-07: Export all transactions to a CSV file.

    io.StringIO() creates an in-memory text buffer — we write CSV to it
    and send the contents as a file download without touching the disk.
    make_response() wraps the string as an HTTP response, then we set
    the headers to trigger a browser file-download dialog.

    Two details make the file open cleanly in Excel:

    1. The "######" problem:  Excel auto-detects an ISO date like
       "2025-06-01", converts it to a date serial number, and shows
       "######" whenever the column is too narrow.  We stop this by
       writing each date wrapped as ="2025-06-01".  Excel reads ="..."
       as a text value, left-aligns it, and never shows "######".
       We keep the ISO YYYY-MM-DD format because, even as text, it still
       sorts chronologically (unlike dd/mm/yyyy text, which would not).

    2. The BOM (Byte Order Mark):  prefixing the file with '\ufeff' tells
       Excel the file is UTF-8, so the £ sign and any accented characters
       display correctly instead of as mojibake.
    """
    txns = (Transaction.query
            .filter_by(user_id=current_user.user_id)
            .order_by(Transaction.date.desc())
            .all())

    output = io.StringIO()
    output.write('\ufeff')          # UTF-8 BOM for Excel
    writer = csv.writer(output)
    writer.writerow(['Date', 'Type', 'Category', 'Amount (£)', 'Note'])
    for t in txns:
        # Wrap the ISO date so Excel treats it as text (prevents "######")
        date_text = f'="{t.date.isoformat()}"'
        writer.writerow([
            date_text,
            t.type,
            t.category.name if t.category else '',
            f'{t.amount:.2f}',
            t.note or '',
        ])

    response = make_response(output.getvalue())
    response.headers['Content-Disposition'] = 'attachment; filename=transactions.csv'
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    return response


@reports.route('/export/pdf')
@login_required
def export_pdf():
    """
    Export a monthly statement as a PDF (complements the CSV export, FR-07).

    Uses ReportLab's high-level "platypus" API: we build a list of flowable
    objects (paragraphs, tables, spacers) and let the library lay them out
    across pages.  The PDF is assembled in an in-memory buffer and streamed
    back as a download, so nothing is written to disk.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                    Paragraph, Spacer)

    today = datetime.date.today()
    year  = int(request.args.get('year',  today.year))
    month = int(request.args.get('month', today.month))
    month = max(1, min(12, month))

    uid = current_user.user_id
    summary = ReportService.get_monthly_summary(uid, year, month)
    txns = (Transaction.query
            .filter(Transaction.user_id == uid)
            .filter(Transaction.date >= datetime.date(year, month, 1))
            .filter(Transaction.date < (datetime.date(year + 1, 1, 1)
                    if month == 12 else datetime.date(year, month + 1, 1)))
            .order_by(Transaction.date)
            .all())

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            topMargin=20 * mm, bottomMargin=20 * mm)
    styles = getSampleStyleSheet()
    forest = colors.HexColor('#1f6b4f')
    title_style = ParagraphStyle('t', parent=styles['Title'], textColor=forest)

    month_name = datetime.date(year, month, 1).strftime('%B %Y')
    elements = [
        Paragraph('Budget Tracker', title_style),
        Paragraph(f'Monthly statement — {month_name}', styles['Heading2']),
        Paragraph(f'Account: {current_user.display_name} '
                  f'({current_user.email})', styles['Normal']),
        Spacer(1, 8 * mm),
        Paragraph(
            f"Income: £{summary['income']:,.2f}&nbsp;&nbsp;|&nbsp;&nbsp;"
            f"Expenses: £{summary['expense']:,.2f}&nbsp;&nbsp;|&nbsp;&nbsp;"
            f"Net: £{summary['net']:,.2f}", styles['Normal']),
        Spacer(1, 6 * mm),
    ]

    # Transaction table
    data = [['Date', 'Type', 'Category', 'Amount (£)', 'Note']]
    for t in txns:
        data.append([
            t.date.isoformat(),
            t.type.capitalize(),
            t.category.name if t.category else '-',
            f'{t.amount:,.2f}',
            (t.note or '')[:40],
        ])
    if len(data) == 1:
        data.append(['—', '—', '—', '—', 'No transactions this month'])

    table = Table(data, colWidths=[26 * mm, 20 * mm, 34 * mm, 26 * mm, 60 * mm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), forest),
        ('TEXTCOLOR',  (0, 0), (-1, 0), colors.white),
        ('FONTSIZE',   (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1),
         [colors.white, colors.HexColor('#f4f6f4')]),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#e5eae7')),
        ('ALIGN', (3, 0), (3, -1), 'RIGHT'),
    ]))
    elements.append(table)

    doc.build(elements)
    buffer.seek(0)

    response = make_response(buffer.getvalue())
    response.headers['Content-Disposition'] = (
        f'attachment; filename=statement-{year}-{month:02d}.pdf')
    response.headers['Content-Type'] = 'application/pdf'
    return response
