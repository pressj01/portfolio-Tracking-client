"""Dividends

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Dividends ──────────────────────────────────────────────────────────────────

@_route("/api/dividends", methods=["GET"])
def list_dividends():
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"""SELECT ticker, profile_id, div_frequency, reinvest, ex_div_date,
                   div AS div_per_share, dividend_paid, estim_payment_per_year,
                   approx_monthly_income, annual_yield_on_cost, current_annual_yield,
                   ytd_divs, total_divs_received, paid_for_itself
              FROM all_account_info
             WHERE profile_id IN ({placeholders})
               AND COALESCE(quantity, 0) > 1e-9
             ORDER BY ticker""",
        pids,
    ).fetchall()
    conn.close()
    return jsonify(_app.rows_to_dicts(rows))


@_route("/api/dividends/<ticker>", methods=["PUT"])
def update_dividend(ticker):
    data = request.get_json()
    ticker = ticker.upper()
    conn = _app.get_connection()

    allowed = [
        "div_frequency", "reinvest", "ex_div_date", "div_per_share",
        "dividend_paid", "estim_payment_per_year", "approx_monthly_income",
        "annual_yield_on_cost", "current_annual_yield",
        "ytd_divs", "total_divs_received", "paid_for_itself",
    ]
    updates = []
    vals = []
    for field in allowed:
        if field in data:
            updates.append(f"{field} = ?")
            vals.append(data[field])

    if not updates:
        conn.close()
        return jsonify({"error": "No fields to update"}), 400

    is_agg, pids = _app.get_profile_filter()
    if is_agg:
        upd_pid = _app._resolve_aggregate_profile(ticker, pids)
    else:
        upd_pid = pids[0]
    mapped = []
    mapped_vals = []
    for clause, value in zip(updates, vals):
        field = clause.split(" = ")[0]
        if field == "div_per_share":
            mapped.append("div = ?")
        else:
            mapped.append(clause)
        mapped_vals.append(value)
    mapped_vals.append(ticker)
    mapped_vals.append(upd_pid)
    conn.execute(
        f"UPDATE all_account_info SET {', '.join(mapped)} WHERE ticker = ? AND profile_id = ?",
        mapped_vals,
    )
    conn.commit()
    conn.close()
    _app.populate_dividends(upd_pid)
    return jsonify({"ticker": ticker, "message": f"{ticker} dividend info updated"})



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
