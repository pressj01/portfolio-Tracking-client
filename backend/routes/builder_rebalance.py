"""Portfolio Builder Rebalance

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


# ── Portfolio Builder Rebalance ────────────────────────────────────────────────

@_route("/api/builder/portfolios/<int:pid>/rebalance", methods=["POST"])
def builder_rebalance(pid):
    data = request.get_json() or {}
    mode = data.get("mode", "income")
    strategy = data.get("strategy", "all_weather")

    targets = _app.get_strategy_targets(strategy, mode)

    # Fetch portfolio holdings
    conn = _app.get_connection()
    if _app._builder_portfolio_row(conn, pid) is None:
        conn.close()
        return jsonify({"error": "Portfolio not found"}), 404
    rows = conn.execute(
        "SELECT ticker, dollar_amount FROM builder_holdings WHERE portfolio_id = ?", (pid,)
    ).fetchall()
    if not rows:
        conn.close()
        return jsonify({"error": "Portfolio has no holdings"}), 400

    port_holdings = [{"ticker": r["ticker"].upper(), "amount": float(r["dollar_amount"] or 0)} for r in rows]
    total_value = sum(h["amount"] for h in port_holdings)
    if total_value <= 0:
        conn.close()
        return jsonify({"error": "Portfolio total value is zero"}), 400

    # Build ETF → asset class lookup
    etf_to_class = {}
    for slot in targets:
        for etf in slot["etfs"]:
            etf_to_class[etf.upper()] = slot["asset_class"]

    # Classify holdings
    class_holdings = {slot["asset_class"]: [] for slot in targets}
    unclassified = []
    for h in port_holdings:
        ac = etf_to_class.get(h["ticker"])
        if ac:
            class_holdings[ac].append(h)
        else:
            unclassified.append(h)

    # Get user's real holdings for suggesting new ETFs
    _, r_pids = _app.get_profile_filter()
    r_ph = ",".join("?" * len(r_pids))
    existing = conn.execute(
        f"""SELECT ticker, SUM(current_value) as current_value
              FROM all_account_info
             WHERE profile_id IN ({r_ph})
               AND COALESCE(quantity, 0) > 1e-9
             GROUP BY ticker""",
        r_pids,
    ).fetchall()
    conn.close()
    existing_map = {r["ticker"].upper(): float(r["current_value"] or 0) for r in existing}

    suggestions = []
    for slot in targets:
        ac = slot["asset_class"]
        current_amount = sum(h["amount"] for h in class_holdings[ac])
        current_pct = round(current_amount / total_value * 100, 1)
        target_pct = slot["target_pct"]
        drift_pct = round(current_pct - target_pct, 1)
        target_amount = round(total_value * target_pct / 100, 2)
        change_amount = round(target_amount - current_amount, 2)

        # Direction of the gap between this model portfolio and its template. These
        # codes describe the scenario; the client labels them as example changes to
        # the model, not as trades to place.
        if not class_holdings[ac]:
            action = "add_new"
        elif change_amount > 0:
            action = "buy"
        elif change_amount < 0:
            action = "reduce"
        else:
            action = "on_target"

        # Example ETF for the class: the existing holding in that class, or an auto-selected one
        if class_holdings[ac]:
            suggested = max(class_holdings[ac], key=lambda h: h["amount"])["ticker"]
        else:
            # Same auto-select logic: prefer user's real holdings
            suggested = None
            best_val = -1
            for etf in slot["etfs"]:
                if etf.upper() in existing_map and existing_map[etf.upper()] > best_val:
                    best_val = existing_map[etf.upper()]
                    suggested = etf
            if suggested is None:
                suggested = slot["etfs"][0]

        suggestions.append({
            "asset_class": ac,
            "target_pct": target_pct,
            "current_pct": current_pct,
            "drift_pct": drift_pct,
            "current_amount": round(current_amount, 2),
            "target_amount": target_amount,
            "change_amount": change_amount,
            "action": action,
            "holdings": class_holdings[ac],
            "suggested_ticker": suggested,
        })

    # The model the template describes, at today's total value. A class that
    # holds several funds keeps them in their current proportions; setting
    # only the largest one to the class target left the rest on top of it, so
    # the class (and the portfolio) overshot. Holdings outside the template are
    # not part of it, so applying drops them; the page confirms that first.
    apply_amounts = {}
    for s in suggestions:
        held = s["holdings"]
        held_total = sum(h["amount"] for h in held)
        if held and held_total > 0:
            for h in held:
                share = s["target_amount"] * h["amount"] / held_total
                apply_amounts[h["ticker"]] = apply_amounts.get(h["ticker"], 0.0) + share
        else:
            ticker = s["suggested_ticker"].upper()
            apply_amounts[ticker] = apply_amounts.get(ticker, 0.0) + s["target_amount"]
    apply_holdings = [
        {"ticker": t, "dollar_amount": round(a, 2)}
        for t, a in apply_amounts.items() if round(a, 2) > 0
    ]

    return jsonify({
        "total_value": round(total_value, 2),
        "mode": mode,
        "suggestions": suggestions,
        "unclassified": unclassified,
        "apply_holdings": apply_holdings,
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
