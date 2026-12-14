"""Distribution Comparison

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
from flask import send_file
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Distribution Comparison ────────────────────────────────────────────────────

@_route("/api/distribution-compare/lookup")
def distribution_compare_lookup():
    import yfinance as yf
    import warnings
    warnings.filterwarnings("ignore")

    ticker = request.args.get("ticker", "").strip().upper()
    if not ticker:
        return jsonify(error="No ticker provided."), 400

    try:
        t = _app._yf_ticker(ticker)
        hist = t.history(period="1y", auto_adjust=False, actions=True)
    except Exception as e:
        return jsonify(error=f"Failed to fetch data for {ticker}: {str(e)}"), 400

    if hist is None or hist.empty:
        return jsonify(error=f"No data found for {ticker}."), 404

    close = hist["Close"].dropna()
    if close.empty:
        return jsonify(error=f"No price data for {ticker}."), 404

    current_price = float(close.iloc[-1])
    divs = hist["Dividends"] if "Dividends" in hist.columns else pd.Series(0.0, index=hist.index)
    ttm_divs = float(divs.sum())
    ttm_yield = ttm_divs / current_price if current_price > 0 else 0.0
    yield_found = ttm_divs > 0

    return jsonify(
        ticker=ticker,
        price=round(current_price, 4),
        ttm_yield=round(ttm_yield * 100, 8),
        yield_found=yield_found,
    )


@_route("/api/distribution-compare/run", methods=["POST"])
def distribution_compare_run():
    import traceback as _tb
    try:
        result = _app._distribution_compare_compute()
        if isinstance(result, dict) and "error" in result:
            return jsonify(error=result["error"])
        return jsonify(**result)
    except Exception as _e:
        return jsonify(error=f"Server error: {str(_e)}", detail=_tb.format_exc())


@_route("/api/distribution-compare/export", methods=["POST"])
def distribution_compare_export():
    import traceback as _tb
    try:
        return _distribution_compare_export_inner()
    except Exception as _e:
        return jsonify(error=f"Server error: {str(_e)}")


def _distribution_compare_export_inner():
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, numbers

    result_data = _app._distribution_compare_compute()
    if isinstance(result_data, dict) and "error" in result_data:
        return jsonify(error=result_data["error"])

    wb = Workbook()
    # Summary sheet
    ws = wb.active
    ws.title = "Summary"
    header_font = Font(bold=True)
    ws.cell(row=1, column=1, value="Distribution Comparison Summary").font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=f"Comparison Type: {result_data.get('comparison_type', '')}")
    ws.cell(row=3, column=1, value=f"Cash Wedge Initial: ${result_data.get('cash_wedge_initial', 0):,.2f}")

    summary_row = 5
    summary_headers = ["Metric", "Fund A", "Fund B"]
    if "fund_c" in result_data:
        summary_headers.append("Fund C")
    for ci, h in enumerate(summary_headers, 1):
        ws.cell(row=summary_row, column=ci, value=h).font = header_font

    fund_keys = ["fund_a", "fund_b"]
    if "fund_c" in result_data:
        fund_keys.append("fund_c")

    metrics = [
        ("Ticker", "ticker"),
        ("Role", "role"),
        ("Investment", "investment"),
        ("Initial Shares", "initial_shares"),
        ("Final Portfolio", "final_portfolio"),
        ("Final Withdrawn", "final_withdrawn"),
        ("Final Distributions", "final_distributions"),
        ("Final Total", "final_total"),
        ("Depleted", "depleted"),
    ]
    for mi, (metric_label, metric_key) in enumerate(metrics):
        row_num = summary_row + 1 + mi
        ws.cell(row=row_num, column=1, value=metric_label)
        for fi, fk in enumerate(fund_keys):
            if fk in result_data:
                val = result_data[fk].get(metric_key, "")
                ws.cell(row=row_num, column=2 + fi, value=val)

    # Fund detail sheets
    for fund_key in fund_keys:
        if fund_key not in result_data:
            continue
        fund = result_data[fund_key]
        ws_f = wb.create_sheet(title=f"{fund['ticker']} Detail")
        headers = ["Month", "Price", "Shares", "Portfolio", "Dist/Share", "Income",
                    "Withdrawal", "Excess", "Shares +/-", "Growth", "Cum Income",
                    "ROI ($)", "ROI (%)"]
        if fund.get("has_cash_wedge"):
            headers.insert(7, "CW Drawn")
            headers.insert(8, "CW Balance")
        if fund.get("drip") is False:
            headers.append("Cash Accumulated")
        for ci, h in enumerate(headers, 1):
            ws_f.cell(row=1, column=ci, value=h).font = header_font
        months = result_data.get("months", [])
        for ri, row in enumerate(fund["monthly_rows"], 2):
            vals = [months[ri - 2] if ri - 2 < len(months) else "",
                    row["price"], row["shares"], row["portfolio"],
                    row["dist_per_share"], row["income"], row["withdrawal"]]
            if fund.get("has_cash_wedge"):
                vals.extend([row.get("wedge_drawn", 0), row.get("wedge_bal", 0)])
            vals.extend([row["excess"], row["shares_delta"], row["growth"],
                         row["cum_income"], row["roi_dollar"], row["roi_pct"]])
            if fund.get("drip") is False:
                vals.append(row.get("cash_accumulated", 0))
            for ci, v in enumerate(vals, 1):
                ws_f.cell(row=ri, column=ci, value=v)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name="distribution_comparison.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")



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
