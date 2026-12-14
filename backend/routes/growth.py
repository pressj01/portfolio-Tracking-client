"""Growth

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd
import sqlite3

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Growth ─────────────────────────────────────────────────────────────────────

@_route("/api/growth/data", methods=["GET"])
def growth_data():
    """Portfolio growth charts, treemap, legacy heatmap, correlation, and grading."""
    import math
    import warnings
    import numpy as np
    import yfinance as yf
    from grading import grade_portfolio, portfolio_returns_frame, _sharpe, _sortino
    warnings.filterwarnings("ignore")

    def _clean(v):
        """Convert NaN/Inf to None for JSON safety."""
        if v is None:
            return None
        try:
            if math.isnan(v) or math.isinf(v):
                return None
        except (TypeError, ValueError):
            pass
        return v

    _, profile_ids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(profile_ids))
    period = request.args.get("period", "1y").strip().lower()
    custom_start = request.args.get("start_date", "").strip()
    custom_end = request.args.get("end_date", "").strip()
    benchmark = request.args.get("benchmark", "SPY").upper().strip()
    category_id = request.args.get("category")
    subcategory_id = request.args.get("subcategory")

    conn = _app.get_connection()

    # Fetch holdings (optionally filtered by category and/or sub-category).
    # A selected category includes all of its holdings; a selected sub-category
    # includes only its holdings. The two selections are OR-combined.
    cat_ids = [int(c) for c in category_id.split(",") if c.strip().isdigit()] if category_id else []
    sub_ids = [int(s) for s in subcategory_id.split(",") if s.strip().isdigit()] if subcategory_id else []
    # Holdings and transactions share one scope so their position keys match.
    position_profile_ids = _app._tracker_position_profile_ids(conn, profile_ids)
    position_placeholders = ",".join("?" * len(position_profile_ids))
    # The selection is resolved to a ticker set on the caller's own scope first.
    # Category ids are per-profile, so a scope change cannot be pushed into the
    # holdings join — the ids the UI sent only exist under the selected profile.
    selected_category_tickers = None
    if cat_ids or sub_ids:
        conds, qparams = [], list(profile_ids)
        if cat_ids:
            conds.append(f"category_id IN ({','.join('?' * len(cat_ids))})")
            qparams += cat_ids
        if sub_ids:
            # A sub-category also brings in everything nested under it.
            sub_ids = _app._expand_subcategory_ids(conn, profile_ids, sub_ids)
            conds.append(f"subcategory_id IN ({','.join('?' * len(sub_ids))})")
            qparams += sub_ids
        selected_category_tickers = {
            str(row["ticker"] or "").strip().upper()
            for row in conn.execute(
                f"""SELECT DISTINCT ticker FROM ticker_categories
                    WHERE profile_id IN ({placeholders}) AND ({' OR '.join(conds)})""",
                qparams,
            ).fetchall()
        }
    rows = conn.execute(
        f"""SELECT ticker, profile_id, quantity, current_value,
                  purchase_date, import_date
           FROM all_account_info
           WHERE profile_id IN ({position_placeholders}) AND quantity > 0""",
        position_profile_ids,
    ).fetchall()
    if selected_category_tickers is not None:
        rows = [
            row for row in rows
            if str(row["ticker"] or "").strip().upper() in selected_category_tickers
        ]

    holding_records = []
    for raw_row in rows:
        row = dict(raw_row)
        row["ticker"] = _app._accounting_symbol_for_ticker(row.get("ticker"))
        holding_records.append(row)
    selected_tickers = {
        str(row["ticker"] or "").strip().upper()
        for row in holding_records
    }
    transaction_rows = conn.execute(
        f"""SELECT ticker, profile_id, transaction_type, transaction_date,
                  shares, price_per_share, fees
           FROM transactions
           WHERE profile_id IN ({position_placeholders})
             AND transaction_date IS NOT NULL
           ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
        position_profile_ids,
    ).fetchall()
    payment_rows = []
    try:
        payment_profile_ids = _app._dividend_payment_profile_ids_for_read(
            conn, profile_ids,
        )
        payment_placeholders = ",".join("?" * len(payment_profile_ids))
        dividend_payment_columns = _app._table_columns(conn, "dividend_payments")
        payment_source_sql = (
            "source"
            if "source" in dividend_payment_columns
            else "NULL AS source"
        )
        payment_metadata_sql = _app._distribution_payment_metadata_select(conn)
        payment_rows = conn.execute(
            f"""SELECT ticker, profile_id, payment_date, amount,
                       {payment_source_sql}, {payment_metadata_sql}
                  FROM dividend_payments
                 WHERE profile_id IN ({payment_placeholders})
                   AND payment_date IS NOT NULL""",
            payment_profile_ids,
        ).fetchall()
    except sqlite3.OperationalError:
        # Narrow unit fixtures and legacy read-only databases may not carry the
        # optional ledger yet. They retain market-history behavior.
        payment_rows = []
    filtered_transactions = []
    for raw_row in transaction_rows:
        row = dict(raw_row)
        row["ticker"] = _app._accounting_symbol_for_ticker(row.get("ticker"))
        if (cat_ids or sub_ids) and row["ticker"] not in selected_tickers:
            continue
        filtered_transactions.append(row)
    inception_transactions = filtered_transactions

    # Fetch categories (with sub-categories) for the filter dropdown
    cats = conn.execute(
        f"SELECT id, name FROM categories WHERE profile_id IN ({placeholders}) ORDER BY sort_order, name",
        profile_ids,
    ).fetchall()
    subs_by_cat = _app._subcategories_by_category(conn, profile_ids)
    conn.close()

    categories = [
        {"id": c["id"], "name": c["name"], "subcategories": subs_by_cat.get(c["id"], [])}
        for c in cats
    ]

    if not rows:
        return jsonify({"error": "No holdings found", "categories": categories}), 400

    portfolio_inception_date = _app._portfolio_inception_date(
        holding_records,
        inception_transactions,
    )
    try:
        period_range = _app._resolve_total_return_period(
            period,
            start_date=custom_start,
            end_date=custom_end,
            inception_date=portfolio_inception_date,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc), "categories": categories}), 400

    tickers = sorted(selected_tickers)
    portfolio_tickers = sorted(
        selected_tickers
        | {
            str(row.get("ticker") or "").strip().upper()
            for row in filtered_transactions
            if str(row.get("ticker") or "").strip()
        }
    )
    payment_policy = _app._distribution_payment_policy(
        payment_rows,
        period_range,
        allowed_tickers=portfolio_tickers,
    )
    payment_covered_positions = payment_policy["covered_positions"]
    payment_fully_covered_positions = payment_policy["fully_covered_positions"]
    payment_coverage = payment_policy["coverage_by_position"]
    payment_events = payment_policy["replay_events"]
    quantities = {
        ticker: sum(
            float(row["quantity"] or 0)
            for row in holding_records
            if str(row["ticker"] or "").strip().upper() == ticker
        )
        for ticker in tickers
    }
    values = {
        ticker: sum(
            float(row["current_value"] or 0)
            for row in holding_records
            if str(row["ticker"] or "").strip().upper() == ticker
        )
        for ticker in tickers
    }
    yahoo_by_symbol = {
        sym: _app._yahoo_symbol_for_ticker(sym)
        for sym in portfolio_tickers + [benchmark]
    }
    yahoo_symbols = list(dict.fromkeys(yahoo_by_symbol.values()))

    try:
        raw, distribution_match_history = _app._tracker_market_window(
            _app._chunked_yf_download, yahoo_symbols, period_range, payment_events,
        )
        if raw.empty:
            return jsonify({"error": "No price data"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # Parse close prices and dividends
    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].dropna(how="all")
        adjusted = (
            raw["Adj Close"].dropna(how="all")
            if "Adj Close" in raw.columns.get_level_values(0)
            else close.copy()
        )
        divs = raw["Dividends"].fillna(0) if "Dividends" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
        cap_gains = raw["Capital Gains"].fillna(0) if "Capital Gains" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
        stock_splits = raw["Stock Splits"].fillna(0) if "Stock Splits" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
    else:
        close = raw[["Close"]].dropna(how="all")
        close.columns = [yahoo_symbols[0]]
        adjusted = raw[["Adj Close"]].dropna(how="all") if "Adj Close" in raw.columns else close.copy()
        adjusted.columns = [yahoo_symbols[0]]
        divs = raw[["Dividends"]].fillna(0) if "Dividends" in raw.columns else pd.DataFrame(0, index=close.index, columns=[yahoo_symbols[0]])
        divs.columns = [yahoo_symbols[0]]
        cap_gains = raw[["Capital Gains"]].fillna(0) if "Capital Gains" in raw.columns else pd.DataFrame(0, index=close.index, columns=[yahoo_symbols[0]])
        cap_gains.columns = [yahoo_symbols[0]]
        stock_splits = raw[["Stock Splits"]].fillna(0) if "Stock Splits" in raw.columns else pd.DataFrame(0, index=close.index, columns=[yahoo_symbols[0]])
        stock_splits.columns = [yahoo_symbols[0]]

    stock_splits = _app._stock_split_history_for_period(
        yahoo_symbols,
        stock_splits,
        period_range,
        portfolio_inception_date,
    )

    # Convert Yahoo-specific symbols (e.g. BRK-B, CODI-PB) back to the app's
    # tickers, and ignore empty download columns so one failed ticker cannot
    # turn the whole portfolio series into NaN.
    close_by_ticker = pd.DataFrame(index=close.index)
    adjusted_by_ticker = pd.DataFrame(index=close.index)
    divs_by_ticker = pd.DataFrame(index=close.index)
    cap_gains_by_ticker = pd.DataFrame(index=close.index)
    # Split actions must retain the full inception-to-period history returned
    # above. Reindexing them to the short price window would discard an older
    # split and reintroduce the historical-share/current-price unit mismatch.
    splits_by_ticker = pd.DataFrame(index=stock_splits.index)
    if distribution_match_history is not None:
        distribution_match_history = pd.DataFrame({
            symbol: distribution_match_history[yahoo_symbol]
            for symbol, yahoo_symbol in yahoo_by_symbol.items()
            if yahoo_symbol in distribution_match_history.columns
        })
    for symbol, yahoo_symbol in yahoo_by_symbol.items():
        if yahoo_symbol not in close.columns:
            continue
        symbol_close = close[yahoo_symbol].dropna()
        if len(symbol_close) < 2:
            continue
        close_by_ticker[symbol] = close[yahoo_symbol]
        adjusted_by_ticker[symbol] = (
            adjusted[yahoo_symbol]
            if yahoo_symbol in adjusted.columns
            else close[yahoo_symbol]
        )
        if yahoo_symbol in divs.columns:
            divs_by_ticker[symbol] = divs[yahoo_symbol]
        else:
            divs_by_ticker[symbol] = 0
        if yahoo_symbol in cap_gains.columns:
            cap_gains_by_ticker[symbol] = cap_gains[yahoo_symbol]
        else:
            cap_gains_by_ticker[symbol] = 0
        if yahoo_symbol in stock_splits.columns:
            splits_by_ticker[symbol] = stock_splits[yahoo_symbol]
        else:
            splits_by_ticker[symbol] = 0
    close = close_by_ticker.dropna(how="all")
    adjusted = adjusted_by_ticker.reindex(close.index).dropna(how="all")
    divs = divs_by_ticker.reindex(close.index).fillna(0)
    cap_gains = cap_gains_by_ticker.reindex(close.index).fillna(0)
    stock_splits = splits_by_ticker.fillna(0)
    # Filter to tickers actually present in data
    available_tickers = [t for t in tickers if t in close.columns and len(close[t].dropna()) >= 2]
    if not available_tickers:
        return jsonify({"error": "No price data for holdings"}), 500
    portfolio_available_tickers = [
        t for t in portfolio_tickers
        if t in close.columns and len(close[t].dropna()) >= 2
    ]

    # ── Portfolio value series (price-only and total return) ──
    first_valid = close[portfolio_available_tickers].dropna(how="all").index[0]
    close_aligned = close[portfolio_available_tickers].loc[first_valid:]
    adjusted_aligned = adjusted.reindex(
        index=close_aligned.index, columns=portfolio_available_tickers,
    )
    divs_aligned = divs.reindex(
        index=close_aligned.index, columns=portfolio_available_tickers,
    ).fillna(0)
    cap_gains_aligned = cap_gains.reindex(
        index=close_aligned.index, columns=portfolio_available_tickers,
    ).fillna(0)

    # Growth & Performance and Total Return now use the same transaction-aware
    # engine. A trade changes the portfolio's weight after the day's return; it
    # does not create a fake gain or loss. This replaces the old approach that
    # multiplied today's share count by every historical price.
    canonical_transactions = []
    for transaction in filtered_transactions:
        ticker = str(transaction.get("ticker") or "").strip().upper()
        transaction = dict(transaction)
        transaction["market_symbol"] = ticker
        transaction["position_key"] = (transaction.get("profile_id"), ticker)
        canonical_transactions.append(transaction)
    canonical_holdings = []
    for holding in holding_records:
        ticker = str(holding.get("ticker") or "").strip().upper()
        holding = dict(holding)
        holding["market_symbol"] = ticker
        holding["position_key"] = (holding.get("profile_id"), ticker)
        canonical_holdings.append(holding)
    canonical_stock_splits = stock_splits.reindex(
        columns=portfolio_available_tickers,
    ).fillna(0)
    canonical_result = _app._build_transaction_aware_portfolio_series(
        close_aligned, adjusted_aligned, divs_aligned, cap_gains_aligned,
        canonical_transactions, canonical_holdings,
        stock_splits=canonical_stock_splits,
        actual_distribution_events=payment_events,
        actual_distribution_covered_positions=payment_covered_positions,
        actual_distribution_coverage=payment_coverage,
        distribution_match_history=distribution_match_history,
        distribution_period=period_range,
    )
    canonical_metrics = _app._portfolio_period_metrics(canonical_result)
    if canonical_metrics is not None:
        canonical_metrics["distribution_source"] = _app._distribution_source_label(
            payment_covered_positions,
            canonical_transactions,
            canonical_holdings,
            payment_fully_covered_positions,
            canonical_result["used_yahoo_in_broker_coverage"],
        )
        canonical_metrics["payment_sources"] = payment_policy["sources"]
    # Keep the same two explicit scopes exposed by Total Return. The canonical
    # result retains transaction-only position keys that were fully closed in
    # the selected range; the open-position result removes them while keeping
    # buys and partial sales for positions that are still held.
    open_position_transactions = _app._transactions_for_current_positions(
        canonical_transactions,
        canonical_holdings,
    )
    open_position_result = _app._build_transaction_aware_portfolio_series(
        close_aligned, adjusted_aligned, divs_aligned, cap_gains_aligned,
        open_position_transactions, canonical_holdings,
        stock_splits=canonical_stock_splits,
        actual_distribution_events=payment_events,
        actual_distribution_covered_positions=payment_covered_positions,
        actual_distribution_coverage=payment_coverage,
        distribution_match_history=distribution_match_history,
        distribution_period=period_range,
    )
    open_position_metrics = _app._portfolio_period_metrics(open_position_result)
    if open_position_metrics is not None:
        open_position_metrics["distribution_source"] = _app._distribution_source_label(
            payment_covered_positions,
            open_position_transactions,
            canonical_holdings,
            payment_fully_covered_positions,
            open_position_result["used_yahoo_in_broker_coverage"],
        )
        open_position_metrics["payment_sources"] = payment_policy["sources"]
    canonical_indexes = [
        index for index, value in enumerate(canonical_result["total"])
        if value is not None
    ]
    if not canonical_indexes:
        return jsonify({"error": "No owned-period price data for holdings"}), 500
    canonical_first, canonical_last = canonical_indexes[0], canonical_indexes[-1]
    chart_index = close_aligned.index[canonical_first:canonical_last + 1]
    port_price_norm = pd.Series(
        canonical_result["price"][canonical_first:canonical_last + 1], index=chart_index,
    )
    port_total_norm = pd.Series(
        canonical_result["total"][canonical_first:canonical_last + 1], index=chart_index,
    )

    # ── Benchmark series ──
    bench_price_norm = pd.Series(dtype=float)
    bench_total_norm = pd.Series(dtype=float)
    if benchmark in close.columns:
        bc = close[benchmark].reindex(chart_index).ffill().bfill()
        ba = (
            adjusted[benchmark].reindex(chart_index).ffill().bfill()
            if benchmark in adjusted.columns
            else bc
        )
        b0 = bc.iloc[0]
        ba0 = ba.iloc[0]
        # An unusable baseline leaves the series empty rather than falling back
        # to raw prices — those would plot as dollars against an axis labelled
        # "Indexed (100)" and read as a benchmark that outran everything.
        bench_price_norm = (bc / b0 * 100) if pd.notna(b0) and b0 > 0 else pd.Series(dtype=float)
        bench_total_norm = (ba / ba0 * 100) if pd.notna(ba0) and ba0 > 0 else pd.Series(dtype=float)

    dates_str = [d.strftime("%Y-%m-%d") for d in port_price_norm.index]

    # ── Per-ticker returns for bar chart ──
    ticker_returns = []
    for t in available_tickers:
        # Keep each bar on the exact market-observation window that produced the
        # portfolio cards and indexes. `close` can retain earlier rows from a
        # provider response, which would otherwise give the ticker bars a
        # longer return period than the trimmed portfolio series.
        ticker_close = close.reindex(index=chart_index, columns=[t])
        ticker_result = _app._build_transaction_aware_portfolio_series(
            ticker_close, adjusted.reindex(index=chart_index, columns=[t]),
            divs.reindex(index=chart_index, columns=[t]).fillna(0),
            cap_gains.reindex(index=chart_index, columns=[t]).fillna(0),
            [tx for tx in canonical_transactions if tx.get("market_symbol") == t],
            [holding for holding in canonical_holdings if holding.get("market_symbol") == t],
            stock_splits=stock_splits.reindex(columns=[t]).fillna(0),
            actual_distribution_events=payment_events,
            actual_distribution_covered_positions=payment_covered_positions,
            actual_distribution_coverage=payment_coverage,
            distribution_match_history=distribution_match_history,
            distribution_period=period_range,
        )
        ticker_metrics = _app._portfolio_period_metrics(ticker_result)
        ticker_returns.append({
            "ticker": t,
            "return_pct": _clean(ticker_metrics.get("total_return_pct")) if ticker_metrics else None,
        })
    ticker_returns.sort(
        key=lambda row: row.get("return_pct")
        if row.get("return_pct") is not None
        else float("-inf"),
        reverse=True,
    )

    # ── Growth map and legacy heatmap ──
    # The treemap uses the same per-ticker return as the bars, but sizes each
    # tile by the latest tracked position value. Keeping this separate preserves
    # the compact ticker_returns contract used by the existing bar clients.
    treemap_values = {
        ticker: max(float(values.get(ticker) or 0), 0.0)
        for ticker in available_tickers
    }
    treemap_total = sum(treemap_values.values())
    treemap = []
    for row in ticker_returns:
        ticker = row["ticker"]
        market_value = treemap_values.get(ticker, 0.0)
        if market_value <= 0:
            continue
        treemap.append({
            "ticker": ticker,
            "return_pct": row.get("return_pct"),
            "market_value": _clean(round(market_value, 2)),
            "allocation_pct": _clean(round(market_value / treemap_total * 100, 2))
            if treemap_total > 0 else None,
            "quantity": _clean(round(float(quantities.get(ticker) or 0), 6)),
        })

    heatmap_tickers = [r["ticker"] for r in ticker_returns]
    heatmap_labels = [period_range["label"]]
    heatmap_values = [
        [next(row["return_pct"] for row in ticker_returns if row["ticker"] == t)]
        for t in heatmap_tickers
    ]

    # ── Correlation matrix ──
    daily_returns = close[available_tickers].ffill().pct_change().dropna(how="all")
    corr = daily_returns.corr()
    corr_tickers = list(corr.columns)
    corr_matrix = [[_clean(round(float(corr.iloc[i, j]), 3)) for j in range(len(corr_tickers))] for i in range(len(corr_tickers))]

    # ── Portfolio grade ──
    grade_info = {}
    grade_tickers = [
        t for t in available_tickers
        if t in adjusted.columns and len(adjusted[t].dropna()) >= 30
    ]
    if len(grade_tickers) >= 2:
        # Match the Dashboard: adjusted prices, current-value weights, and zero
        # return on dates before a newer holding has its first available quote.
        # Restricted to the charted window so these ratios cover the range the
        # cards print beside them — the raw download reaches further back (a
        # YTD/custom request over-fetches to anchor on the prior close), which
        # had the cards measuring one period and labelled with another.
        grade_adjusted = adjusted.reindex(chart_index)
        returns_for_grade = portfolio_returns_frame(grade_adjusted[grade_tickers])
        if len(returns_for_grade) >= 30:
            weights_arr = np.array([values.get(t, 0.0) for t in grade_tickers])
            bench_ret = (
                grade_adjusted[benchmark].pct_change().dropna()
                if benchmark in grade_adjusted.columns
                else None
            )
            pm = grade_portfolio(
                returns_for_grade, weights_arr, bench_ret,
                grading_settings=_app._request_grading_settings(),
            )
            g = pm.get("grade", {})
            grade_info = {
                "overall": g.get("overall", "N/A"),
                "score": _clean(g.get("score")),
                "sharpe": _clean(pm.get("sharpe")),
                "sortino": _clean(pm.get("sortino")),
            }

    # ── Benchmark metrics ──
    benchmark_metrics = {}
    if benchmark in adjusted.columns:
        # Same window as the portfolio ratios above, so the two are comparable
        # and both match the range shown on their cards.
        bench_window = adjusted[benchmark].reindex(chart_index).dropna()
        benchmark_metrics = {
            "sharpe": _clean(_sharpe(bench_window)),
            "sortino": _clean(_sortino(bench_window)),
        }

    def _clean_series(s):
        return [_clean(round(float(v), 2)) for v in s]

    return jsonify(
        portfolio_price={"dates": dates_str, "values": _clean_series(port_price_norm)},
        portfolio_total={"dates": dates_str, "values": _clean_series(port_total_norm)},
        benchmark_price={"dates": [d.strftime("%Y-%m-%d") for d in bench_price_norm.index] if len(bench_price_norm) else [], "values": _clean_series(bench_price_norm)},
        benchmark_total={"dates": [d.strftime("%Y-%m-%d") for d in bench_total_norm.index] if len(bench_total_norm) else [], "values": _clean_series(bench_total_norm)},
        benchmark_ticker=benchmark,
        ticker_returns=ticker_returns,
        treemap=treemap,
        heatmap={"tickers": heatmap_tickers, "windows": heatmap_labels, "values": heatmap_values},
        correlation={"tickers": corr_tickers, "matrix": corr_matrix},
        grade=grade_info,
        benchmark_metrics=benchmark_metrics,
        categories=categories,
        period_key=period_range["key"],
        period_label=period_range["label"],
        requested_start_date=period_range["start_date"],
        requested_end_date=period_range["end_date"],
        actual_start_date=dates_str[0] if dates_str else None,
        actual_end_date=dates_str[-1] if dates_str else None,
        portfolio_metrics=canonical_metrics,
        open_position_metrics=open_position_metrics,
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
