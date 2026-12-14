"""Export Holdings

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import send_file
import re
import sqlite3

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Export Holdings ───────────────────────────────────────────────────────────

# Shared column definitions (matches create_template.py headers exactly)
_EXPORT_COL_MAP = [
    ("Ticker",              "ticker"),
    ("Shares",              "quantity"),
    ("Price Paid",          "price_paid"),
    ("Current Price",       "current_price"),
    ("Description",         "description"),
    ("Type",                "classification_type"),
    ("Date Purchased",      "purchase_date"),
    ("Purchase Value",      "purchase_value"),
    ("Current Value",       "current_value"),
    ("Gain/Loss",           "gain_or_loss"),
    ("Gain/Loss %",         "gain_or_loss_percentage"),
    ("% Change",            "percent_change"),
    ("Div/Share",           "div"),
    ("Frequency",           "div_frequency"),
    ("Ex-Div Date",         "ex_div_date"),
    ("Pay Date",            "div_pay_date"),
    ("DRIP",                "reinvest"),
    ("Div Paid",            "dividend_paid"),
    ("Est. Annual Pmt",     "estim_payment_per_year"),
    ("Monthly Income",      "approx_monthly_income"),
    ("Yield On Cost",       "annual_yield_on_cost"),
    ("Current Yield",       "current_annual_yield"),
    ("% of Account",        "percent_of_account"),
    ("YTD Divs",            "ytd_divs"),
    ("Total Divs Received", "total_divs_received"),
    ("Paid For Itself",     "paid_for_itself"),
    ("Cash Not Reinvest",   "cash_not_reinvested"),
    ("Cash Reinvested",     "total_cash_reinvested"),
    ("Shares from Div",     "shares_bought_from_dividend"),
    ("Shares/Year",         "shares_bought_in_year"),
    ("Shares/Month",        "shares_in_month"),
    ("8% Annual Wdraw",     "withdraw_8pct_cost_annually"),
    ("8% Monthly Wdraw",    "withdraw_8pct_per_month"),
    ("Category",            None),  # joined separately
]

_HOLDINGS_EXPORT_MONEY_HEADERS = {
    "Price Paid", "Current Price", "Purchase Value", "Current Value", "Gain/Loss",
    "Div/Share", "Div Paid", "Est. Annual Pmt", "Monthly Income", "YTD Divs",
    "Total Divs Received", "Paid For Itself", "Cash Not Reinvest", "Cash Reinvested",
    "8% Annual Wdraw", "8% Monthly Wdraw",
}
_TRANSACTION_EXPORT_MONEY_HEADERS = {
    "Price/Share", "Fees", "Realized Gain", "Dividend Amount",
}


def _export_profile_data(conn, profile_id):
    """Fetch export rows for a single profile. Returns (profile_name, [row_dicts])."""
    _app._ensure_basis_columns(conn)
    headers = [h for h, _ in _EXPORT_COL_MAP]
    sql_cols = list(dict.fromkeys(
        [c for _, c in _EXPORT_COL_MAP if c is not None]
        + [
            "original_price_paid", "original_purchase_value",
            "broker_price_paid", "broker_purchase_value",
        ]
    ))

    prof = conn.execute("SELECT name FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    profile_name = prof["name"] if prof else f"Portfolio {profile_id}"

    rows = conn.execute(
        f"SELECT {', '.join(sql_cols)} FROM all_account_info WHERE profile_id = ?",
        (profile_id,),
    ).fetchall()

    cat_map = {}
    cat_rows = conn.execute(
        "SELECT tc.ticker, c.name AS category_name "
        "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
        "WHERE tc.profile_id = ?",
        (profile_id,),
    ).fetchall()
    for cr in cat_rows:
        cat_map.setdefault(cr["ticker"], []).append(cr["category_name"])

    raw_rows = _app.rows_to_dicts(rows)
    _app._apply_basis_mode_to_holdings(
        raw_rows,
        _app._cumulative_invested_cost_by_ticker(conn, [profile_id]),
        _app._realized_gains_by_ticker(conn, [profile_id]),
    )

    out_rows = []
    for row in raw_rows:
        out = {}
        for header, sql_col in _EXPORT_COL_MAP:
            if header == "Category":
                out[header] = ", ".join(cat_map.get(row["ticker"], []))
            else:
                val = row.get(sql_col)
                out[header] = val if val is not None else ""
        out_rows.append(out)

    return profile_name, out_rows


@_route("/api/export/holdings", methods=["GET"])
def export_holdings():
    """Export holdings as an Excel file compatible with both Generic and Owner reimport."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    is_agg, profile_ids = _app.get_profile_filter()
    fx = _app._export_currency_context()
    conn = _app.get_connection()
    headers = [h for h, _ in _EXPORT_COL_MAP]

    wb = Workbook()
    wb.remove(wb.active)

    header_font = Font(bold=True, color="FFFFFF", size=11)
    required_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    optional_fill = PatternFill(start_color="37474F", end_color="37474F", fill_type="solid")
    thin_border = Border(bottom=Side(style="thin", color="90CAF9"))

    for pid in profile_ids:
        profile_name, rows = _export_profile_data(conn, pid)
        rows = _app._convert_export_rows(rows, _HOLDINGS_EXPORT_MONEY_HEADERS, fx)
        ws = wb.create_sheet(title=profile_name[:31])

        for ci, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=ci, value=header)
            cell.font = header_font
            cell.fill = required_fill if ci <= 2 else optional_fill
            cell.alignment = Alignment(horizontal="center")

        for ri, row in enumerate(rows, 2):
            for ci, header in enumerate(headers, 1):
                cell = ws.cell(row=ri, column=ci, value=row[header])
                cell.border = thin_border

        for i, header in enumerate(headers, 1):
            ws.column_dimensions[get_column_letter(i)].width = max(len(header) + 4, 12)

    conn.close()
    if fx["currency"] == "CAD":
        _app._add_export_info_sheet(wb, fx)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)

    if len(profile_ids) == 1:
        profile_sheet = next(name for name in wb.sheetnames if name != "Export Info")
        prof_name = profile_sheet.replace(" ", "_")
        fname = f"portfolio_export_{prof_name}_{fx['currency']}.xlsx"
    else:
        fname = f"portfolio_export_all_{fx['currency']}.xlsx"

    return send_file(buf, as_attachment=True,
                     download_name=fname,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@_route("/api/export/holdings/csv", methods=["GET"])
def export_holdings_csv():
    """Export holdings as a CSV file compatible with Generic reimport."""
    import csv
    from io import StringIO, BytesIO

    is_agg, profile_ids = _app.get_profile_filter()
    fx = _app._export_currency_context()
    conn = _app.get_connection()
    headers = [h for h, _ in _EXPORT_COL_MAP]
    if fx["currency"] == "CAD":
        headers += ["Export Currency", "USD/CAD Rate", "Rate Source", "Rate Last Updated"]

    profile_name = None
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers)
    writer.writeheader()

    for pid in profile_ids:
        name, rows = _export_profile_data(conn, pid)
        rows = _app._convert_export_rows(rows, _HOLDINGS_EXPORT_MONEY_HEADERS, fx)
        if fx["currency"] == "CAD":
            for row in rows:
                row.update({"Export Currency": "CAD", "USD/CAD Rate": fx["rate"],
                            "Rate Source": fx["source"], "Rate Last Updated": fx["updated_at"] or ""})
        if profile_name is None:
            profile_name = name
        writer.writerows(rows)

    conn.close()

    out = BytesIO(buf.getvalue().encode("utf-8"))

    if len(profile_ids) == 1:
        prof_name = (profile_name or "portfolio").replace(" ", "_")
        fname = f"portfolio_export_{prof_name}_{fx['currency']}.csv"
    else:
        fname = f"portfolio_export_all_{fx['currency']}.csv"

    return send_file(out, as_attachment=True,
                     download_name=fname,
                     mimetype="text/csv")


