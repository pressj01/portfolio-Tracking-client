"""Portfolio Builder Compare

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


# ── Portfolio Builder Compare ────────────────────────────────────────────────

@_route("/api/builder/compare", methods=["POST"])
def builder_compare():
    """Grade several model portfolios over one shared download.

    Each one goes through the same path as Analyze, so a portfolio's grade and
    income here match what its own page shows for the same period.
    """
    data = request.get_json(silent=True) or {}
    grading_settings, benchmark, period_range = _app._builder_request_options(data)
    port_ids = []
    for raw in data.get("portfolio_ids") or []:
        try:
            port_ids.append(int(raw))
        except (TypeError, ValueError):
            continue
    port_ids = list(dict.fromkeys(port_ids))
    if len(port_ids) < 2:
        return jsonify({"error": "Select at least 2 portfolios"}), 400

    portfolios, skipped = [], []
    conn = _app.get_connection()
    try:
        for pid in port_ids:
            port = _app._builder_portfolio_row(conn, pid)
            if port is None:
                continue
            holdings = [h for h in _app._builder_load_holdings(conn, pid) if h["dollar_amount"] > 0]
            if not holdings:
                skipped.append({"id": pid, "name": port["name"], "reason": "has no holdings"})
                continue
            portfolios.append({"id": pid, "name": port["name"], "holdings": holdings})
    finally:
        conn.close()
    if not portfolios:
        return jsonify({"error": "None of the selected portfolios has holdings to compare.",
                        "skipped": skipped}), 400

    tickers = list(dict.fromkeys(h["ticker"] for p in portfolios for h in p["holdings"]))
    try:
        adjusted, price = _app._builder_price_frames([*tickers, benchmark], period_range)
    except Exception as e:
        return jsonify({"error": f"Price download failed: {e}"}), 502
    if adjusted.empty:
        return jsonify({"error": _app._BUILDER_NO_PRICES}), 503
    yields = _app._builder_yields(tickers, _app._builder_last_prices(adjusted, price, tickers))

    results = []
    for p in portfolios:
        analysis = _app._builder_analyze_holdings(
            p["holdings"], adjusted, price, benchmark, period_range, grading_settings, yields)
        pm = analysis["portfolio_metrics"]
        grade = pm.get("grade") or {}
        if not pm.get("n_graded"):
            skipped.append({"id": p["id"], "name": p["name"],
                            "reason": "has no holding with enough price history to grade"})
            continue
        results.append({
            "id": p["id"],
            "name": p["name"],
            "score": grade.get("score"),
            "grade": grade.get("overall"),
            "total_value": pm.get("total_value"),
            "monthly_income": pm.get("est_monthly_income"),
            "annual_income": pm.get("est_annual_income"),
            "yield_pct": pm.get("yield_pct"),
            "total_return_pct": pm.get("total_return_pct"),
            "sharpe": pm.get("sharpe"),
            "sortino": pm.get("sortino"),
            "calmar": pm.get("calmar"),
            "omega": pm.get("omega"),
            "ulcer_index": pm.get("ulcer_index"),
            "max_drawdown": pm.get("max_drawdown"),
            "down_capture": pm.get("down_capture"),
            "capture_ratio": pm.get("capture_ratio"),
            "beta": pm.get("beta"),
            "effective_n": pm.get("effective_n"),
            "diversification_ratio": pm.get("diversification_ratio"),
            "breakdown": {b["category"]: b["score"] for b in grade.get("breakdown") or []},
            "window": analysis["window"],
            "notices": analysis["notices"],
        })

    return jsonify({
        "results": results,
        "skipped": skipped,
        "benchmark": benchmark,
        "period_key": period_range["key"],
        "period_label": period_range["label"],
    })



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
