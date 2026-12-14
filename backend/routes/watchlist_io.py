"""Watchlist Export / Import

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
from flask import send_file
import math
import os
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Watchlist Export / Import ─────────────────────────────────────────────────

_WATCHLIST_EXPORT_HEADERS = [
    "Watchlist", "Ticker", "Notes", "Div Yield Override",
    "NAV Erosion Scope", "NAV Benchmark Override", "Added Date",
]


@_route("/api/export/watchlist", methods=["GET"])
def export_watchlist():
    """Export the watching list as an Excel file."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    rows = _app._read_watchlist_rows()

    wb = Workbook()
    ws = wb.active
    ws.title = "Watchlist"

    header_font = Font(bold=True, color="FFFFFF", size=11)
    required_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    optional_fill = PatternFill(start_color="37474F", end_color="37474F", fill_type="solid")
    thin_border = Border(bottom=Side(style="thin", color="90CAF9"))

    for ci, header in enumerate(_WATCHLIST_EXPORT_HEADERS, 1):
        cell = ws.cell(row=1, column=ci, value=header)
        cell.font = header_font
        cell.fill = required_fill if ci == 1 else optional_fill
        cell.alignment = Alignment(horizontal="center")

    for ri, row in enumerate(rows, 2):
        for ci, header in enumerate(_WATCHLIST_EXPORT_HEADERS, 1):
            cell = ws.cell(row=ri, column=ci, value=row[header])
            cell.border = thin_border

    widths = {
        "Watchlist": 22, "Ticker": 12, "Notes": 60, "Div Yield Override": 20,
        "NAV Erosion Scope": 20, "NAV Benchmark Override": 24, "Added Date": 14,
    }
    for i, header in enumerate(_WATCHLIST_EXPORT_HEADERS, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(header, 16)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name="watchlist_export.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@_route("/api/export/watchlist/csv", methods=["GET"])
def export_watchlist_csv():
    """Export the watching list as a CSV file."""
    import csv
    from io import StringIO, BytesIO

    rows = _app._read_watchlist_rows()
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=_WATCHLIST_EXPORT_HEADERS)
    writer.writeheader()
    writer.writerows(rows)

    out = BytesIO(buf.getvalue().encode("utf-8"))
    return send_file(
        out,
        as_attachment=True,
        download_name="watchlist_export.csv",
        mimetype="text/csv",
    )


@_route("/api/import/watchlist", methods=["POST"])
def api_import_watchlist():
    """Import a watchlist file (xlsx/csv). Required column: Ticker. Optional: Notes."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    replace = request.form.get("replace", "false").lower() == "true"
    path = _app._upload_path("", f.filename)
    f.save(path)
    try:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            df = pd.read_csv(path)
        else:
            df = pd.read_excel(path, engine="openpyxl")

        # Normalize column names: case-insensitive, strip spaces
        col_lookup = {str(c).strip().lower(): c for c in df.columns}
        ticker_col = col_lookup.get("ticker") or col_lookup.get("symbol")
        if not ticker_col:
            return jsonify({"error": "File must include a 'Ticker' column"}), 400
        notes_col = col_lookup.get("notes")
        list_col = col_lookup.get("watchlist") or col_lookup.get("list")
        yield_col = col_lookup.get("div yield override") or col_lookup.get("yield override") or col_lookup.get("div_yield_override")
        scope_col = col_lookup.get("nav erosion scope") or col_lookup.get("nav_erosion_scope")
        bench_col = col_lookup.get("nav benchmark override") or col_lookup.get("nav_benchmark_override") or col_lookup.get("benchmark override")

        # Build incoming rows (preserve order, dedupe on first occurrence per list)
        incoming = []
        seen = set()
        for _, row in df.iterrows():
            t = row.get(ticker_col)
            if t is None or (isinstance(t, float) and math.isnan(t)):
                continue
            ticker = str(t).strip().upper()
            list_name = ""
            if list_col is not None:
                lv = row.get(list_col)
                if lv is not None and not (isinstance(lv, float) and math.isnan(lv)):
                    list_name = str(lv).strip()
            identity = (list_name.lower(), ticker)
            if not ticker or identity in seen:
                continue
            seen.add(identity)
            notes = ""
            if notes_col is not None:
                nv = row.get(notes_col)
                if nv is not None and not (isinstance(nv, float) and math.isnan(nv)):
                    notes = str(nv).strip()[:500]
            yield_override = None
            if yield_col is not None:
                yv = row.get(yield_col)
                if yv is not None and yv != "" and not (isinstance(yv, float) and math.isnan(yv)):
                    try:
                        yield_override = float(yv)
                    except (TypeError, ValueError):
                        yield_override = None
            scope = "auto"
            if scope_col is not None:
                sv = row.get(scope_col)
                if sv is not None and not (isinstance(sv, float) and math.isnan(sv)):
                    candidate = str(sv).strip().lower()
                    if candidate in ("auto", "test", "skip"):
                        scope = candidate
            bench_override = None
            if bench_col is not None:
                bv = row.get(bench_col)
                if bv is not None and not (isinstance(bv, float) and math.isnan(bv)):
                    cleaned = str(bv).strip().upper()
                    if cleaned:
                        bench_override = cleaned
            incoming.append({
                "watchlist": list_name,
                "ticker": ticker,
                "notes": notes,
                "div_yield_override": yield_override,
                "nav_erosion_scope": scope,
                "nav_benchmark_override": bench_override,
            })

        from watchlist_lists import apply_import
        conn = _app.get_connection()
        try:
            result = apply_import(conn, incoming, replace=replace)
            conn.commit()
        finally:
            conn.close()
        added = result["added"]
        updated = result["updated"]

        if replace:
            msg = f"Replaced watchlist with {added} ticker{'s' if added != 1 else ''}."
        else:
            parts = []
            if added:
                parts.append(f"{added} added")
            if updated:
                parts.append(f"{updated} updated")
            if not parts:
                parts.append("no changes")
            msg = "Watchlist import: " + ", ".join(parts) + "."
        return jsonify({"message": msg, "added": added, "updated": updated})
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


@_route("/api/template/watchlist-download", methods=["GET"])
def download_watchlist_template():
    """Download a blank watchlist template."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Watchlist"

    header_font = Font(bold=True, color="FFFFFF", size=11)
    required_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    optional_fill = PatternFill(start_color="37474F", end_color="37474F", fill_type="solid")

    headers = ["Ticker", "Notes", "Div Yield Override", "NAV Erosion Scope", "NAV Benchmark Override"]
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.font = header_font
        cell.fill = required_fill if ci == 1 else optional_fill
        cell.alignment = Alignment(horizontal="center")

    examples = [
        ("SCHD", "Dividend ETF candidate", "", "skip", ""),
        ("TSLY", "Force NAV test against TSLA", "", "test", "TSLA"),
        ("VTI", "", "", "auto", ""),
    ]
    for ri, row in enumerate(examples, 2):
        t, n, y, scope, bench = row
        ws.cell(row=ri, column=1, value=t)
        ws.cell(row=ri, column=2, value=n)
        ws.cell(row=ri, column=3, value=y)
        ws.cell(row=ri, column=4, value=scope)
        ws.cell(row=ri, column=5, value=bench)

    ws.column_dimensions[get_column_letter(1)].width = 12
    ws.column_dimensions[get_column_letter(2)].width = 60
    ws.column_dimensions[get_column_letter(3)].width = 20
    ws.column_dimensions[get_column_letter(4)].width = 20
    ws.column_dimensions[get_column_letter(5)].width = 24

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name="watchlist_template.xlsx",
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