_TRANSACTION_EXPORT_HEADERS = [
    "Transaction ID", "Profile", "Ticker", "Type", "Date", "Same-day Order", "Shares",
    "Price/Share", "Fees", "Realized Gain", "Dividend Amount", "Ex Date",
    "Coverage Start", "Coverage End", "Notes", "Created At",
]


def _safe_excel_sheet_title(name, used_titles):
    base = re.sub(r"[\[\]\*\?\/\\:]", "_", str(name or "Sheet")).strip() or "Sheet"
    base = base[:31]
    title = base
    idx = 2
    while title in used_titles:
        suffix = f" {idx}"
        title = f"{base[:31 - len(suffix)]}{suffix}"
        idx += 1
    return title


def _read_transaction_export_rows(conn, is_agg, profile_ids):
    read_pids, include_account_note = _app._get_transaction_read_scope(conn, is_agg, profile_ids)
    profile_names = _app._load_profile_name_map(conn, read_pids)
    pid_placeholders = ",".join("?" * len(read_pids))

    txn_cols = {
        row["name"] if isinstance(row, sqlite3.Row) else row[1]
        for row in conn.execute("PRAGMA table_info(transactions)").fetchall()
    }
    realized_expr = "t.realized_gain" if "realized_gain" in txn_cols else "NULL AS realized_gain"
    notes_expr = "t.notes" if "notes" in txn_cols else "'' AS notes"
    created_expr = "t.created_at" if "created_at" in txn_cols else "'' AS created_at"
    order_expr = _app._transaction_order_expression(conn, "t")

    rows = conn.execute(
        f"""
        SELECT t.id, t.profile_id, p.name AS profile_name, t.ticker, t.transaction_type,
               t.transaction_date, t.shares, t.price_per_share, t.fees,
               {realized_expr}, {notes_expr}, {created_expr}, {order_expr} AS sort_order
          FROM transactions t
          LEFT JOIN profiles p ON p.id = t.profile_id
         WHERE t.profile_id IN ({pid_placeholders})
         ORDER BY p.name, UPPER(t.ticker), t.transaction_date, {order_expr}, t.id
        """,
        read_pids,
    ).fetchall()

    out_rows = []
    for row in rows:
        profile_id = int(row["profile_id"] or 1)
        profile_name = row["profile_name"] or profile_names.get(profile_id) or f"Portfolio {profile_id}"
        notes = row["notes"] or ""
        if include_account_note and profile_name and "Account:" not in notes:
            notes = f"Account: {profile_name}; {notes}" if notes else f"Account: {profile_name}"
        out_rows.append({
            "Transaction ID": row["id"],
            "Profile": profile_name,
            "Ticker": row["ticker"],
            "Type": row["transaction_type"] or "BUY",
            "Date": row["transaction_date"] or "",
            "Same-day Order": row["sort_order"] if row["sort_order"] is not None else "",
            "Shares": row["shares"] if row["shares"] is not None else "",
            "Price/Share": row["price_per_share"] if row["price_per_share"] is not None else "",
            "Fees": row["fees"] if row["fees"] is not None else "",
            "Realized Gain": row["realized_gain"] if row["realized_gain"] is not None else "",
            "Dividend Amount": "",
            "Ex Date": "",
            "Coverage Start": "",
            "Coverage End": "",
            "Notes": notes,
            "Created At": row["created_at"] or "",
        })
    payment_metadata_sql = _app._distribution_payment_metadata_select(conn, "d")
    div_rows = conn.execute(
        f"""
        SELECT d.id, d.profile_id, p.name AS profile_name, d.ticker,
               d.payment_date, d.amount, d.source, d.notes, d.created_at,
               {payment_metadata_sql}
          FROM dividend_payments d
          LEFT JOIN profiles p ON p.id = d.profile_id
         WHERE d.profile_id IN ({pid_placeholders})
         ORDER BY p.name, UPPER(d.ticker), d.payment_date, d.id
        """,
        read_pids,
    ).fetchall()
    for row in div_rows:
        profile_id = int(row["profile_id"] or 1)
        profile_name = row["profile_name"] or profile_names.get(profile_id) or f"Portfolio {profile_id}"
        notes = row["notes"] or ""
        if include_account_note and profile_name and "Account:" not in notes:
            notes = f"Account: {profile_name}; {notes}" if notes else f"Account: {profile_name}"
        out_rows.append({
            "Transaction ID": f"DIV-{row['id']}",
            "Profile": profile_name,
            "Ticker": row["ticker"],
            "Type": "DIVIDEND",
            "Date": row["payment_date"] or "",
            "Same-day Order": "",
            "Shares": "",
            "Price/Share": "",
            "Fees": "",
            "Realized Gain": "",
            "Dividend Amount": row["amount"] if row["amount"] is not None else "",
            "Ex Date": row["ex_date"] or "",
            "Coverage Start": row["coverage_start_date"] or "",
            "Coverage End": row["coverage_end_date"] or "",
            "Notes": notes,
            "Created At": row["created_at"] or "",
        })
    out_rows.sort(key=lambda r: (
        str(r.get("Profile") or ""),
        str(r.get("Ticker") or "").upper(),
        str(r.get("Date") or ""),
        float(r.get("Same-day Order") or 0),
        str(r.get("Type") or ""),
        str(r.get("Transaction ID") or ""),
    ))
    return out_rows
