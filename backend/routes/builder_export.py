"""Portfolio Builder Export

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
from flask import send_file
import datetime
import re

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Portfolio Builder Export ─────────────────────────────────────────────────

# (header, analysis key). The same columns, in the same order, as the Builder's
# holdings table; the last row is the portfolio as a whole.
_BUILDER_EXPORT_COLUMNS = [
    ("Ticker", "ticker"),
    ("Name", "name"),
    ("Yield %", "annual_yield_pct"),
    ("Yield Source", "yield_source"),
    ("Amount", "dollar_amount"),
    ("Running Total", "running_total"),
    ("Weight %", "weight_pct"),
    ("Shares", "shares"),
    ("Price", "current_price"),
    ("Grade", "grade"),
    ("Score", "score"),
    ("Ulcer Index", "ulcer_index"),
    ("Sharpe", "sharpe"),
    ("Sortino", "sortino"),
    ("Calmar", "calmar"),
    ("Omega", "omega"),
    ("Max Drawdown %", "max_drawdown"),
    ("Down Capture", "down_capture"),
    ("Up Capture", "up_capture"),
    ("Volatility %", "annual_vol"),
    ("Total Return %", "total_return_pct"),
    ("Price Change %", "price_change_pct"),
    ("Annualized Return %", "annual_ret"),
    ("Annual Income", "annual_income"),
    ("Monthly Income", "monthly_income"),
]
_BUILDER_EXPORT_MONEY_HEADERS = ("Amount", "Running Total", "Price", "Annual Income", "Monthly Income")
_BUILDER_EXPORT_FORMATS = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
}


def _builder_export_rows(analysis, fx):
    """(holding rows, portfolio row) keyed by export header, in display currency."""
    pm = analysis["portfolio_metrics"]
    grade = pm.get("grade") or {}
    rows = []
    running = 0.0
    for row in analysis["holdings"]:
        # In the portfolio's saved order: the order the table shows unsorted.
        running += float(row.get("dollar_amount") or 0)
        rows.append({header: (round(running, 2) if key == "running_total" else row.get(key))
                     for header, key in _BUILDER_EXPORT_COLUMNS})
    max_drawdown = pm.get("max_drawdown")
    total = {header: None for header, _key in _BUILDER_EXPORT_COLUMNS}
    total.update({
        "Ticker": "Portfolio",
        "Amount": pm.get("total_value"),
        "Weight %": 100.0 if pm.get("total_value") else None,
        "Grade": grade.get("overall"),
        "Score": grade.get("score"),
        "Ulcer Index": pm.get("ulcer_index"),
        "Sharpe": pm.get("sharpe"),
        "Sortino": pm.get("sortino"),
        "Calmar": pm.get("calmar"),
        "Omega": pm.get("omega"),
        # The grade carries drawdown as a fraction; the holdings carry percent.
        "Max Drawdown %": _app._builder_finite(max_drawdown * 100) if max_drawdown is not None else None,
        "Down Capture": pm.get("down_capture"),
        "Up Capture": pm.get("up_capture"),
        "Volatility %": pm.get("annual_vol"),
        "Total Return %": pm.get("total_return_pct"),
        "Annualized Return %": pm.get("annual_ret"),
        "Yield %": pm.get("yield_pct"),
        "Annual Income": pm.get("est_annual_income"),
        "Monthly Income": pm.get("est_monthly_income"),
    })
    converted = _app._convert_export_rows([*rows, total], _BUILDER_EXPORT_MONEY_HEADERS, fx)
    return converted[:-1], converted[-1]


def _builder_export_summary(analysis, fx):
    """(label, value) pairs for the Summary sheet, in display currency."""
    pm = analysis["portfolio_metrics"]
    window = analysis["window"]
    grade = pm.get("grade") or {}
    rate = fx["rate"] if fx["currency"] == "CAD" else 1.0

    def money(value):
        return round(float(value) * rate, 2) if value is not None else None

    total_value = pm.get("total_value") or 0.0
    current_yield = pm.get("yield_pct")
    monthly_target = analysis.get("target_monthly_income")
    target = analysis.get("target_yield_pct")
    if monthly_target is not None:
        # A monthly target is a yield that moves with the total invested.
        target = _app._builder_finite(monthly_target * 12 / total_value * 100) if total_value > 0 else None
    elif target is not None:
        monthly_target = total_value * target / 1200
    gap = shortfall = None
    if target is not None and current_yield is not None:
        gap = round(current_yield - target, 2)
        shortfall = max(total_value * target / 100 - (pm.get("est_annual_income") or 0.0), 0.0)
    span = (
        f"{window['actual_start_date']} to {window['actual_end_date']}"
        if window.get("actual_start_date") else ""
    )
    return [
        ("Portfolio", analysis["portfolio_name"]),
        ("Period", window.get("period_label")),
        ("Window", span),
        ("Trading days", window.get("window_observations")),
        ("Benchmark", analysis["benchmark"]),
        ("Holdings", pm.get("n_holdings")),
        ("Holdings graded", pm.get("n_graded")),
        ("Starting balance", money(analysis.get("starting_balance"))),
        ("Total value", money(pm.get("total_value"))),
        ("Cash not invested", money(
            max(analysis["starting_balance"] - total_value, 0.0)
            if analysis.get("starting_balance") is not None else None)),
        ("Est. annual income", money(pm.get("est_annual_income"))),
        ("Est. monthly income", money(pm.get("est_monthly_income"))),
        ("Yield %", current_yield),
        ("Target set as", "Monthly income" if analysis.get("target_monthly_income") is not None
         else "Yield %" if target is not None else ""),
        ("Target yield %", target),
        ("Target monthly income", money(monthly_target)),
        ("Yield vs target (pts)", gap),
        ("Annual income short of target", money(shortfall)),
        ("Max per holding %", analysis.get("max_weight_pct")),
        ("Grade", grade.get("overall")),
        ("Score", grade.get("score")),
        ("Total return %", pm.get("total_return_pct")),
        (f"{analysis['benchmark']} total return %", pm.get("benchmark_total_return_pct")),
        ("Annualized return %", pm.get("annual_ret")),
        ("Volatility %", pm.get("annual_vol")),
        ("Beta", pm.get("beta")),
        ("Currency", fx["currency"]),
        ("Exported", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
    ]


def _builder_export_filename(name, period_key, extension):
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", str(name or "")).strip("_") or "model"
    return f"portfolio_builder_{slug}_{period_key}.{extension}"


@_route("/api/builder/portfolios/<int:port_id>/export", methods=["POST"])
def builder_export(port_id):
    """The Builder's holdings table as an Excel workbook or a CSV file.

    Graded through the same path as Analyze, so the file carries the numbers
    the page shows for the same period, benchmark, and grade settings.
    """
    data = request.get_json(silent=True) or {}
    fmt = str(data.get("format") or "xlsx").strip().lower()
    if fmt not in _BUILDER_EXPORT_FORMATS:
        return jsonify({"error": "format must be xlsx or csv"}), 400
    analysis, failure = _app._builder_run_analysis(port_id, data)
    if failure:
        return jsonify({"error": failure[0]}), failure[1]

    from io import BytesIO

    fx = _app._export_currency_context()
    rows, total = _builder_export_rows(analysis, fx)
    headers = [header for header, _key in _BUILDER_EXPORT_COLUMNS]
    filename = _builder_export_filename(
        analysis["portfolio_name"], analysis["window"]["period_key"], fmt)

    if fmt == "csv":
        import csv
        from io import StringIO

        # A CSV has no Summary sheet to name its currency, so a converted
        # money column says so in its header ("Amount (CAD)"); the Import
        # reads it back to dollars from there.
        labels = [
            f"{h} ({fx['currency']})"
            if fx["currency"] != "USD" and h in _BUILDER_EXPORT_MONEY_HEADERS else h
            for h in headers
        ]
        text = StringIO()
        writer = csv.writer(text)
        writer.writerow(labels)
        for row in [*rows, total]:
            writer.writerow(["" if row[h] is None else row[h] for h in headers])
        # The BOM makes Excel read the file as UTF-8 rather than the ANSI codepage.
        out = BytesIO(text.getvalue().encode("utf-8-sig"))
        return send_file(out, as_attachment=True, download_name=filename,
                         mimetype=_BUILDER_EXPORT_FORMATS[fmt])

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    row_border = Border(bottom=Side(style="thin", color="90CAF9"))
    total_border = Border(top=Side(style="medium", color="1565C0"))
    text_headers = {"Ticker", "Name", "Grade", "Yield Source"}

    wb = Workbook()
    ws = wb.active
    ws.title = "Holdings"
    for ci, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        ws.column_dimensions[get_column_letter(ci)].width = max(len(header) + 4, 12)
    for ri, row in enumerate([*rows, total], 2):
        is_total = ri == len(rows) + 2
        for ci, header in enumerate(headers, 1):
            cell = ws.cell(row=ri, column=ci, value=row[header])
            cell.border = total_border if is_total else row_border
            if is_total:
                cell.font = Font(bold=True)
            if header in _BUILDER_EXPORT_MONEY_HEADERS:
                cell.number_format = "#,##0.00"
            elif header == "Shares":
                cell.number_format = "#,##0.0000"
            elif header not in text_headers:
                cell.number_format = "0.00"
    ws.freeze_panes = "B2"

    summary = wb.create_sheet(title="Summary")
    money_labels = {"Starting balance", "Total value", "Cash not invested", "Est. annual income",
                    "Est. monthly income", "Target monthly income", "Annual income short of target"}
    for ri, (label, value) in enumerate(_builder_export_summary(analysis, fx), 1):
        summary.cell(row=ri, column=1, value=label).font = Font(bold=True)
        cell = summary.cell(row=ri, column=2, value=value)
        cell.alignment = Alignment(horizontal="left")
        if label in money_labels:
            cell.number_format = "#,##0.00"
    summary.column_dimensions["A"].width = 32
    summary.column_dimensions["B"].width = 34
    if fx["currency"] == "CAD":
        _app._add_export_info_sheet(wb, fx)
        wb.move_sheet("Export Info", offset=len(wb.sheetnames) - 1)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=filename,
                     mimetype=_BUILDER_EXPORT_FORMATS[fmt])



def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py).

    The first app module registered is the one helpers are read from. A test
    run can import app.py twice under two names (``app`` and ``backend.app``);
    both get the routes, and the first one's helpers and patches apply.
    """
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
