"""Consolidation Analysis

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import math
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Consolidation Analysis ─────────────────────────────────────────────────────

@_route("/api/consolidation/clusters", methods=["POST"])
def consolidation_clusters():
    """Auto-group holdings by underlying exposure using correlation analysis."""
    import math
    import warnings
    import numpy as np
    from scipy.cluster.hierarchy import linkage, fcluster
    from scipy.spatial.distance import squareform
    warnings.filterwarnings("ignore")

    def _safe(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
        except (TypeError, ValueError):
            return None

    # Get threshold from request (default 0.80)
    body = request.get_json(silent=True) or {}
    corr_threshold = float(body.get("threshold", 0.80))
    corr_threshold = max(0.50, min(0.95, corr_threshold))  # clamp
    dist_threshold = 1.0 - corr_threshold

    _, pids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(pids))
    conn = _app.get_connection()
    rows = conn.execute(
        f"SELECT ticker, description, quantity, current_value, current_price, "
        f"approx_monthly_income, current_annual_yield "
        f"FROM all_account_info WHERE profile_id IN ({placeholders}) "
        f"AND quantity > 0 AND current_value > 0",
        pids,
    ).fetchall()
    conn.close()

    if not rows:
        return jsonify(error="No holdings found for this profile.")

    # Aggregate rows by ticker (same ticker may appear for multiple owners)
    holdings = {}
    for r in rows:
        t = r["ticker"]
        if t in holdings:
            holdings[t]["quantity"] = (holdings[t]["quantity"] or 0) + (r["quantity"] or 0)
            holdings[t]["current_value"] = (holdings[t]["current_value"] or 0) + (r["current_value"] or 0)
            holdings[t]["approx_monthly_income"] = (holdings[t]["approx_monthly_income"] or 0) + (r["approx_monthly_income"] or 0)
            # Keep current_price and current_annual_yield from existing entry (same ticker, same price)
        else:
            holdings[t] = dict(r)
    # Recalculate yield from aggregated values
    for t, h in holdings.items():
        cv = h.get("current_value") or 0
        mi = h.get("approx_monthly_income") or 0
        h["current_annual_yield"] = (mi * 12 / cv * 100) if cv > 0 else 0
    tickers = list(holdings.keys())
    holdings_value = _safe(sum(float(h.get("current_value") or 0) for h in holdings.values()))

    def _value(item):
        return item.get("current_value") or 0

    def _member(t, returns=None):
        h = holdings[t]
        item = {
            "ticker": t,
            "description": h.get("description") or "",
            "quantity": _safe(h.get("quantity")),
            "current_value": _safe(h.get("current_value")),
            "monthly_income": _safe(h.get("approx_monthly_income")),
            "current_yield": _safe(h.get("current_annual_yield")),
            "total_return": None,
            "return_start": None,
            "return_days": None,
        }
        if returns and returns.get(t):
            item.update(returns[t])
        return item

    def _only_unclustered():
        unclustered = sorted((_member(t) for t in tickers), key=_value, reverse=True)
        return jsonify(clusters=[], unclustered=unclustered, correlation_matrix={},
                       holdings_value=holdings_value)

    if len(tickers) < 2:
        return _only_unclustered()

    # Download 1 year of daily closes. auto_adjust folds distributions into
    # Close, so these returns and correlations are total-return based.
    try:
        raw = _app._chunked_yf_download(" ".join(tickers), period="1y", auto_adjust=True, progress=False)
        if raw.empty:
            return jsonify(error="No price data returned from Yahoo Finance.")
    except Exception as e:
        return jsonify(error=f"Failed to fetch data: {str(e)}")

    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].dropna(how="all")
    else:
        close = raw[["Close"]].dropna(how="all")
        close.columns = [tickers[0]]

    available = [t for t in tickers if t in close.columns and close[t].dropna().count() >= 30]
    unavailable = [t for t in tickers if t not in available]

    if len(available) < 2:
        return _only_unclustered()

    returns = {t: _app.period_total_return(close[t]) for t in available}

    daily_returns = close[available].pct_change()
    corr = daily_returns.corr(min_periods=30).fillna(0)

    # Build correlation matrix response
    corr_matrix = {}
    for t1 in available:
        corr_matrix[t1] = {}
        for t2 in available:
            corr_matrix[t1][t2] = _safe(corr.loc[t1, t2])

    # Hierarchical clustering
    # Convert correlation to distance: distance = 1 - correlation
    dist_matrix = 1 - corr.values
    np.fill_diagonal(dist_matrix, 0)
    # Ensure symmetry and no negative values
    dist_matrix = np.clip((dist_matrix + dist_matrix.T) / 2, 0, 2)

    try:
        condensed = squareform(dist_matrix)
        Z = linkage(condensed, method="average")
        labels = fcluster(Z, t=dist_threshold, criterion="distance")
    except Exception:
        # Fallback: treat every ticker as unclustered
        labels = list(range(1, len(available) + 1))

    # Group tickers by cluster label
    cluster_groups = {}
    for i, t in enumerate(available):
        lbl = int(labels[i])
        cluster_groups.setdefault(lbl, []).append(t)

    clusters = []
    unclustered = []

    for group_tickers in cluster_groups.values():
        if len(group_tickers) < 2:
            # Single ticker = unclustered
            unclustered.append(_member(group_tickers[0], returns))
            continue

        # Calculate avg correlation within group
        pair_corrs = []
        for i, t1 in enumerate(group_tickers):
            for t2 in group_tickers[i + 1:]:
                val = corr.loc[t1, t2]
                if not math.isnan(val):
                    pair_corrs.append(val)
        avg_corr = float(np.mean(pair_corrs)) if pair_corrs else 0.0

        # Build ticker detail list
        ticker_details = []
        total_value = 0.0
        total_income = 0.0
        for t in group_tickers:
            item = _member(t, returns)
            total_value += float(holdings[t].get("current_value") or 0)
            total_income += float(holdings[t].get("approx_monthly_income") or 0)

            # Correlation to group average
            others = [corr.loc[t, t2] for t2 in group_tickers
                      if t2 != t and not math.isnan(corr.loc[t, t2])]
            item["correlation_to_group"] = _safe(float(np.mean(others)) if others else None)
            ticker_details.append(item)
        ticker_details.sort(key=_value, reverse=True)

        clusters.append({
            "underlying": _app.cluster_name(ticker_details),
            "tickers": ticker_details,
            "avg_correlation": _safe(avg_corr),
            "total_value": _safe(total_value),
            "total_monthly_income": _safe(total_income),
            "blended_yield": _safe(total_income * 12 / total_value * 100) if total_value > 0 else None,
            "share_of_holdings": _safe(total_value / holdings_value * 100) if holdings_value else None,
        })

    # Biggest overlap first; numbers follow that order.
    clusters.sort(key=lambda c: c["total_value"] or 0, reverse=True)
    for cluster_id, (cluster, name) in enumerate(
            zip(clusters, _app.unique_names([c["underlying"] for c in clusters])), start=1):
        cluster["cluster_id"] = cluster_id
        cluster["underlying"] = name

    # Partial-history returns are flagged against every priced holding, so a
    # fund is "partial" for the same reason wherever it appears.
    priced = [m for c in clusters for m in c["tickers"]] + unclustered
    _app.flag_partial_periods(priced)
    for cluster in clusters:
        cluster["best_return_ticker"] = _app.best_return_ticker(cluster["tickers"])

    # Add unavailable tickers to unclustered
    unclustered.extend(_member(t) for t in unavailable)
    unclustered.sort(key=_value, reverse=True)

    # Add "nearest cluster" info for each unclustered ticker
    for item in unclustered:
        t = item["ticker"]
        if t not in corr_matrix:
            continue
        best_cluster = None
        best_corr = -1.0
        for c in clusters:
            vals = [corr_matrix[t][ct["ticker"]] for ct in c["tickers"]
                    if corr_matrix[t].get(ct["ticker"]) is not None]
            if vals:
                avg = sum(vals) / len(vals)
                if avg > best_corr:
                    best_corr = avg
                    best_cluster = c
        if best_cluster and best_corr > 0:
            item["nearest_cluster"] = best_cluster["underlying"]
            item["nearest_cluster_id"] = best_cluster["cluster_id"]
            item["nearest_correlation"] = _safe(best_corr)

    return jsonify(
        clusters=clusters,
        unclustered=unclustered,
        correlation_matrix=corr_matrix,
        holdings_value=holdings_value,
    )


@_route("/api/consolidation/simulate", methods=["POST"])
def consolidation_simulate():
    """Simulate selling one ticker and redistributing to another."""
    def _safe(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
        except (TypeError, ValueError):
            return None

    data = request.get_json(force=True, silent=True) or {}
    sell_ticker = str(data.get("sell_ticker", "")).strip().upper()
    buy_ticker = str(data.get("buy_ticker", "")).strip().upper()
    period = data.get("period", "1y")

    if not sell_ticker or not buy_ticker:
        return jsonify(error="Both sell_ticker and buy_ticker are required."), 400
    if sell_ticker == buy_ticker:
        return jsonify(error="sell_ticker and buy_ticker must be different."), 400

    valid_periods = {"3mo", "6mo", "1y", "2y", "5y"}
    if period not in valid_periods:
        period = "1y"

    # Get current holdings data (aggregate across all owners in profile)
    _, pids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(pids))
    conn = _app.get_connection()
    sell_rows = conn.execute(
        f"SELECT ticker, description, quantity, current_value, current_price, "
        f"approx_monthly_income, current_annual_yield "
        f"FROM all_account_info WHERE ticker = ? AND profile_id IN ({placeholders}) "
        f"AND quantity > 0",
        [sell_ticker] + pids,
    ).fetchall()
    buy_rows = conn.execute(
        f"SELECT ticker, description, quantity, current_value, current_price, "
        f"approx_monthly_income, current_annual_yield "
        f"FROM all_account_info WHERE ticker = ? AND profile_id IN ({placeholders}) "
        f"AND quantity > 0",
        [buy_ticker] + pids,
    ).fetchall()
    conn.close()

    if not sell_rows:
        return jsonify(error=f"No holding found for {sell_ticker}."), 404
    if not buy_rows:
        return jsonify(error=f"No holding found for {buy_ticker}."), 404

    # Aggregate across owners
    def _aggregate_rows(rows):
        agg = dict(rows[0])
        for r in rows[1:]:
            agg["quantity"] = (agg["quantity"] or 0) + (r["quantity"] or 0)
            agg["current_value"] = (agg["current_value"] or 0) + (r["current_value"] or 0)
            agg["approx_monthly_income"] = (agg["approx_monthly_income"] or 0) + (r["approx_monthly_income"] or 0)
        cv = agg.get("current_value") or 0
        mi = agg.get("approx_monthly_income") or 0
        agg["current_annual_yield"] = (mi * 12 / cv * 100) if cv > 0 else 0
        return agg

    sell_data = _aggregate_rows(sell_rows)
    buy_data = _aggregate_rows(buy_rows)

    sell_value = float(sell_data.get("current_value") or 0)
    sell_income = float(sell_data.get("approx_monthly_income") or 0)
    sell_yield = float(sell_data.get("current_annual_yield") or 0)
    buy_value = float(buy_data.get("current_value") or 0)
    buy_income = float(buy_data.get("approx_monthly_income") or 0)
    buy_yield = float(buy_data.get("current_annual_yield") or 0)
    buy_price = float(buy_data.get("current_price") or 0)

    # _aggregate_rows always returns yield as percentage (e.g. 8.59 = 8.59%)
    # Convert to decimal for income calculations
    sell_yield_dec = sell_yield / 100
    buy_yield_dec = buy_yield / 100

    if buy_price <= 0:
        return jsonify(error=f"Cannot simulate: {buy_ticker} has no valid price."), 400

    # Calculate consolidation impact
    new_shares_added = sell_value / buy_price
    new_total_value = sell_value + buy_value  # value doesn't change at moment of swap
    # New income from added shares: sell_value * (buy annual yield as decimal) / 12
    new_monthly_from_added = (sell_value * buy_yield_dec) / 12 if buy_yield_dec else 0
    new_monthly_income = buy_income + new_monthly_from_added
    old_combined_income = sell_income + buy_income
    income_change = new_monthly_income - old_combined_income
    income_change_pct = (income_change / old_combined_income * 100) if old_combined_income > 0 else 0
    new_yield = (new_monthly_income * 12 / new_total_value * 100) if new_total_value > 0 else 0

    # Download historical data for performance comparison
    both_tickers = [sell_ticker, buy_ticker]
    try:
        raw = _app._chunked_yf_download(" ".join(both_tickers), period=period, auto_adjust=False,
                          actions=True, progress=False)
        if raw.empty:
            return jsonify(error="No historical data returned from Yahoo Finance.")
    except Exception as e:
        return jsonify(error=f"Failed to fetch data: {str(e)}")

    inputs = _app.return_inputs(raw, both_tickers)
    for ticker in both_tickers:
        if ticker not in inputs[0] or inputs[0][ticker].dropna().empty:
            return jsonify(error=f"No price data available for {ticker}.")
    perf, history = _app.compare_returns(inputs, sell_ticker, buy_ticker)

    return jsonify(
        sell={
            "ticker": sell_ticker,
            "current_value": _safe(sell_value),
            "monthly_income": _safe(sell_income),
            "current_yield": _safe(sell_yield),
        },
        buy={
            "ticker": buy_ticker,
            "current_value": _safe(buy_value),
            "monthly_income": _safe(buy_income),
            "current_yield": _safe(buy_yield),
        },
        after_consolidation={
            "new_shares_added": _safe(new_shares_added),
            "new_total_value": _safe(new_total_value),
            "new_monthly_income": _safe(new_monthly_income),
            "income_change": _safe(income_change),
            "income_change_pct": _safe(income_change_pct),
            "new_yield": _safe(new_yield),
        },
        performance_comparison=perf,
        history=history,
    )


@_route("/api/consolidation/regimes", methods=["POST"])
def consolidation_regimes():
    """Analyze performance by market regime (bull/bear/sideways + high vol overlay)."""
    import math
    import warnings
    import numpy as np
    import yfinance as yf
    warnings.filterwarnings("ignore")

    def _safe(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
        except (TypeError, ValueError):
            return None

    data = request.get_json(force=True, silent=True) or {}
    tickers = [str(t).strip().upper() for t in data.get("tickers", []) if str(t).strip()]
    period = data.get("period", "2y")

    if not tickers:
        return jsonify(error="No tickers provided."), 400
    if len(tickers) > 20:
        return jsonify(error="Maximum 20 tickers allowed."), 400

    valid_periods = {"6mo", "1y", "2y", "5y", "max"}
    if period not in valid_periods:
        period = "2y"

    # Download SPY, VIX, and all requested tickers
    all_dl = list(set(tickers + ["SPY", "^VIX"]))
    try:
        raw = _app._chunked_yf_download(" ".join(all_dl), period=period, auto_adjust=True,
                          actions=True, progress=False)
        if raw.empty:
            return jsonify(error="No price data returned from Yahoo Finance.")
    except Exception as e:
        return jsonify(error=f"Failed to fetch data: {str(e)}")

    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].dropna(how="all")
        try:
            divs = raw["Dividends"].fillna(0)
        except KeyError:
            divs = pd.DataFrame(0, index=close.index, columns=close.columns)
    else:
        close = raw[["Close"]].dropna(how="all")
        close.columns = [all_dl[0]]
        try:
            divs = raw[["Dividends"]].fillna(0)
            divs.columns = [all_dl[0]]
        except KeyError:
            divs = pd.DataFrame(0, index=close.index, columns=[all_dl[0]])

    if "SPY" not in close.columns:
        return jsonify(error="Could not fetch SPY benchmark data.")

    # VIX data
    has_vix = "^VIX" in close.columns
    if has_vix:
        vix_series = close["^VIX"].ffill()
    else:
        vix_series = pd.Series(20.0, index=close.index)

    spy = close["SPY"].dropna()
    if len(spy) < 63:
        return jsonify(error="Not enough SPY data to calculate regimes (need 63+ trading days).")

    # Calculate SPY 63-day rolling return (percentage)
    spy_rolling = spy.pct_change(63) * 100
    spy_rolling = spy_rolling.reindex(close.index)

    # Classify regimes
    regime_series = pd.Series("sideways", index=close.index)
    regime_series[spy_rolling > 5] = "bull"
    regime_series[spy_rolling < -5] = "bear"
    # First 63 days have no rolling return; label as sideways
    regime_series.iloc[:63] = "sideways"

    # High vol overlay
    high_vol = vix_series > 25

    # Count regime days
    total_days = len(regime_series)
    regime_counts = regime_series.value_counts()
    regimes_summary = {}
    for r in ["bull", "bear", "sideways"]:
        days = int(regime_counts.get(r, 0))
        regimes_summary[r] = {
            "days": days,
            "pct_of_period": _safe(days / total_days * 100) if total_days > 0 else 0,
        }

    # Analyze each ticker per regime
    data_warnings = {}
    ticker_performance = {}

    for t in tickers:
        if t not in close.columns:
            data_warnings[t] = "No price data available"
            continue

        tc = close[t].dropna()
        if len(tc) < 30:
            data_warnings[t] = f"Only {len(tc)} days of history available"
            continue

        # Note if limited history
        expected_days = len(close.index)
        actual_days = len(tc)
        if actual_days < expected_days * 0.8:
            months_avail = round(actual_days / 21)
            data_warnings[t] = f"Only {months_avail} months of history available"

        td = divs[t].reindex(tc.index).fillna(0) if t in divs.columns else pd.Series(0, index=tc.index)

        ticker_perf = {}

        for regime_name in ["bull", "bear", "sideways", "high_vol"]:
            if regime_name == "high_vol":
                mask = high_vol.reindex(tc.index).fillna(False)
            else:
                mask = (regime_series.reindex(tc.index) == regime_name)

            regime_prices = tc[mask]
            regime_divs = td[mask]

            if len(regime_prices) < 2:
                ticker_perf[regime_name] = {
                    "price_return": None, "income_return": None,
                    "total_return": None, "max_drawdown": None, "volatility": None,
                }
                continue

            # Daily returns within regime days
            prices_arr = regime_prices.values
            daily_rets = np.diff(prices_arr) / prices_arr[:-1]
            daily_rets = daily_rets[np.isfinite(daily_rets)]

            if len(daily_rets) < 1:
                ticker_perf[regime_name] = {
                    "price_return": None, "income_return": None,
                    "total_return": None, "max_drawdown": None, "volatility": None,
                }
                continue

            # Annualized price return
            n_days = len(regime_prices)
            cumulative_price_ret = (float(prices_arr[-1]) / float(prices_arr[0]) - 1)
            ann_factor = 252 / n_days if n_days > 0 else 1
            ann_price_ret = cumulative_price_ret * ann_factor * 100

            # Income return: sum of dividends / average price, annualized
            total_div = float(regime_divs.sum())
            avg_price = float(regime_prices.mean())
            if avg_price > 0 and n_days > 0:
                income_ret_period = total_div / avg_price
                ann_income_ret = income_ret_period * ann_factor * 100
            else:
                ann_income_ret = 0

            ann_total_ret = ann_price_ret + ann_income_ret

            # Volatility (annualized)
            vol = float(np.std(daily_rets) * np.sqrt(252) * 100) if len(daily_rets) > 1 else 0

            # Max drawdown within regime periods
            running_max = np.maximum.accumulate(prices_arr)
            drawdowns = (prices_arr - running_max) / running_max * 100
            max_dd = float(np.min(drawdowns))

            ticker_perf[regime_name] = {
                "price_return": _safe(ann_price_ret),
                "income_return": _safe(ann_income_ret),
                "total_return": _safe(ann_total_ret),
                "max_drawdown": _safe(max_dd),
                "volatility": _safe(vol),
            }

        ticker_performance[t] = ticker_perf

    # Build timeline for visualization
    timeline = {
        "dates": [d.strftime("%Y-%m-%d") for d in close.index],
        "regime": [regime_series.iloc[i] for i in range(len(regime_series))],
        "spy_price": [_safe(float(spy.reindex(close.index).iloc[i]))
                      if i < len(spy.reindex(close.index)) and not math.isnan(spy.reindex(close.index).iloc[i])
                      else None
                      for i in range(len(close.index))],
        "vix": [_safe(float(vix_series.iloc[i]))
                if not math.isnan(vix_series.iloc[i])
                else None
                for i in range(len(close.index))],
    }

    return jsonify(
        regimes=regimes_summary,
        ticker_performance=ticker_performance,
        timeline=timeline,
        data_warnings=data_warnings,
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