# No "Shares" column on purpose: the workbook importer treats any sheet with
# Ticker + Shares as a holdings sheet.
_ACCOUNT_ACTIVITY_EXPORT_HEADERS = [
    "Profile", "Date", "Activity Type", "Direction", "Treatment", "Amount",
    "Base Amount", "Currency", "Ticker", "Quantity", "Price", "Fees",
    "Broker Action", "Description", "Source",
]
_ACCOUNT_ACTIVITY_EXPORT_MONEY_HEADERS = {"Amount", "Base Amount", "Price", "Fees"}
_ACTIVITY_COVERAGE_EXPORT_HEADERS = ["Profile", "Start Date", "End Date", "Source"]


def _read_account_activity_export_rows(conn, profile_ids):
    """Account activity and coverage rows for the export's portfolios."""
    read_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
    names = _app._load_profile_name_map(conn, read_ids)
    placeholders = ",".join("?" * len(read_ids))
    activity = [
        {
            "Profile": names.get(int(row["profile_id"]), ""),
            "Date": row["activity_date"],
            "Activity Type": row["activity_type"],
            "Direction": row["direction"],
            "Treatment": row["performance_treatment"],
            "Amount": row["amount"],
            "Base Amount": row["base_amount"],
            "Currency": row["currency"],
            "Ticker": row["ticker"],
            "Quantity": row["quantity"],
            "Price": row["price_per_share"],
            "Fees": row["fees"],
            "Broker Action": row["raw_type"],
            "Description": row["description"],
            "Source": row["source_format"],
        }
        for row in conn.execute(
            f"""SELECT * FROM account_activity WHERE profile_id IN ({placeholders})
                ORDER BY profile_id, activity_date, id""",
            read_ids,
        ).fetchall()
    ]
    coverage = [
        {
            "Profile": names.get(int(row["profile_id"]), ""),
            "Start Date": row["start_date"],
            "End Date": row["end_date"],
            "Source": row["source_format"],
        }
        for row in conn.execute(
            f"""SELECT * FROM account_activity_coverage WHERE profile_id IN ({placeholders})
                ORDER BY profile_id, start_date""",
            read_ids,
        ).fetchall()
    ]
    return activity, coverage


