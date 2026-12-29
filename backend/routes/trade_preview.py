"""Trade Preview: "How does my account change if I buy this?"

POST /api/trade-preview checks proposed purchases against the portfolio's
saved My Rules and sector exposure, before and after. Income, yield and
concentration are computed in the page from /api/holdings, like the
Replacement Analyzer. Nothing is written except cached sector profiles for
symbols not seen before.
"""

import datetime

from flask import jsonify
from flask import request

import guardrails
import sector_exposure
import trade_preview

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


def _held(conn, pids):
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"""SELECT ticker, profile_id, current_value, approx_monthly_income
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND COALESCE(quantity, 0) > 1e-9""",
        pids,
    ).fetchall()
    return _app.rows_to_dicts(rows)


def _sector_preview(conn, pids, purchases, held_tickers, logger):
    """Sector shares before and after, resolving new symbols first."""
    sector_exposure._ensure_bootstrapped(conn)
    unresolved = []
    for p in purchases:
        if p["ticker"] in held_tickers:
            continue
        try:
            profile = sector_exposure.resolve_security(p["ticker"], conn)
        except Exception:
            logger.warning("Trade Preview could not resolve sectors for %s", p["ticker"], exc_info=True)
            profile = None
        if not profile or profile.get("kind") == "none":
            unresolved.append(p["ticker"])
    before = sector_exposure.build_sector_exposure(conn, pids, "economic")
    extra = {p["ticker"]: p["amount"] for p in purchases}
    after = sector_exposure.build_sector_exposure(conn, pids, "economic", extra_positions=extra)
    for row in after.get("positions") or []:
        if row["ticker"] in extra and not row["resolved"] and row["ticker"] not in unresolved:
            unresolved.append(row["ticker"])
    return {
        "rows": trade_preview.compare_sectors(before, after),
        "unresolved": sorted(unresolved),
        "equity_pct": [before.get("equity_pct"), after.get("equity_pct")],
    }


@_route("/api/what-if", methods=["GET"])
def sandbox_positions():
    """A read-only snapshot. Do not refresh DRIP flags or save proposed trades."""
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        cash_ids = _app._cash_profile_ids_for_read(conn, is_agg, pids)
        cash = conn.execute(
            f"SELECT COALESCE(SUM(cash_value),0) FROM profiles WHERE id IN ({','.join('?' for _ in cash_ids)})",
            cash_ids).fetchone()[0]
        rows = conn.execute(
            f"""SELECT UPPER(TRIM(a.ticker)) AS ticker, a.quantity, a.current_value,
                       a.estim_payment_per_year, a.div_frequency, a.reinvest, a.description,
                       a.classification_type, c.name AS category
                FROM all_account_info a LEFT JOIN categories c ON c.id=(
                    SELECT tc.category_id FROM ticker_categories tc
                    WHERE tc.profile_id=a.profile_id AND tc.ticker=a.ticker LIMIT 1)
                WHERE a.profile_id IN ({','.join('?' for _ in pids)})
                  AND a.quantity>0 AND a.ticker IS NOT NULL ORDER BY a.ticker""", pids)
        positions = [dict(r) for r in rows]
        # The sandbox starts from the income every other screen shows: the
        # calendar's next twelve months per fund, split across accounts by shares.
        from routes import dividend_calendar
        planning = dividend_calendar.planning_income_for_view(conn, is_agg, pids)
        dividend_calendar.apportion_planning_income(positions, planning)
    finally:
        conn.close()
    for row in positions:
        row["cash_like"] = bool(_app._is_money_market_holding(row))
    return jsonify(cash=cash, positions=positions, as_of=datetime.date.today().isoformat(),
                   income_basis="calendar" if planning else "stored")


@_route("/api/trade-preview", methods=["POST"])
def trade_preview_check():
    """Rules and sector exposure before and after proposed purchases."""
    try:
        purchases = trade_preview.parse_purchases(request.get_json(silent=True))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    from routes import accrual, payment_ledger

    today = datetime.date.today()
    logger = _app.app.logger
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        holdings = _held(conn, pids)
        after = trade_preview.apply_purchases(holdings, purchases)

        # Read facts for the union so a new fund's assets and discount count.
        assets, discounts = {}, {}
        closure = accrual._action_center_etf_closure_rows(conn, after, assets)
        accrual._action_center_cef_discount_rows(after, discounts)
        bought = {p["ticker"] for p in purchases}
        facts = {t: {} for t in sorted(bought)}
        for row in closure:
            if row["ticker"] in bought:
                facts[row["ticker"]]["closure_tier"] = row["tier"]
        for t in bought:
            if t in assets:
                facts[t]["assets"] = assets[t]
            if t in discounts:
                facts[t]["discount"] = discounts[t]

        market_cache = {}

        def load_market(ticker):
            if ticker not in market_cache:
                market_cache[ticker] = payment_ledger._distribution_full_market_history(ticker)
            return market_cache[ticker]

        scope = accrual._action_center_scope_key(is_agg, pids)
        args = (assets, discounts, today, load_market, lambda: None, logger)
        rules_before = guardrails.evaluate(conn, scope, holdings, *args, include_snoozed=True)
        rules_after = guardrails.evaluate(conn, scope, after, *args, include_snoozed=True)

        held_tickers = {str(h.get("ticker") or "").strip().upper() for h in holdings}
        try:
            sectors = _sector_preview(conn, pids, purchases, held_tickers, logger)
        except Exception:
            logger.warning("Trade Preview sector exposure unavailable", exc_info=True)
            sectors = None

        return jsonify({
            "purchases": purchases,
            "rules": trade_preview.compare_rules(rules_before, rules_after),
            "facts": facts,
            "sectors": sectors,
            "as_of": today.isoformat(),
        })
    finally:
        conn.close()


def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py)."""
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
