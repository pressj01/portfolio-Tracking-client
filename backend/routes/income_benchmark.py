"""Income Benchmark

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator



INCOME_BUCKET_BY_PILLAR = {
    "BDC": "BDCs",
    "GS": "Commodities / Gold & Silver",
    "CEF": "CEFs",
    "REIT": "REITs / Real Estate",
    "HA": "Covered Call / Options Income",
    "J": "Covered Call / Options Income",
    "B": "Covered Call / Options Income",
    "A": "Dividend Growth",
    "G": "Dividend Growth",
}

INCOME_BUCKET_KEYWORDS = {
    "Covered Call / Options Income": [
        "covered call", "option income", "premium income", "buy-write",
        "buywrite", "options-based", "nasdaq premium", "s&p 500 premium",
        "high income etf", "high income fund",
        "yieldmax", "tappalpha", "defiance", "kurv", "roundhill",
        "neos", "boosted", "growth and da", "growth & daily",
        "equity premium income", "enhanced div",
        "lift etf", "leveraged",
    ],
    "BDCs": [
        "business development", "bdc", "direct lending",
    ],
    "CEFs": [
        "closed-end", "closed end", "adams diversified", "adams natural",
        "blackrock science", "reaves utility", "saba closed",
        "cohen steers", "aberdeen", "abrdn",
        " cf", " cef",
    ],
    "REITs / Real Estate": [
        "real estate", "reit", "mortgage", "rlty", "iyri",
    ],
    "Preferred Stock / Credit": [
        "preferred", "pfd", "pffa", "pff ",
        "senior secured", "high yield bond",
        "floating rate", "bank loan", "leveraged loan",
    ],
    "Dividend Growth": [
        "dividend growth", "dividend appreciation", "aristocrat",
        "dividend achiever", "quality dividend",
    ],
    "Commodities / Gold & Silver": [
        "gold", "silver", "commodity", "mining", "precious metal",
        "energy", "oil", "natural gas", "copper", "mlp",
    ],
    "Bonds / Fixed Income": [
        "treasury", "bond", "fixed income", "aggregate bond",
        "investment grade", "tips", "municipal", "clo",
        "tbll", "t-bill", "credit",
    ],
}


@_route("/api/macro/income-benchmark", methods=["POST"])
def macro_income_benchmark():
    """Compare portfolio allocation against an income-focused benchmark."""
    import math

    def _safe(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
        except (TypeError, ValueError):
            return None

    _, pids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(pids))
    conn = _app.get_connection()
    rows = conn.execute(
        f"SELECT ticker, description, classification_type, "
        f"current_value, approx_monthly_income, current_annual_yield, quantity "
        f"FROM all_account_info "
        f"WHERE profile_id IN ({placeholders}) AND IFNULL(quantity, 0) > 0",
        pids,
    ).fetchall()

    # Load income bucket overrides
    inc_ovr_rows = conn.execute(
        f"SELECT ticker, bucket FROM income_overrides WHERE profile_id IN ({placeholders})",
        pids,
    ).fetchall()
    conn.close()
    income_overrides = {r["ticker"]: r["bucket"] for r in inc_ovr_rows}

    if not rows:
        return jsonify(error="No holdings found.")

    # Aggregate by ticker across profiles
    holdings = {}
    for r in rows:
        t = r["ticker"]
        if t not in holdings:
            holdings[t] = {
                "ticker": t,
                "description": r["description"] or "",
                "classification_type": r["classification_type"] or "",
                "current_value": 0, "monthly_income": 0, "quantity": 0,
            }
        holdings[t]["current_value"] += float(r["current_value"] or 0)
        holdings[t]["monthly_income"] += float(r["approx_monthly_income"] or 0)
        holdings[t]["quantity"] += float(r["quantity"] or 0)

    total_value = sum(h["current_value"] for h in holdings.values())
    total_monthly = sum(h["monthly_income"] for h in holdings.values())
    if total_value <= 0:
        return jsonify(error="Portfolio has no value.")

    # Load targets (custom or defaults)
    targets = _app._load_income_targets(pids)

    # Classify each holding into a bucket
    buckets = {name: {"value": 0, "monthly_income": 0, "quantity": 0, "tickers": []}
               for name in list(targets.keys()) + ["Unclassified"]}

    holdings_detail = []
    excluded_value = 0.0
    for h in holdings.values():
        bucket = _app._get_income_bucket(h["ticker"], h["classification_type"], h["description"], overrides=income_overrides)
        cv = h["current_value"]
        mi = h["monthly_income"]
        qty = h["quantity"]
        yld = (mi * 12 / cv * 100) if cv > 0 else 0
        is_overridden = h["ticker"] in income_overrides

        if bucket == "Excluded":
            excluded_value += cv
        elif bucket not in buckets:
            bucket = "Unclassified"
        if bucket != "Excluded":
            buckets[bucket]["value"] += cv
            buckets[bucket]["monthly_income"] += mi
            buckets[bucket]["quantity"] += qty
            buckets[bucket]["tickers"].append(h["ticker"])

        holdings_detail.append({
            "ticker": h["ticker"],
            "description": h["description"],
            "bucket": bucket,
            "current_value": _safe(cv),
            "pct_of_portfolio": _safe(cv / total_value * 100),
            "monthly_income": _safe(mi),
            "annual_yield": _safe(yld),
            "quantity": _safe(qty),
            "is_overridden": is_overridden,
        })

    # Build comparison table
    comparison = []
    for bucket_name, target_pct in targets.items():
        data = buckets.get(bucket_name, {"value": 0, "monthly_income": 0, "tickers": []})
        actual_pct = data["value"] / total_value * 100 if total_value > 0 else 0
        diff_pct = actual_pct - target_pct
        target_value = total_value * target_pct / 100
        gap_dollars = target_value - data["value"]
        bucket_yield = (data["monthly_income"] * 12 / data["value"] * 100) if data["value"] > 0 else 0

        comparison.append({
            "bucket": bucket_name,
            "target_pct": target_pct,
            "actual_pct": _safe(actual_pct),
            "diff_pct": _safe(diff_pct),
            "actual_value": _safe(data["value"]),
            "target_value": _safe(target_value),
            "gap_dollars": _safe(gap_dollars),
            "monthly_income": _safe(data["monthly_income"]),
            "bucket_yield": _safe(bucket_yield),
            "quantity": _safe(data["quantity"]),
            "tickers": data["tickers"],
        })

    # Unclassified
    unclass = buckets.get("Unclassified", {"value": 0, "monthly_income": 0, "tickers": []})
    unclassified_pct = unclass["value"] / total_value * 100 if total_value > 0 else 0

    # Portfolio-level metrics
    blended_yield = (total_monthly * 12 / total_value * 100) if total_value > 0 else 0
    # Diversification score: 1 - HHI (Herfindahl index). Higher = more diversified.
    bucket_shares = [(b["actual_pct"] or 0) / 100 for b in comparison if (b["actual_pct"] or 0) > 0]
    hhi = sum(s ** 2 for s in bucket_shares)
    diversification_score = round((1 - hhi) * 100)

    return jsonify(
        comparison=comparison,
        holdings_detail=holdings_detail,
        summary={
            "total_value": _safe(total_value),
            "total_monthly_income": _safe(total_monthly),
            "total_annual_income": _safe(total_monthly * 12),
            "blended_yield": _safe(blended_yield),
            "diversification_score": diversification_score,
        },
        unclassified_pct=_safe(unclassified_pct),
        unclassified_tickers=unclass["tickers"],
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
