"""Portfolio Builder Analyze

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


# ── Portfolio Builder Analyze ────────────────────────────────────────────────
#
# A model portfolio is graded exactly the way Dashboard grades a real one
# (portfolio_summary_data): the same calendar windows, the same window-scaled
# observation floor, the same rule for which holdings carry a grade, and the
# same portfolio return frame, in which a holding that starts trading inside
# the window counts as cash (0% return) until its first quote. Dashboard does
# not put NAV Health into the portfolio grade, so neither does the Builder.
# The Builder used to: from total-return prices, which made the factor read
# "no erosion" for nearly every fund and nudged every grade upward.

_BUILDER_PERIOD_KEYS = {"1m", "3m", "6m", "ytd", "1y", "2y", "3y", "5y", "10y", "max"}
_BUILDER_PERIOD_ALIASES = {"1mo": "1m", "3mo": "3m", "6mo": "6m", "all": "max"}


def _builder_period_range(period):
    """Dashboard's window for a Builder period key, defaulting to 1Y."""
    key = str(period or "1y").strip().lower()
    key = _BUILDER_PERIOD_ALIASES.get(key, key)
    if key not in _BUILDER_PERIOD_KEYS:
        key = "1y"
    if key == "max":
        # A model has no first trade for "All" to start from. Download the full
        # history; _builder_analyze_holdings cuts it to the holdings' common
        # history so no holding sits in the grade as decades of cash.
        period_range = dict(_app._resolve_total_return_period("all"))
        period_range.update({"key": "max", "label": "Max (common history)"})
        return period_range
    return _app._resolve_total_return_period(key)


def _builder_sample_positions(length, limit=400, keep=()):
    """Chart positions: an even stride, the last point, and any that must show.

    A plain stride can skip the trough, and then the drawdown chart's lowest
    point disagrees with the Max Drawdown the grade reports.
    """
    if length <= limit:
        return list(range(length))
    step = max(1, length // limit)
    picks = set(range(0, length, step))
    picks.add(length - 1)
    picks.update(i for i in keep if 0 <= i < length)
    return sorted(picks)


@_route("/api/builder/portfolios/<int:port_id>/analyze", methods=["POST"])
def builder_analyze(port_id):
    result, failure = _app._builder_run_analysis(port_id, request.get_json(silent=True) or {})
    if failure:
        return jsonify({"error": failure[0]}), failure[1]
    return jsonify(result)


@_route("/api/builder/portfolios/<int:port_id>/optimize", methods=["POST"])
def builder_optimize(port_id):
    """Re-weight the model for score, drawdown, beta, or total return.

    Returns suggested dollar amounts (total invested unchanged for graded
    holdings). The client applies them with PUT holdings and can undo.
    """
    import numpy as np
    from grading import (
        BUILDER_OPTIMIZE_OBJECTIVES,
        min_observations_for_window, optimize_portfolio_weights,
        portfolio_returns_frame,
    )

    data = request.get_json(silent=True) or {}
    objective = str(data.get("objective") or "").strip()
    if objective not in BUILDER_OPTIMIZE_OBJECTIVES:
        return jsonify({
            "error": "objective must be one of: " + ", ".join(sorted(BUILDER_OPTIMIZE_OBJECTIVES)),
        }), 400

    grading_settings, benchmark, period_range = _app._builder_request_options(data)
    conn = _app.get_connection()
    try:
        port = _app._builder_portfolio_row(conn, port_id)
        if port is None:
            return jsonify({"error": "Portfolio not found"}), 404
        holdings = _app._builder_load_holdings(conn, port_id)
        targets = _app._builder_targets(conn, port_id)
        max_weight = targets.get("max_weight_pct")
    finally:
        conn.close()
    if not holdings:
        return jsonify({"error": "No holdings in this portfolio"}), 400

    tickers = [h["ticker"] for h in holdings]
    try:
        adjusted, price = _app._builder_price_frames([*tickers, benchmark], period_range)
    except Exception as e:
        return jsonify({"error": f"Price download failed: {e}"}), 502
    if adjusted.empty:
        return jsonify({"error": _app._BUILDER_NO_PRICES}), 503

    yields = _app._builder_yields(tickers, _app._builder_last_prices(adjusted, price, tickers))
    analysis = _app._builder_analyze_holdings(
        holdings, adjusted, price, benchmark, period_range, grading_settings, yields)
    graded_rows = [h for h in analysis["holdings"] if h.get("graded") and h.get("dollar_amount", 0) > 0]
    if len(graded_rows) < 2:
        return jsonify({"error": "Need at least two graded holdings to re-weight."}), 400

    graded = [h["ticker"] for h in graded_rows]
    amounts = {h["ticker"]: float(h["dollar_amount"]) for h in graded_rows}
    graded_total = sum(amounts.values())
    returns_df = portfolio_returns_frame(adjusted[graded])
    window_observations = max(len(adjusted.index) - 1, 0)
    min_obs = min_observations_for_window(window_observations)
    if min_obs is None:
        return jsonify({"error": "The grade window is too short to optimize."}), 400

    bench_close = adjusted[benchmark].dropna() if benchmark in adjusted.columns else None
    bench_ret = (
        bench_close.pct_change().dropna()
        if bench_close is not None and len(bench_close) > 1 else None
    )
    weights = np.array([amounts[t] for t in graded], dtype=float)
    cap = (float(max_weight) / 100.0) if max_weight and float(max_weight) > 0 else 0.40
    cap = max(0.05, min(cap, 1.0))

    found = optimize_portfolio_weights(
        returns_df, weights, bench_ret, objective,
        max_weight=cap, min_obs=min_obs, grading_settings=grading_settings,
    )
    if found is None:
        return jsonify({"error": "Could not optimize this mix."}), 400

    new_amounts = {
        t: round(float(found["weights"][i]) * graded_total, 2)
        for i, t in enumerate(graded)
    }
    # Keep ungraded / unpriced holdings at their current dollars.
    apply_holdings = []
    for h in holdings:
        ticker = h["ticker"]
        if ticker in new_amounts:
            apply_holdings.append({"ticker": ticker, "dollar_amount": max(new_amounts[ticker], 0.01)})
        else:
            apply_holdings.append({"ticker": ticker, "dollar_amount": round(float(h["dollar_amount"]), 2)})

    start_m = found.get("start_metrics") or {}
    after_m = found.get("metrics") or {}

    def _metric_payload(m):
        if not m:
            return None
        return {
            "score": m.get("shown_score"),
            "grade": m.get("grade"),
            "total_return_pct": _app._builder_finite(m.get("total_return_pct")),
            "max_drawdown": m.get("max_drawdown"),
            "beta": m.get("beta"),
            "up_capture": m.get("up_capture"),
        }

    return jsonify({
        "objective": objective,
        "improved": bool(found.get("improved")),
        "stopped": found.get("stopped"),
        "iterations": found.get("iterations"),
        "holdings": apply_holdings,
        "before": _metric_payload(start_m),
        "after": _metric_payload(after_m),
        "max_weight_pct": round(cap * 100, 2),
        "period_key": period_range["key"],
        "benchmark": benchmark,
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