@_route("/api/export/holdings-transactions", methods=["GET"])
def export_holdings_transactions():
    """Export holdings and their related transactions in one Excel workbook."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    is_agg, profile_ids = _app.get_profile_filter()
    fx = _app._export_currency_context()
    conn = _app.get_connection()
    headers = [h for h, _ in _EXPORT_COL_MAP]

    wb = Workbook()
    wb.remove(wb.active)

    header_font = Font(bold=True, color="FFFFFF", size=11)
    required_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    optional_fill = PatternFill(start_color="37474F", end_color="37474F", fill_type="solid")
    txn_fill = PatternFill(start_color="2E7D32", end_color="2E7D32", fill_type="solid")
    thin_border = Border(bottom=Side(style="thin", color="90CAF9"))

    first_profile_name = None

    for pid in profile_ids:
        profile_name, rows = _export_profile_data(conn, pid)
        rows = _app._convert_export_rows(rows, _HOLDINGS_EXPORT_MONEY_HEADERS, fx)
        if first_profile_name is None:
            first_profile_name = profile_name
        sheet_title = _safe_excel_sheet_title(profile_name, wb.sheetnames)
        ws = wb.create_sheet(title=sheet_title)

        for ci, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=ci, value=header)
            cell.font = header_font
            cell.fill = required_fill if ci <= 2 else optional_fill
            cell.alignment = Alignment(horizontal="center")

        for ri, row in enumerate(rows, 2):
            for ci, header in enumerate(headers, 1):
                cell = ws.cell(row=ri, column=ci, value=row[header])
                cell.border = thin_border

        for i, header in enumerate(headers, 1):
            ws.column_dimensions[get_column_letter(i)].width = max(len(header) + 4, 12)

    txn_rows = _read_transaction_export_rows(conn, is_agg, profile_ids)
    txn_rows = _app._convert_export_rows(txn_rows, _TRANSACTION_EXPORT_MONEY_HEADERS, fx)
    tx_ws = wb.create_sheet(title=_safe_excel_sheet_title("Transactions", wb.sheetnames))
    for ci, header in enumerate(_TRANSACTION_EXPORT_HEADERS, 1):
        cell = tx_ws.cell(row=1, column=ci, value=header)
        cell.font = header_font
        cell.fill = txn_fill if ci <= 3 else optional_fill
        cell.alignment = Alignment(horizontal="center")

    for ri, row in enumerate(txn_rows, 2):
        for ci, header in enumerate(_TRANSACTION_EXPORT_HEADERS, 1):
            cell = tx_ws.cell(row=ri, column=ci, value=row[header])
            cell.border = thin_border

    widths = {
        "Transaction ID": 16, "Profile": 22, "Ticker": 12, "Type": 12,
        "Date": 14, "Shares": 12, "Price/Share": 14, "Fees": 12,
        "Realized Gain": 16, "Ex Date": 14, "Coverage Start": 16,
        "Coverage End": 16, "Notes": 48, "Created At": 22,
    }
    for i, header in enumerate(_TRANSACTION_EXPORT_HEADERS, 1):
        tx_ws.column_dimensions[get_column_letter(i)].width = widths.get(header, 16)

    # Deposits, withdrawals and the periods they are complete for: without
    # them a portfolio moved through this workbook loses its Account Alpha.
    activity_rows, coverage_rows = _read_account_activity_export_rows(conn, profile_ids)
    activity_rows = _app._convert_export_rows(activity_rows, _ACCOUNT_ACTIVITY_EXPORT_MONEY_HEADERS, fx)
    for title, export_headers, export_rows in (
        (_app._ACCOUNT_ACTIVITY_SHEET, _ACCOUNT_ACTIVITY_EXPORT_HEADERS, activity_rows),
        (_app._ACTIVITY_COVERAGE_SHEET, _ACTIVITY_COVERAGE_EXPORT_HEADERS, coverage_rows),
    ):
        if not export_rows:
            continue
        sheet = wb.create_sheet(title=_safe_excel_sheet_title(title, wb.sheetnames))
        for ci, header in enumerate(export_headers, 1):
            cell = sheet.cell(row=1, column=ci, value=header)
            cell.font = header_font
            cell.fill = txn_fill
            cell.alignment = Alignment(horizontal="center")
            sheet.column_dimensions[get_column_letter(ci)].width = max(len(header) + 4, 14)
        for ri, row in enumerate(export_rows, 2):
            for ci, header in enumerate(export_headers, 1):
                sheet.cell(row=ri, column=ci, value=row.get(header)).border = thin_border

    conn.close()
    if fx["currency"] == "CAD":
        _app._add_export_info_sheet(wb, fx)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)

    if len(profile_ids) == 1:
        prof_name = (first_profile_name or "portfolio").replace(" ", "_")
        fname = f"portfolio_with_transactions_{prof_name}_{fx['currency']}.xlsx"
    else:
        fname = f"portfolio_with_transactions_all_{fx['currency']}.xlsx"

    return send_file(
        buf,
        as_attachment=True,
        download_name=fname,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )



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
