"""Saved comparisons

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
import json
import math
import re

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Saved comparisons (ETF / Stock comparers, Stock & ETF Analysis) ───────────

_SAVED_COMPARISON_SCOPES = {"etf", "stock", "analysis"}


def _ensure_saved_comparisons_table(conn):
    conn.execute(
        """CREATE TABLE IF NOT EXISTS saved_comparisons (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               scope TEXT NOT NULL,
               name TEXT NOT NULL,
               symbols TEXT NOT NULL,
               metric TEXT,
               settings TEXT,
               created_at TEXT NOT NULL,
               updated_at TEXT NOT NULL
           )"""
    )


def _saved_comparison_row(row):
    def _json(value, default):
        try:
            parsed = json.loads(value) if value else default
        except Exception:
            parsed = default
        return parsed if isinstance(parsed, type(default)) else default

    return {
        "id": row["id"],
        "scope": row["scope"],
        "name": row["name"],
        "symbols": _json(row["symbols"], []),
        "metric": row["metric"],
        "settings": _json(row["settings"], {}),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _saved_comparison_fields(data, partial=False):
    """Validated column values from a request body, or (None, error)."""
    fields = {}
    if "symbols" in data or not partial:
        symbols = _app._comparer_symbols(data.get("symbols"))
        if not symbols:
            return None, "symbols must list at least one ticker"
        fields["symbols"] = json.dumps(symbols)
        fields["_symbols"] = symbols
    if "name" in data or not partial:
        name = str(data.get("name") or "").strip()[:120]
        if not name and "_symbols" in fields:
            name = ", ".join(fields["_symbols"])[:120]
        if not name:
            return None, "name cannot be blank"
        fields["name"] = name
    if "metric" in data or not partial:
        fields["metric"] = str(data.get("metric") or "").strip()[:40] or None
    if "settings" in data or not partial:
        settings = data.get("settings") or {}
        if not isinstance(settings, dict):
            return None, "settings must be an object"
        encoded = json.dumps(settings)
        if len(encoded) > 4000:
            return None, "settings is too large"
        fields["settings"] = encoded
    fields.pop("_symbols", None)
    return fields, None


@_route("/api/saved-comparisons", methods=["GET"])
def list_saved_comparisons():
    scope = request.args.get("scope", "").strip().lower()
    if scope not in _SAVED_COMPARISON_SCOPES:
        return jsonify(error="unknown scope"), 400
    conn = _app.get_connection()
    try:
        _ensure_saved_comparisons_table(conn)
        rows = conn.execute(
            "SELECT * FROM saved_comparisons WHERE scope = ? ORDER BY id DESC",
            (scope,),
        ).fetchall()
    finally:
        conn.close()
    return jsonify(items=[_saved_comparison_row(row) for row in rows])


@_route("/api/saved-comparisons", methods=["POST"])
def create_saved_comparison():
    data = request.get_json(silent=True) or {}
    scope = str(data.get("scope") or "").strip().lower()
    if scope not in _SAVED_COMPARISON_SCOPES:
        return jsonify(error="unknown scope"), 400
    fields, error = _saved_comparison_fields(data)
    if error:
        return jsonify(error=error), 400
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    conn = _app.get_connection()
    try:
        _ensure_saved_comparisons_table(conn)
        cursor = conn.execute(
            """INSERT INTO saved_comparisons
                   (scope, name, symbols, metric, settings, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (scope, fields["name"], fields["symbols"], fields["metric"],
             fields["settings"], now, now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM saved_comparisons WHERE id = ?", (cursor.lastrowid,),
        ).fetchone()
    finally:
        conn.close()
    return jsonify(item=_saved_comparison_row(row)), 201


@_route("/api/saved-comparisons/<int:comparison_id>", methods=["PUT"])
def update_saved_comparison(comparison_id):
    data = request.get_json(silent=True) or {}
    fields, error = _saved_comparison_fields(data, partial=True)
    if error:
        return jsonify(error=error), 400
    if not fields:
        return jsonify(error="nothing to update"), 400
    fields["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    assignments = ", ".join(f"{column} = ?" for column in fields)
    conn = _app.get_connection()
    try:
        _ensure_saved_comparisons_table(conn)
        cursor = conn.execute(
            f"UPDATE saved_comparisons SET {assignments} WHERE id = ?",
            (*fields.values(), comparison_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify(error="saved comparison not found"), 404
        row = conn.execute(
            "SELECT * FROM saved_comparisons WHERE id = ?", (comparison_id,),
        ).fetchone()
    finally:
        conn.close()
    return jsonify(item=_saved_comparison_row(row))


@_route("/api/saved-comparisons/<int:comparison_id>", methods=["DELETE"])
def delete_saved_comparison(comparison_id):
    conn = _app.get_connection()
    try:
        _ensure_saved_comparisons_table(conn)
        cursor = conn.execute("DELETE FROM saved_comparisons WHERE id = ?", (comparison_id,))
        conn.commit()
    finally:
        conn.close()
    if cursor.rowcount == 0:
        return jsonify(error="saved comparison not found"), 404
    return jsonify(ok=True)


def _chart_export_cell(value):
    """Spreadsheet value for one exported chart cell: date, number or text."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else None
    text = str(value)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.datetime.strptime(text, fmt)
            return parsed if fmt.endswith("%M") else parsed.date()
        except ValueError:
            continue
    return text


@_route("/api/export/chart-xlsx", methods=["POST"])
def export_chart_xlsx():
    """Turn a chart's plotted data into an .xlsx workbook.

    The comparer charts build their table client-side (it is exactly what is
    drawn); this only writes it out, since the browser has no Excel writer.
    """
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    data = request.get_json(silent=True) or {}
    columns = [str(c)[:120] for c in (data.get("columns") or [])][:200]
    rows = data.get("rows") or []
    if not columns or not isinstance(rows, list):
        return jsonify(error="columns and rows are required"), 400
    if len(rows) > 250000:
        return jsonify(error="too many rows"), 400
    sheet_name = re.sub(r"[\[\]\*\?/\\:]", " ", str(data.get("sheet") or "Chart Data")).strip()[:31] or "Chart Data"
    filename = re.sub(r"[^A-Za-z0-9._ -]+", "-", str(data.get("filename") or "chart-data")).strip(" .-") or "chart-data"
    if not filename.lower().endswith(".xlsx"):
        filename += ".xlsx"

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    ws.append(columns)
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
    for row in rows:
        if not isinstance(row, (list, tuple)):
            continue
        ws.append([_chart_export_cell(value) for value in list(row)[:len(columns)]])
    number_format = str(data.get("number_format") or "#,##0.00")[:40]
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, datetime.datetime):
                cell.number_format = "yyyy-mm-dd hh:mm"
            elif isinstance(cell.value, datetime.date):
                cell.number_format = "yyyy-mm-dd"
            elif isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                cell.number_format = number_format
    for index, header in enumerate(columns, 1):
        ws.column_dimensions[get_column_letter(index)].width = max(len(header) + 2, 14)
    ws.freeze_panes = "B2"

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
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
