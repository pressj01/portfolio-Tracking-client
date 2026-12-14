"""Growth / Aggressive Growth Portfolio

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


# ── Growth / Aggressive Growth Portfolio ──────────────────────────────────
# Capital appreciation focused, heavy tech/innovation, minimal income.

GROWTH_TARGETS_INCOME = [
    {"asset_class": "US Large-Cap Growth",     "target_pct": 30.0, "etfs": ["VUG", "SCHG", "IWF", "SPYG"]},
    {"asset_class": "Nasdaq / Tech",           "target_pct": 25.0, "etfs": ["QQQ", "QQQM", "XLK", "VGT"]},
    {"asset_class": "Semiconductors",          "target_pct": 10.0, "etfs": ["SMH", "SOXX", "XSD"]},
    {"asset_class": "Mid-Cap Growth",          "target_pct": 10.0, "etfs": ["VOT", "IJK", "MDYG"]},
    {"asset_class": "Small-Cap Growth",        "target_pct": 5.0,  "etfs": ["VBK", "IJT", "SLYG"]},
    {"asset_class": "International Growth",    "target_pct": 10.0, "etfs": ["VXUS", "VEA", "EFG", "VWO"]},
    {"asset_class": "Bonds / Stability",       "target_pct": 10.0, "etfs": ["BND", "JAAA", "VCSH", "AGG"]},
]

GROWTH_TARGETS_GROWTH = [
    {"asset_class": "US Large-Cap Growth",     "target_pct": 30.0, "etfs": ["VUG", "SCHG", "IWF", "SPYG"]},
    {"asset_class": "Nasdaq / Tech",           "target_pct": 25.0, "etfs": ["QQQ", "QQQM", "XLK", "VGT"]},
    {"asset_class": "Semiconductors",          "target_pct": 15.0, "etfs": ["SMH", "SOXX", "XSD"]},
    {"asset_class": "Innovation / Thematic",   "target_pct": 10.0, "etfs": ["ARKK", "ARKW", "MOON", "KOMP"]},
    {"asset_class": "Mid-Cap Growth",          "target_pct": 10.0, "etfs": ["VOT", "IJK", "MDYG"]},
    {"asset_class": "Small-Cap Growth",        "target_pct": 5.0,  "etfs": ["VBK", "IJT", "SLYG"]},
    {"asset_class": "International Growth",    "target_pct": 5.0,  "etfs": ["EFG", "VWO", "VXUS"]},
]


@_route("/api/builder/all-weather", methods=["POST"])
def builder_all_weather():
    data = request.get_json() or {}
    mode = data.get("mode", "income")
    budget = _app._builder_clean_amount(data.get("budget", 100000))
    if budget is None:
        return jsonify({"error": "Enter a budget greater than zero"}), 400
    strategy = data.get("strategy", "all_weather")
    try:
        funds_per_class = min(int(data.get("funds_per_class", 1)), 4)
    except (TypeError, ValueError):
        funds_per_class = 1
    if funds_per_class < 1:
        funds_per_class = 1

    targets = _app.get_strategy_targets(strategy, mode)

    # Get user's existing holdings for matching
    _, h_pids = _app.get_profile_filter()
    conn = _app.get_connection()
    h_ph = ",".join("?" * len(h_pids))
    existing = conn.execute(
        f"""SELECT ticker, SUM(current_value) as current_value
              FROM all_account_info
             WHERE profile_id IN ({h_ph})
               AND COALESCE(quantity, 0) > 1e-9
             GROUP BY ticker""",
        h_pids,
    ).fetchall()
    conn.close()
    existing_map = {r["ticker"].upper(): float(r["current_value"] or 0) for r in existing}

    allocations = []
    used_tickers = set()  # no duplicate tickers across classes
    for slot in targets:
        candidates = slot["etfs"]
        class_budget = budget * slot["target_pct"] / 100

        # Rank candidates: existing holdings first (by value desc), then remaining
        owned = [(etf, existing_map[etf.upper()]) for etf in candidates if etf.upper() in existing_map]
        owned.sort(key=lambda x: -x[1])
        not_owned = [etf for etf in candidates if etf.upper() not in existing_map]
        ranked = [etf for etf, _ in owned] + not_owned

        # Filter out already-used tickers
        available = [etf for etf in ranked if etf.upper() not in used_tickers]
        n_funds = min(funds_per_class, len(available))
        if n_funds < 1:
            n_funds = 1
            available = ranked[:1]  # fallback: reuse if no alternatives
        per_fund = round(class_budget / n_funds, 2)

        for i in range(n_funds):
            ticker = available[i]
            used_tickers.add(ticker.upper())
            source = "existing" if ticker.upper() in existing_map else "recommended"
            # Last fund gets any rounding remainder
            amt = per_fund if i < n_funds - 1 else round(class_budget - per_fund * (n_funds - 1), 2)
            allocations.append({
                "asset_class": slot["asset_class"],
                "target_pct": round(slot["target_pct"] / n_funds, 2),
                "ticker": ticker,
                "source": source,
                "dollar_amount": amt,
                "candidates": [c for c in candidates if c.upper() not in used_tickers or c.upper() == ticker.upper()],
            })

    return jsonify({"allocations": allocations, "mode": mode, "budget": budget})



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
