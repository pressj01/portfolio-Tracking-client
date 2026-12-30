"""Template download

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from datetime import date, datetime
import csv
import io
import os

from flask import Response, jsonify, request, send_file

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


def _wants_csv():
    return str(request.args.get("format", "")).strip().lower() == "csv"


def _csv_cell(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return value


def _sheet_as_csv(xlsx_path, sheet_name, download_name):
    """Serve the data sheet of an Excel template as a CSV download.

    The CSV is built from the shipped workbook so the two formats always carry
    the same headers and sample rows. A CSV holds one sheet only, so the
    Instructions sheet and extra portfolio tabs are left out.
    """
    import openpyxl

    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.worksheets[0]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()
    rows = [r for r in rows if any(v is not None and str(v).strip() != "" for v in r)]
    width = max((max((i + 1 for i, v in enumerate(r) if v is not None), default=0) for r in rows), default=0)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    for row in rows:
        writer.writerow([_csv_cell(v) for v in (row + [None] * width)[:width]])
    # A byte-order mark lets Excel open the file as UTF-8.
    body = "\ufeff" + buf.getvalue()
    return Response(
        body,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={download_name}"},
    )


# The generic templates' column guides come from each Excel template's
# Instructions sheet, so the page shows CSV users the same guide Excel users get.
_GUIDE_TEMPLATES = {
    "positions": ("portfolio_upload_template.xlsx", "create_template"),
    "transactions": ("generic_transactions_template.xlsx", "create_generic_transactions_template"),
}


def _template_guide(xlsx_path):
    """Read an Instructions sheet into {title, intro, columns, notes}.

    The sheet has a header row starting with "Column"; rows above it with one
    filled cell are the title and introduction, rows below it with one filled
    cell are notes, and the other rows below it describe one column each.
    """
    import openpyxl

    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        if "Instructions" not in wb.sheetnames:
            return None
        rows = [
            [str(v).strip() if v is not None else "" for v in row]
            for row in wb["Instructions"].iter_rows(values_only=True)
        ]
    finally:
        wb.close()
    rows = [r for r in rows if any(r)]
    header_idx = next((i for i, r in enumerate(rows) if r and r[0].lower() == "column"), None)
    if header_idx is None:
        return None
    header = [h for h in rows[header_idx] if h]
    lead = [next(v for v in r if v) for r in rows[:header_idx]]
    columns, notes = [], []
    for r in rows[header_idx + 1:]:
        filled = [v for v in r if v]
        if len(filled) == 1:
            notes.append(filled[0])
            continue
        cells = (r + [""] * len(header))[:len(header)]
        columns.append(dict(zip(header, cells)))
    return {
        "title": lead[0] if lead else "",
        "intro": lead[1:],
        "headers": header,
        "columns": columns,
        "notes": notes,
    }


@_route("/api/template/guide/<kind>", methods=["GET"])
def template_column_guide(kind):
    entry = _GUIDE_TEMPLATES.get(kind)
    if entry is None:
        return jsonify({"error": f"No column guide for '{kind}'."}), 404
    filename, creator = entry
    xlsx_path = os.path.join(_app._BACKEND_DIR, "..", "templates", filename)
    if not os.path.exists(xlsx_path):
        import create_template
        getattr(create_template, creator)()
    guide = _template_guide(xlsx_path)
    if guide is None:
        return jsonify({"error": "This template has no Instructions sheet."}), 404
    return jsonify(guide)


# ── Template download ──────────────────────────────────────────────────────────

@_route("/api/template/download", methods=["GET"])
def download_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'portfolio_upload_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_template
        create_template()
    if _wants_csv():
        return _sheet_as_csv(template_path, "Portfolio", "generic_positions_template.csv")
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='generic_positions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/generic-transactions-download", methods=["GET"])
def download_generic_transactions_template():
    template_path = os.path.join(
        _app._BACKEND_DIR,
        '..',
        'templates',
        'generic_transactions_template.xlsx',
    )
    if not os.path.exists(template_path):
        from create_template import create_generic_transactions_template
        create_generic_transactions_template()
    if _wants_csv():
        return _sheet_as_csv(template_path, "Transactions", "generic_transactions_template.csv")
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='generic_transactions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/etrade-download", methods=["GET"])
def download_etrade_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'etrade_positions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_etrade_template
        create_etrade_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='etrade_positions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/schwab-download", methods=["GET"])
def download_schwab_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'schwab_positions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_schwab_template
        create_schwab_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='schwab_positions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/schwab-transactions-download", methods=["GET"])
def download_schwab_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'schwab_transactions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_schwab_transactions_template
        create_schwab_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='schwab_transactions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/snowball-holdings-download", methods=["GET"])
def download_snowball_holdings_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'snowball_holdings_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_snowball_holdings_template
        create_snowball_holdings_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='snowball_holdings_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/etrade-transactions-download", methods=["GET"])
def download_etrade_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'etrade_transactions_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_etrade_transactions_template
        create_etrade_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='etrade_transactions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/fidelity-download", methods=["GET"])
def download_fidelity_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'fidelity_positions_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_fidelity_template
        create_fidelity_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='fidelity_positions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/fidelity-transactions-download", methods=["GET"])
def download_fidelity_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'fidelity_transactions_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_fidelity_transactions_template
        create_fidelity_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='fidelity_transactions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/fidelity-401k-download", methods=["GET"])
def download_fidelity_401k_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'fidelity_401k_history_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_fidelity_401k_template
        create_fidelity_401k_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='fidelity_401k_history_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/robinhood-holdings-download", methods=["GET"])
def download_robinhood_holdings_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'robinhood_holdings_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_robinhood_holdings_template
        create_robinhood_holdings_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='robinhood_holdings_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/robinhood-transactions-download", methods=["GET"])
def download_robinhood_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'robinhood_transactions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_robinhood_transactions_template
        create_robinhood_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='robinhood_transactions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/interactive-brokers-download", methods=["GET"])
def download_interactive_brokers_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'interactive_brokers_positions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_interactive_brokers_template
        create_interactive_brokers_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='interactive_brokers_positions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/interactive-brokers-transactions-download", methods=["GET"])
def download_interactive_brokers_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'interactive_brokers_transactions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_interactive_brokers_transactions_template
        create_interactive_brokers_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='interactive_brokers_transactions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/rbc-holdings-download", methods=["GET"])
def download_rbc_holdings_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'rbc_holdings_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_rbc_holdings_template
        create_rbc_holdings_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='rbc_holdings_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/rbc-activity-download", methods=["GET"])
def download_rbc_activity_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'rbc_activity_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_rbc_activity_template
        create_rbc_activity_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='rbc_activity_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/wells-fargo-positions-download", methods=["GET"])
def download_wells_fargo_positions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'wells_fargo_positions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_wells_fargo_positions_template
        create_wells_fargo_positions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='wells_fargo_positions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/wells-fargo-activity-download", methods=["GET"])
def download_wells_fargo_activity_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'wells_fargo_activity_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_wells_fargo_activity_template
        create_wells_fargo_activity_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='wells_fargo_activity_template.csv',
        mimetype='text/csv',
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
