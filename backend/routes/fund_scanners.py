"""Fund scanners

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


# ── Fund scanners (Option-Income / ETF / CEF) ────────────────────────────────
# Each scanner mirrors the Stock Buying Checklist scanner: it pulls tickers from
# the user's holdings and watchlist (plus any pasted tickers, and for CEFs the
# CEF Connect universe), then keeps only the funds whose type matches that
# scanner. Type gating uses one shared classifier so an option-income ETF is
# never scored by the plain-ETF scanner and vice-versa. The five risk-adjusted
# ratios (Sharpe / Sortino / Calmar / Omega / Ulcer) are computed server-side
# from the total-return history and returned as a `risk_ratios` block; the rest
# of the per-criterion scoring still happens client-side in the JS graders.

_FUND_SCAN_LIMIT = 60

_FUND_KIND_LABEL = {
    "cef": "Closed-End Fund",
    "option_income": "Option-Income ETF",
    "etf": "ETF",
    "other": "Stock / other",
}
_FUND_SCAN_SUGGESTION = {
    "cef": "CEF Checklist Evaluator",
    "option_income": "Option-Income ETF Evaluator",
    "etf": "Non Income ETF Checklist Evaluator",
    "other": "Stock Checklist",
}


def _build_scan_fund_row(ticker, info, kind, hist):
    """Assemble the per-fund dict the client graders expect, plus risk_ratios.

    Mirrors the `fund` payload built by `etf_evaluate` (so the same JS graders
    work unchanged) but without the expensive peer-enrichment step — peer-
    relative criteria are graded across the scanned batch on the client.
    """
    def _pct_frac(key):
        v = info.get(key)
        if v is None:
            return None
        try:
            return round(float(v) * 100, 8)
        except (TypeError, ValueError):
            return None

    def _raw(*keys):
        for k in keys:
            v = info.get(k)
            if v is None:
                continue
            try:
                return round(float(v), 4)
            except (TypeError, ValueError):
                continue
        return None

    etf_cat = info.get("category", "")
    etf_category, etf_strategy, etf_cap_size = _app._classify_etf(etf_cat, ticker)

    inception_ts = info.get("fundInceptionDate")
    inception_date = None
    if inception_ts:
        try:
            from datetime import datetime
            inception_date = datetime.utcfromtimestamp(int(inception_ts)).strftime("%Y-%m-%d")
        except Exception:
            pass

    hist = hist or {}
    return {
        "ticker": ticker,
        "name": info.get("shortName") or info.get("longName", ""),
        "kind": kind,
        "category": etf_cat,
        "etf_category": etf_category,
        "etf_strategy": etf_strategy,
        "etf_cap_size": etf_cap_size,
        "fund_family": info.get("fundFamily", ""),
        "price": hist.get("last_price") or info.get("regularMarketPrice") or info.get("previousClose"),
        "nav": info.get("navPrice"),
        "yield_pct": hist.get("ttm_yield") if hist.get("ttm_yield") is not None else _pct_frac("yield"),
        "dividend_yield": _raw("dividendYield"),
        "expense_ratio": _raw("netExpenseRatio", "annualReportExpenseRatio"),
        "three_year_return": _pct_frac("threeYearAverageReturn"),
        "five_year_return": _pct_frac("fiveYearAverageReturn"),
        "ytd_return": _raw("ytdReturn"),
        "beta_3y": info.get("beta3Year"),
        "aum": info.get("totalAssets"),
        "avg_volume": info.get("averageVolume") or info.get("averageDailyVolume10Day"),
        "inception_date": inception_date,
        "week52_high": info.get("fiftyTwoWeekHigh"),
        "week52_low": info.get("fiftyTwoWeekLow"),
        "price_cagr": hist.get("price_cagr"),
        "total_cagr": hist.get("total_cagr"),
        "history_years": hist.get("history_years"),
        "is_option_income": kind == "option_income",
        "is_single_stock": ticker in _app._get_single_stock_etfs(),
        "risk_ratios": hist.get("risk_ratios"),
    }


def _enrich_cef_scan_row(row, cef_row):
    """Merge the authoritative CEF Connect fields into a fund-scan row.

    A confirmed CEF does not need Yahoo metadata in order to be shown. Daily
    pricing already supplies the identity, NAV, discount, distribution,
    leverage, expense, return, and liquidity fields used by the CEF grader;
    price history only adds the risk-ratio bundle.
    """
    if not cef_row:
        return row
    for key in (
        "name", "strategy", "category", "sponsor", "price", "nav",
        "premium_discount", "distribution_rate_price", "distribution_rate_nav",
        "distribution_amount", "distribution_frequency", "distribution_date",
        "is_managed_distribution", "return_on_nav_1y", "return_on_price_1y",
        "return_on_nav_3y", "return_on_price_3y", "return_on_nav_5y",
        "return_on_price_5y", "return_on_nav_ytd", "return_on_price_ytd",
        "leverage_ratio", "is_leveraged", "market_cap_usd_m",
        "total_assets_usd_m", "expense_ratio", "z_score_1y", "z_score_3m",
        "z_score_6m", "price_52wk_avg", "discount_52wk_avg",
        "avg_daily_volume", "inception_date", "unii_per_share",
        "earnings_per_share",
    ):
        val = cef_row.get(key)
        if val not in (None, ""):
            row[key] = val
    # The canonical CEF income figure is the distribution rate on price; surface
    # it as the row's yield so the scan column and grader agree.
    dist = cef_row.get("distribution_rate_price")
    if dist not in (None, ""):
        try:
            row["yield_pct"] = round(float(dist), 8)
        except (TypeError, ValueError):
            pass
    return row


def _run_fund_scan(kind):
    """Shared engine for the three fund scanners. Resolves sources, gates each
    ticker to the scanner's own fund type, and returns lightweight per-fund rows
    (graded client-side) plus a server-computed risk_ratios block."""
    import yfinance as yf
    from concurrent.futures import ThreadPoolExecutor, as_completed

    payload = request.get_json(silent=True) or {}
    ordered, sources = _app._resolve_scan_tickers(payload, include_cef_universe=(kind == "cef"))
    if not ordered:
        return jsonify({"error": "No tickers to scan. Add holdings/watchlist entries or paste a ticker list."}), 400

    # Identify authoritative CEFs before enforcing the batch limit. Holdings are
    # resolved before the watchlist, so the old first-60 truncation could spend
    # every slot on non-CEFs and silently drop a real CEF later in the combined
    # list. Stable-partitioning confirmed CEFs to the front makes the limit apply
    # to useful CEF candidates first while preserving source order within each
    # group. It also gives confirmed CEFs a data source independent of Yahoo's
    # frequently missing/misclassified `.info` response (notably ADX).
    cef_rows = _app._cef_row_map()
    if kind == "cef" and cef_rows:
        ordered = (
            [sym for sym in ordered if sym in cef_rows]
            + [sym for sym in ordered if sym not in cef_rows]
        )
    truncated = len(ordered) > _FUND_SCAN_LIMIT
    ordered = ordered[:_FUND_SCAN_LIMIT]

    def _load_info(sym):
        try:
            info = _app._yf_ticker(sym).info or {}
        except Exception as exc:  # noqa: BLE001 - one bad ticker must not kill the batch
            return sym, None, str(exc)
        return sym, info, None

    # CEF Connect already has enough data to display and grade a confirmed CEF,
    # so do not make Yahoo metadata a prerequisite (or an extra network call).
    confirmed_cefs = {
        sym for sym in ordered if kind == "cef" and sym in cef_rows
    }
    infos = {sym: {} for sym in confirmed_cefs}
    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_load_info, s) for s in ordered if s not in confirmed_cefs]
        for fut in as_completed(futures):
            sym, info, err = fut.result()
            if err or not info or not (info.get("shortName") or info.get("longName")):
                errors.append({"ticker": sym, "error": err or "not found"})
            else:
                infos[sym] = info

    matched = []
    skipped = []
    for sym in ordered:
        info = infos.get(sym)
        if info is None:
            continue
        name = (
            info.get("longName") or info.get("shortName")
            or (cef_rows.get(sym) or {}).get("name") or sym
        )
        k = _app._classify_fund_kind(sym, info, name, cef_universe=cef_rows)
        if k == kind:
            matched.append(sym)
        else:
            skipped.append({
                "ticker": sym,
                "name": name,
                "kind": _FUND_KIND_LABEL.get(k, "Other"),
                "suggestion": _FUND_SCAN_SUGGESTION.get(k, ""),
            })

    hist = _app._scan_history_metrics(matched)
    results = []
    for sym in matched:
        row = _build_scan_fund_row(sym, infos[sym], kind, hist.get(sym))
        if kind == "cef":
            _enrich_cef_scan_row(row, cef_rows.get(sym))
        results.append(row)

    return jsonify({
        "results": results,
        "errors": errors,
        "skipped": skipped,
        "sources": sources,
        "requested": len(ordered),
        "returned": len(results),
        "truncated": truncated,
        "scan_limit": _FUND_SCAN_LIMIT,
        "kind": kind,
    })


@_route("/api/option-income/scan", methods=["POST"])
def option_income_scan():
    """Scan holdings + watchlist for option-income ETFs only."""
    return _run_fund_scan("option_income")


@_route("/api/etf/scan", methods=["POST"])
def etf_scan():
    """Scan holdings + watchlist for plain ETFs (option-income excluded)."""
    return _run_fund_scan("etf")


@_route("/api/cef/scan", methods=["POST"])
def cef_scan():
    """Scan holdings + watchlist (+ the CEF universe) for closed-end funds only."""
    return _run_fund_scan("cef")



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
