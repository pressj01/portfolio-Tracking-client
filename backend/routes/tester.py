"""Portfolio Tester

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




@_route("/api/portfolio-tester/actual-earliest-date", methods=["GET"])
def portfolio_tester_actual_earliest_date():
    """Cheapest possible answer to "how far back can Actual history go".

    Mirrors the fallback order _build_transaction_aware_portfolio_series uses
    (transaction date, then purchase date, then import date) without paying
    for a Yahoo download or a full replay, so the frontend can default the
    Start field to a date that will not immediately trip the range-adjusted
    warning on an ordinary page load.
    """
    _, profile_ids = _app.get_profile_filter()
    requested_tickers = {
        _app._accounting_symbol_for_ticker(t)
        for t in (request.args.get("tickers") or "").split(",")
        if t.strip()
    }
    conn = _app.get_connection()
    try:
        position_profile_ids = _app._tracker_position_profile_ids(conn, profile_ids)
        placeholders = ",".join("?" * len(position_profile_ids))
        holding_rows = conn.execute(
            f"""SELECT ticker, profile_id, purchase_date, import_date
                  FROM all_account_info
                 WHERE COALESCE(quantity, 0) > 0
                   AND profile_id IN ({placeholders})""",
            position_profile_ids,
        ).fetchall()
        txn_min_rows = conn.execute(
            f"""SELECT ticker, profile_id, MIN(transaction_date) AS earliest
                  FROM transactions
                 WHERE profile_id IN ({placeholders})
                   AND transaction_date IS NOT NULL
              GROUP BY ticker, profile_id""",
            position_profile_ids,
        ).fetchall()
    finally:
        conn.close()

    txn_min_by_position = {
        (row["profile_id"], _app._accounting_symbol_for_ticker(row["ticker"])): row["earliest"]
        for row in txn_min_rows
    }

    earliest = None
    for row in holding_rows:
        accounting_ticker = _app._accounting_symbol_for_ticker(row["ticker"])
        if requested_tickers and accounting_ticker not in requested_tickers:
            continue
        position_key = (row["profile_id"], accounting_ticker)
        effective_date = (
            txn_min_by_position.get(position_key)
            or row["purchase_date"]
            or row["import_date"]
        )
        if effective_date and (earliest is None or effective_date < earliest):
            earliest = effective_date

    return jsonify({"earliest_date": (earliest or "")[:10] or None})


@_route("/api/portfolio-tester/holdings", methods=["GET"])
def portfolio_tester_holdings():
    """Return the user's current holdings with user-defined category names
    (from the Categories page) for filtered loading."""
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"""SELECT ticker,
                   SUM(COALESCE(current_value, 0)) AS current_value
              FROM all_account_info
             WHERE profile_id IN ({placeholders})
               AND current_value IS NOT NULL
               AND current_value > 0
          GROUP BY ticker
          ORDER BY current_value DESC""",
        pids,
    ).fetchall()

    cat_rows = conn.execute(
        f"""SELECT tc.ticker, c.name
              FROM ticker_categories tc
              JOIN categories c ON c.id = tc.category_id
             WHERE tc.profile_id IN ({placeholders})
               AND c.profile_id IN ({placeholders})""",
        pids + pids,
    ).fetchall()
    conn.close()

    cats_by_ticker = {}
    for r in cat_rows:
        cats_by_ticker.setdefault(r["ticker"], []).append(r["name"])

    total = sum((r["current_value"] or 0) for r in rows) or 1.0
    out = [{
        "ticker": r["ticker"],
        "current_value": float(r["current_value"] or 0),
        "weight": float(r["current_value"] or 0) / total,
        "categories": sorted(set(cats_by_ticker.get(r["ticker"], []))),
    } for r in rows]
    all_cats = sorted({name for names in cats_by_ticker.values() for name in names})
    return jsonify({"holdings": out, "categories": all_cats})


@_route("/api/portfolio-tester/all-accounts-holdings", methods=["GET"])
def portfolio_tester_all_accounts_holdings():
    """Every ticker held anywhere across the user's visible accounts, regardless
    of which profile or aggregate is currently selected in the top nav.

    Lets either portfolio draw candidates from outside whatever single account
    is currently selected up top, e.g. picking a ticker that only lives in
    Etrade IRA while viewing the Owner rollup.

    Only positions_managed=1 profiles are queried. Rollups like Owner
    (positions_managed=0) hold a materialized copy of their members' rows for
    display convenience, not an independent import — including them would
    double-count every ticker their members already hold and list "Owner"
    as a phantom account alongside the real ones.
    """
    conn = _app.get_connection()
    try:
        profile_rows = conn.execute(
            """SELECT id, name FROM profiles
                WHERE COALESCE(hidden_from_selector, 0) = 0
                  AND positions_managed = 1"""
        ).fetchall()
        profile_names = {row["id"]: row["name"] for row in profile_rows}
        profile_ids = list(profile_names.keys())
        if not profile_ids:
            return jsonify({"holdings": [], "categories": []})
        placeholders = ",".join("?" * len(profile_ids))
        rows = conn.execute(
            f"""SELECT ticker, profile_id, SUM(COALESCE(current_value, 0)) AS current_value
                  FROM all_account_info
                 WHERE profile_id IN ({placeholders})
                   AND current_value IS NOT NULL
                   AND current_value > 0
              GROUP BY ticker, profile_id""",
            profile_ids,
        ).fetchall()
        cat_rows = conn.execute(
            f"""SELECT tc.ticker, c.name
                  FROM ticker_categories tc
                  JOIN categories c ON c.id = tc.category_id
                 WHERE tc.profile_id IN ({placeholders})
                   AND c.profile_id IN ({placeholders})""",
            profile_ids + profile_ids,
        ).fetchall()
    finally:
        conn.close()

    by_ticker = {}
    for r in rows:
        entry = by_ticker.setdefault(r["ticker"], {"current_value": 0.0, "accounts": set()})
        entry["current_value"] += float(r["current_value"] or 0)
        entry["accounts"].add(profile_names.get(r["profile_id"], "?"))

    cats_by_ticker = {}
    for r in cat_rows:
        cats_by_ticker.setdefault(r["ticker"], []).append(r["name"])

    total = sum(entry["current_value"] for entry in by_ticker.values()) or 1.0
    out = [{
        "ticker": ticker,
        "current_value": entry["current_value"],
        "weight": entry["current_value"] / total,
        "accounts": sorted(entry["accounts"]),
        "categories": sorted(set(cats_by_ticker.get(ticker, []))),
    } for ticker, entry in by_ticker.items()]
    out.sort(key=lambda row: -row["current_value"])
    all_cats = sorted({name for names in cats_by_ticker.values() for name in names})
    return jsonify({"holdings": out, "categories": all_cats})


@_route("/api/portfolio-tester/run", methods=["POST"])
def portfolio_tester_run():
    from portfolio_tester import run_backtest, MAX_TICKERS_PER_PORTFOLIO, MAX_YEARS
    data = request.get_json(force=True, silent=True) or {}

    portfolios = data.get("portfolios") or []
    if len(portfolios) < 1 or len(portfolios) > 2:
        return jsonify(error="Provide 1 or 2 portfolios."), 400

    start = data.get("start")
    end = data.get("end")
    if not start or not end:
        return jsonify(error="start and end dates are required."), 400

    initial = float(data.get("initial", 10000))
    include_div = bool(data.get("include_div", True))
    reinvest_div = bool(data.get("reinvest_div", True))
    rebalance = (data.get("rebalance") or "none").lower()

    actual_requested = [
        portfolio
        for portfolio in portfolios
        if str(portfolio.get("source") or "hypothetical").strip().lower() == "actual"
    ]
    if len(actual_requested) > 1:
        return jsonify(error="Choose actual transaction-aware history for only one portfolio."), 400

    # Income-mode controls. distribution_policy, when supplied, is the canonical
    # control and overrides include_div/reinvest_div; otherwise the legacy flags
    # win so existing callers behave identically.
    spend_income = bool(data.get("spend_income", False))
    policy = (data.get("distribution_policy") or "").strip().lower()
    if policy == "exclude":
        include_div = False
    elif policy == "reinvest":
        include_div, reinvest_div, spend_income = True, True, False
    elif policy in ("spend", "spend_target"):
        include_div, reinvest_div, spend_income = True, False, True

    def _as_fraction(v):
        """Accept either a fraction (0.25) or a percentage (25); clamp to [0,1]."""
        x = float(v or 0)
        if x > 1:
            x = x / 100.0
        return min(max(x, 0.0), 1.0)

    # Blended distribution tax rate.
    tax_rate = _as_fraction(data.get("tax_rate", 0))

    # Target-income spending: withdraw_rate (fraction of initial per year) with
    # surplus reinvested / shortfall sold. 0 = spend all distributions. Only the
    # spend_target policy turns it on.
    withdraw_rate = _as_fraction(data.get("withdraw_rate", 0)) if policy == "spend_target" else 0.0
    withdraw_inflation = _as_fraction(data.get("withdraw_inflation", 0))

    equal_withdrawal = bool(data.get("equal_withdrawal", False))

    # Respect explicit include_benchmark=false so the user can compare A vs B only.
    # Default to True for backward compatibility.
    include_benchmark = data.get("include_benchmark", True)
    if include_benchmark:
        benchmark = (data.get("benchmark") or "SPY").strip().upper() or None
    else:
        benchmark = None

    try:
        server_portfolios = []
        if actual_requested:
            if spend_income or not include_div or not reinvest_div:
                return jsonify(error=(
                    "Actual transaction-aware history is available in Growth mode "
                    "with dividends included and reinvested."
                )), 400
            _, profile_ids = _app.get_profile_filter()
            actual_history = _app._portfolio_tester_actual_history(
                profile_ids,
                start,
                end,
                selected_tickers=actual_requested[0].get("actual_tickers") or [],
            )
            comparison_start = actual_history.get("actual_start_date") or start
            comparison_end = actual_history.get("actual_end_date") or end
        else:
            actual_history = None
            comparison_start = start
            comparison_end = end

        for portfolio in portfolios:
            source = str(portfolio.get("source") or "hypothetical").strip().lower()
            if source == "actual":
                server_portfolios.append({
                    "name": str(portfolio.get("name") or "Actual Portfolio"),
                    "source": "actual",
                    "holdings": [],
                    "history": actual_history,
                })
            else:
                server_portfolios.append({
                    "name": str(portfolio.get("name") or "Hypothetical Portfolio"),
                    "source": "hypothetical",
                    "holdings": portfolio.get("holdings") or [],
                })

        result = run_backtest(
            portfolios=server_portfolios,
            benchmark=benchmark,
            start=comparison_start, end=comparison_end,
            initial=initial,
            include_div=include_div,
            reinvest_div=reinvest_div,
            rebalance=rebalance,
            tax_rate=tax_rate,
            spend_income=spend_income,
            equal_withdrawal=equal_withdrawal,
            withdraw_rate=withdraw_rate,
            withdraw_inflation=withdraw_inflation,
        )
        if actual_requested:
            result["requested_start"] = start
            result["requested_end"] = end
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=f"Backtest failed: {e}"), 500

    return jsonify(result)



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
