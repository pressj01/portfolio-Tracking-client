"""Portfolio Growth 2

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Portfolio Growth 2 ──────────────────────────────────────────────────────────

@_route("/api/growth-2/data", methods=["GET"])
def growth_2_data():
    """Portfolio value + invested timeline and P&L breakdown by source."""
    import math
    import warnings
    import yfinance as yf
    from datetime import datetime, timedelta
    warnings.filterwarnings("ignore")

    def _clean(v):
        if v is None:
            return None
        try:
            if math.isnan(v) or math.isinf(v):
                return None
        except (TypeError, ValueError):
            pass
        return v

    is_aggregate, profile_ids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(profile_ids))
    period_param = request.args.get("period", "1y").strip().lower()
    custom_start = request.args.get("start_date", "").strip()
    custom_end = request.args.get("end_date", "").strip()
    tickers_param = request.args.get("tickers", "")
    show_cost_basis = request.args.get("show_cost_basis", "true") == "true"
    show_trades = request.args.get("show_trades", "false") == "true"
    profit_mode = request.args.get("profit_mode", "dollar")
    group_profit_source = request.args.get("group_profit_source", "true") == "true"

    conn = _app.get_connection()
    # _basis_total_expr below reads the original_/broker_ basis columns, which
    # are added by migration. A dev database already has them, so skipping this
    # only breaks fresh installs and test fixtures.
    _app._ensure_basis_columns(conn)

    # Holdings and transactions share one scope so their position keys match;
    # the category tables below stay on the caller's own scope.
    position_profile_ids = _app._tracker_position_profile_ids(conn, profile_ids)
    position_placeholders = ",".join("?" * len(position_profile_ids))
    # Cost basis honours the basis-mode toggle, same as every other screen.
    # Reading raw purchase_value here made the Invested line disagree with the
    # Invested figure on Gains & Losses and Total Return for any holding whose
    # original and broker-adjusted basis differ.
    basis_total = _app._basis_total_expr("")
    rows = conn.execute(
        f"""SELECT ticker, profile_id, quantity, price_paid,
                  {basis_total} AS purchase_value, current_value,
                  purchase_date, import_date
           FROM all_account_info
           WHERE profile_id IN ({position_placeholders}) AND quantity > 0""",
        position_profile_ids,
    ).fetchall()

    cash_value = 0.0
    profile_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(profiles)").fetchall()
    }
    if "cash_value" in profile_cols:
        cash_profile_ids = _app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
        cash_placeholders = ",".join("?" * len(cash_profile_ids))
        cash_row = conn.execute(
            f"""SELECT COALESCE(SUM(cash_value), 0)
                FROM profiles
                WHERE id IN ({cash_placeholders})""",
            cash_profile_ids,
        ).fetchone()
        cash_value = float(cash_row[0] if cash_row else 0)

    cats = conn.execute(
        f"SELECT id, name FROM categories WHERE profile_id IN ({placeholders}) ORDER BY sort_order, name",
        profile_ids,
    ).fetchall()
    categories = [{"id": c["id"], "name": c["name"]} for c in cats]

    cat_map_rows = conn.execute(
        "SELECT tc.ticker, c.name AS category_name "
        "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
        f"WHERE tc.profile_id IN ({placeholders})", profile_ids
    ).fetchall()
    cat_map = {r["ticker"]: r["category_name"] for r in cat_map_rows}

    # Owner (profile_id=1) is the combined view: _tracker_position_profile_ids
    # resolves it to its source accounts so these transactions line up with the
    # holdings read above.
    txn_rows = conn.execute(
        f"""SELECT ticker, profile_id, transaction_type, transaction_date, shares,
                   price_per_share, fees, realized_gain
            FROM transactions
            WHERE profile_id IN ({position_placeholders})
            ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
        position_profile_ids,
    ).fetchall()
    payment_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
    payment_placeholders = ",".join("?" * len(payment_profile_ids))
    dividend_payment_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(dividend_payments)").fetchall()
    }
    payment_source_sql = "source" if "source" in dividend_payment_columns else "NULL AS source"
    payment_metadata_sql = _app._distribution_payment_metadata_select(conn)
    div_rows = conn.execute(
        f"""SELECT ticker, profile_id, payment_date, amount, {payment_source_sql},
                   {payment_metadata_sql}
            FROM dividend_payments
            WHERE profile_id IN ({payment_placeholders})
            ORDER BY payment_date""",
        payment_profile_ids,
    ).fetchall()

    conn.close()

    if not rows:
        return jsonify({"error": "No holdings found", "categories": categories, "tickers": []}), 400

    normalized_rows = []
    for raw_row in rows:
        row = dict(raw_row)
        row["ticker"] = _app._accounting_symbol_for_ticker(row.get("ticker"))
        normalized_rows.append(row)
    rows = normalized_rows

    normalized_txn_rows = []
    for raw_row in txn_rows:
        row = dict(raw_row)
        row["ticker"] = _app._accounting_symbol_for_ticker(row.get("ticker"))
        normalized_txn_rows.append(row)
    txn_rows = normalized_txn_rows

    all_tickers = sorted(set(r["ticker"] for r in rows))

    filter_tickers = None
    if tickers_param:
        filter_tickers = {
            _app._accounting_symbol_for_ticker(t)
            for t in tickers_param.split(",") if t.strip()
        }

    active_rows = [r for r in rows if not filter_tickers or r["ticker"] in filter_tickers]
    if not active_rows:
        return jsonify({"error": "No holdings after filter", "categories": categories, "tickers": all_tickers}), 400

    active_tickers = sorted(set(r["ticker"] for r in active_rows))
    quantities = {
        t: sum(float(r["quantity"] or 0) for r in active_rows if r["ticker"] == t)
        for t in active_tickers
    }
    cost_basis = {
        t: sum(float(r["purchase_value"] or 0) for r in active_rows if r["ticker"] == t)
        for t in active_tickers
    }

    # Build the transaction list before constructing the value timeline so a
    # ticker is never backfilled into dates before the portfolio owned it.
    txn_tickers = set(dict(tx)["ticker"] for tx in txn_rows)
    synthetic_txns = []
    for r in active_rows:
        t = r["ticker"]
        fallback_date = r["purchase_date"] or r["import_date"]
        if t not in txn_tickers and fallback_date:
            synthetic_txns.append({
                "ticker": t,
                "profile_id": r["profile_id"],
                "transaction_type": "BUY",
                "transaction_date": fallback_date,
                "shares": float(r["quantity"] or 0),
                "price_per_share": float(r["price_paid"] or 0),
                "fees": 0,
                "realized_gain": None,
            })
    all_txns = [dict(tx) for tx in txn_rows] + synthetic_txns
    return_scope_transactions = [
        dict(tx) for tx in all_txns
        if not filter_tickers
        or str(tx.get("ticker") or "").strip().upper() in active_tickers
    ]
    return_scope_tickers = sorted(
        set(active_tickers)
        | {
            str(tx.get("ticker") or "").strip().upper()
            for tx in return_scope_transactions
            if str(tx.get("ticker") or "").strip()
        }
    )

    ownership_starts = {}

    def _record_ownership_start(ticker, value):
        if ticker not in active_tickers or not value:
            return
        try:
            ts = pd.Timestamp(value)
            if ts.tzinfo is not None:
                ts = ts.tz_localize(None)
            ts = ts.normalize()
        except Exception:
            return
        current = ownership_starts.get(ticker)
        if current is None or ts < current:
            ownership_starts[ticker] = ts

    holding_start_by_ticker = {}
    for r in active_rows:
        start = r["purchase_date"] or r["import_date"]
        _record_ownership_start(r["ticker"], start)
        if not start:
            continue
        try:
            ts = pd.Timestamp(start)
            if ts.tzinfo is not None:
                ts = ts.tz_localize(None)
            holding_start_by_ticker[r["ticker"]] = ts.normalize()
        except Exception:
            pass
    # Trades dated before the current lot are a closed cycle. Using them as the
    # ownership start would draw today's cost basis back onto shares that were
    # already sold, which is the same skew Gains & Losses already refuses.
    for tx in all_txns:
        ticker = tx.get("ticker")
        floor = holding_start_by_ticker.get(ticker)
        tx_date = tx.get("transaction_date")
        if floor is not None and tx_date:
            try:
                ts = pd.Timestamp(tx_date)
                if ts.tzinfo is not None:
                    ts = ts.tz_localize(None)
                if ts.normalize() < floor:
                    continue
            except Exception:
                pass
        _record_ownership_start(ticker, tx_date)

    known_portfolio_start = min(ownership_starts.values()) if ownership_starts else None
    if known_portfolio_start is not None:
        for t in active_tickers:
            ownership_starts.setdefault(t, known_portfolio_start)

    tracker_inception_date = _app._portfolio_inception_date(
        [dict(row) for row in active_rows],
        return_scope_transactions,
    )
    try:
        period_range = _app._resolve_total_return_period(
            period_param,
            start_date=custom_start,
            end_date=custom_end,
            inception_date=tracker_inception_date,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    start_date = (
        datetime.strptime(period_range["start_date"], "%Y-%m-%d")
        if period_range["start_date"]
        else None
    )
    end_date = (
        datetime.strptime(period_range["end_date"], "%Y-%m-%d")
        if period_range["end_date"]
        else None
    )

    yahoo_by_ticker = {t: _app._yahoo_symbol_for_ticker(t) for t in return_scope_tickers}
    ticker_by_yahoo = {yf_t: t for t, yf_t in yahoo_by_ticker.items()}
    yahoo_tickers = list(dict.fromkeys(yahoo_by_ticker.values()))

    payment_policy = _app._distribution_payment_policy(
        div_rows,
        period_range,
        allowed_tickers=return_scope_tickers,
    )
    payment_covered_positions = payment_policy["covered_positions"]
    payment_fully_covered_positions = payment_policy["fully_covered_positions"]
    payment_coverage = payment_policy["coverage_by_position"]
    payment_events = payment_policy["replay_events"]
    try:
        raw, distribution_match_history = _app._tracker_market_window(
            _app._chunked_yf_download, yahoo_tickers, period_range, payment_events,
        )
        if raw.empty:
            return jsonify({"error": "No price data", "tickers": all_tickers}), 500
    except Exception as e:
        return jsonify({"error": str(e), "tickers": all_tickers}), 500

    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].dropna(how="all")
        adjusted_raw = (
            raw["Adj Close"].dropna(how="all")
            if "Adj Close" in raw.columns.get_level_values(0)
            else close.copy()
        )
        divs_raw = raw["Dividends"].fillna(0) if "Dividends" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
        cap_gains_raw = raw["Capital Gains"].fillna(0) if "Capital Gains" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
        splits_raw = raw["Stock Splits"].fillna(0) if "Stock Splits" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
    else:
        close = raw[["Close"]].dropna(how="all")
        close.columns = [yahoo_tickers[0]]
        adjusted_raw = raw[["Adj Close"]].dropna(how="all") if "Adj Close" in raw.columns else close.copy()
        adjusted_raw.columns = [yahoo_tickers[0]]
        divs_raw = raw[["Dividends"]].fillna(0) if "Dividends" in raw.columns else pd.DataFrame(0, index=close.index, columns=[yahoo_tickers[0]])
        divs_raw.columns = [yahoo_tickers[0]]
        cap_gains_raw = raw[["Capital Gains"]].fillna(0) if "Capital Gains" in raw.columns else pd.DataFrame(0, index=close.index, columns=[yahoo_tickers[0]])
        cap_gains_raw.columns = [yahoo_tickers[0]]
        splits_raw = raw[["Stock Splits"]].fillna(0) if "Stock Splits" in raw.columns else pd.DataFrame(0, index=close.index, columns=[yahoo_tickers[0]])
        splits_raw.columns = [yahoo_tickers[0]]

    splits_raw = _app._stock_split_history_for_period(
        yahoo_tickers,
        splits_raw,
        period_range,
        tracker_inception_date,
    )

    close = close.rename(columns=ticker_by_yahoo)
    adjusted_raw = adjusted_raw.rename(columns=ticker_by_yahoo)
    divs_raw = divs_raw.rename(columns=ticker_by_yahoo)
    cap_gains_raw = cap_gains_raw.rename(columns=ticker_by_yahoo)
    splits_raw = splits_raw.rename(columns=ticker_by_yahoo)
    if distribution_match_history is not None:
        distribution_match_history = distribution_match_history.rename(columns=ticker_by_yahoo)
    # yfinance (esp. when rate-limited across chunked downloads) can return the
    # same symbol as duplicate columns. That makes close[t] a DataFrame instead
    # of a Series, which later blows up float(series.iloc[-1]) with
    # "float() argument must be ... not 'Series'". Collapse dupes to one column.
    if close.columns.duplicated().any():
        close = close.loc[:, ~close.columns.duplicated()]
    if adjusted_raw.columns.duplicated().any():
        adjusted_raw = adjusted_raw.loc[:, ~adjusted_raw.columns.duplicated()]
    if divs_raw.columns.duplicated().any():
        divs_raw = divs_raw.loc[:, ~divs_raw.columns.duplicated()]
    if cap_gains_raw.columns.duplicated().any():
        cap_gains_raw = cap_gains_raw.loc[:, ~cap_gains_raw.columns.duplicated()]
    if splits_raw.columns.duplicated().any():
        splits_raw = splits_raw.loc[:, ~splits_raw.columns.duplicated()]
    if close.index.has_duplicates:
        close = close.loc[~close.index.duplicated(keep="last")]
    if adjusted_raw.index.has_duplicates:
        adjusted_raw = adjusted_raw.loc[~adjusted_raw.index.duplicated(keep="last")]
    if divs_raw.index.has_duplicates:
        divs_raw = divs_raw.loc[~divs_raw.index.duplicated(keep="last")]
    if cap_gains_raw.index.has_duplicates:
        cap_gains_raw = cap_gains_raw.loc[~cap_gains_raw.index.duplicated(keep="last")]
    if splits_raw.index.has_duplicates:
        splits_raw = splits_raw.loc[~splits_raw.index.duplicated(keep="last")]
    avail = [t for t in active_tickers if t in close.columns and not close[t].dropna().empty]
    if not avail:
        return jsonify({"error": "No price data for selected holdings", "tickers": all_tickers}), 500
    money_market_return_symbols = _app._money_market_symbols(
        return_scope_tickers,
        [dict(row) for row in active_rows],
    )
    return_avail = [
        t for t in return_scope_tickers
        if t in close.columns
        and (
            len(close[t].dropna()) >= 2
            or (t in money_market_return_symbols and not close[t].dropna().empty)
        )
    ]

    return_first_valid = close[return_avail].dropna(how="all").index[0]
    return_close = close[return_avail].loc[return_first_valid:]
    return_adj = adjusted_raw.reindex(
        index=return_close.index, columns=return_avail,
    )
    return_divs = divs_raw.reindex(
        index=return_close.index, columns=return_avail,
    ).fillna(0)
    return_cap_gains = cap_gains_raw.reindex(
        index=return_close.index, columns=return_avail,
    ).fillna(0)
    return_splits = splits_raw.reindex(columns=return_avail).fillna(0)

    # The separate today's-shares price window that used to be assembled here
    # (close_a/adj_a/divs_a/cap_gains_a) is gone with the projection that read
    # it. Everything charted now comes off the replayed series, which is built
    # on return_close below. The empty-window guard moved to that series.
    return_transactions = []
    for transaction in return_scope_transactions:
        row = dict(transaction)
        ticker = str(row.get("ticker") or "").strip().upper()
        row["market_symbol"] = ticker
        row["position_key"] = (row.get("profile_id", profile_ids[0]), ticker)
        return_transactions.append(row)

    return_holdings = []
    for holding in active_rows:
        row = dict(holding)
        ticker = str(row.get("ticker") or "").strip().upper()
        row["market_symbol"] = ticker
        row["position_key"] = (row.get("profile_id", profile_ids[0]), ticker)
        return_holdings.append(row)

    portfolio_return_result = _app._build_transaction_aware_portfolio_series(
        return_close,
        return_adj,
        return_divs,
        return_cap_gains,
        return_transactions,
        return_holdings,
        stock_splits=return_splits,
        actual_distribution_events=payment_events,
        actual_distribution_covered_positions=payment_covered_positions,
        actual_distribution_coverage=payment_coverage,
        distribution_match_history=distribution_match_history,
        distribution_period=period_range,
    )
    portfolio_return_metrics = _app._portfolio_period_metrics(portfolio_return_result)

    payment_sources = set(payment_policy["sources"])

    # The replay already resolves actual-vs-Yahoo income per account and date.
    # Reusing its cumulative dollar series prevents a second implementation
    # from dropping a weekend/holiday payment beyond the final quote.
    distribution_series = pd.to_numeric(
        pd.Series(
            portfolio_return_result.get("distribution_dollar_series") or [],
            index=return_close.index,
        ),
        errors="coerce",
    ).ffill().fillna(0)
    if portfolio_return_metrics is not None:
        portfolio_distribution = float(distribution_series.iloc[-1])
        portfolio_return_metrics["distribution_dollar"] = round(
            portfolio_distribution, 4,
        )
        portfolio_return_metrics["total_return_dollar"] = round(
            float(portfolio_return_metrics.get("price_return_dollar") or 0)
            + portfolio_distribution,
            4,
        )
        portfolio_return_metrics["distribution_source"] = _app._distribution_source_label(
            payment_covered_positions,
            return_transactions,
            return_holdings,
            payment_fully_covered_positions,
            portfolio_return_result["used_yahoo_in_broker_coverage"],
        )
        portfolio_return_metrics["payment_sources"] = sorted(payment_sources)

    tracker_indexes = [
        index for index, value in enumerate(portfolio_return_result["total"])
        if value is not None
    ]
    tracker_actual_start_date = (
        return_close.index[tracker_indexes[0]].strftime("%Y-%m-%d")
        if tracker_indexes
        else None
    )
    tracker_actual_end_date = (
        return_close.index[tracker_indexes[-1]].strftime("%Y-%m-%d")
        if tracker_indexes
        else None
    )

    # ── Charted portfolio value (replayed share counts * historical prices) ──
    # Taken from the same replay that produces the tracker return, so the value
    # chart, its Start/End Value cards, Total Return and Gains & Losses all read
    # one series. The former estimate projected *today's* share counts back over
    # history and masked each position off before its ownership start, which
    # understated the opening balance by everything bought during the period
    # (Owner YTD: $425,821 charted against a $563,684 actual opening balance).
    chart_index = (
        return_close.index[tracker_indexes]
        if tracker_indexes
        else return_close.index[:0]
    )
    chart_value = pd.Series(
        [portfolio_return_result["market_value"][index] for index in tracker_indexes],
        index=chart_index,
        dtype=float,
    ).ffill().fillna(0.0)

    if not len(chart_index):
        return jsonify({"error": "No data for selected period", "tickers": all_tickers}), 500

    # Cash is only meaningful against the whole account and only as a
    # present-day balance, so it is left out of a ticker-filtered view and of
    # any window that ends before today.
    use_current_value_scale = end_date is None or end_date.date() >= datetime.now().date()
    include_cash = not filter_tickers and use_current_value_scale
    if include_cash and cash_value:
        chart_value = chart_value + cash_value


    chart_invested = pd.Series(0.0, index=chart_index)
    for t in avail:
        owned_from = ownership_starts.get(t)
        if owned_from is None:
            chart_invested += cost_basis.get(t, 0)
        else:
            chart_invested.loc[chart_invested.index >= owned_from] += cost_basis.get(t, 0)

    # ── Build transaction timeline for trades overlay ──
    # Tickers that have explicit transaction records
    trade_points = []
    if show_trades and len(chart_index):
        for tx in all_txns:
            if tx["ticker"] not in avail:
                continue
            try:
                td = pd.Timestamp(tx["transaction_date"])
            except Exception:
                continue
            if td >= chart_index[0] and td <= chart_index[-1]:
                idx_pos = chart_index.searchsorted(td, side="right") - 1
                if idx_pos >= 0:
                    val_at = float(chart_value.iloc[idx_pos])
                    trade_points.append({
                        "date": tx["transaction_date"],
                        "value": round(val_at, 2),
                        "type": tx["transaction_type"],
                        "ticker": tx["ticker"],
                        "shares": float(tx["shares"] or 0),
                        "price": float(tx["price_per_share"] or 0),
                    })

    dates_str = [d.strftime("%Y-%m-%d") for d in chart_index]

    def _cs(s):
        return [_clean(round(float(v), 2)) for v in s]

    result = {
        "dates": dates_str,
        "portfolio_value": _cs(chart_value),
        "invested": _cs(chart_invested),
        "tickers": all_tickers,
        "categories": categories,
        "ticker_info": {t: {"category": cat_map.get(t, "Other"), "quantity": quantities.get(t, 0), "cost_basis": cost_basis.get(t, 0)} for t in avail},
        "trade_points": trade_points,
        "period_key": period_range["key"],
        "period_label": period_range["label"],
        "actual_start_date": dates_str[0] if dates_str else None,
        "actual_end_date": dates_str[-1] if dates_str else None,
        "tracker_actual_start_date": tracker_actual_start_date,
        "tracker_actual_end_date": tracker_actual_end_date,
        "tracker_coverage": {
            "transaction_count": portfolio_return_result["transaction_count"],
            "fallback_positions": portfolio_return_result["fallback_positions"],
            "inferred_opening_positions": portfolio_return_result["inferred_opening_positions"],
            "inferred_opening_detail": portfolio_return_result.get("inferred_opening_detail") or [],
            "inferred_closing_positions": portfolio_return_result["inferred_closing_positions"],
            "inferred_closing_detail": portfolio_return_result.get("inferred_closing_detail") or [],
            "split_adjusted_transactions": portfolio_return_result["split_adjusted_transactions"],
            "split_adjusted_positions": portfolio_return_result["split_adjusted_positions"],
            "missing_market_symbols": portfolio_return_result["missing_market_symbols"],
            "coverage_shortfall": portfolio_return_result.get("coverage_shortfall") or {},
            "fallback_date_sources": portfolio_return_result["fallback_date_sources"],
        },
        "requested_start_date": period_range["start_date"],
        "requested_end_date": period_range["end_date"],
        "cash_value": round(cash_value, 2) if include_cash else 0,
        "accounting_basis": "transaction_aware",
    }

    performance_dates = [
        return_close.index[index].strftime("%Y-%m-%d") for index in tracker_indexes
    ]
    tracker_price_dollar = pd.to_numeric(
        pd.Series(
            portfolio_return_result.get("price_gain_dollar_series") or [],
            index=return_close.index,
        ),
        errors="coerce",
    ).ffill().fillna(0)
    tracker_distribution_dollar = distribution_series.ffill().fillna(0)
    tracker_price_dollar = tracker_price_dollar.iloc[tracker_indexes]
    tracker_distribution_dollar = tracker_distribution_dollar.iloc[tracker_indexes]
    tracker_total_dollar = tracker_price_dollar + tracker_distribution_dollar

    # Realized P&L and fees are not separate components of a transaction-aware
    # return — a sale changes portfolio weights, it does not book a gain into
    # the index — so they are not reported. They used to ship as all-zero
    # series, which the client dutifully tested for significance and never drew.
    if profit_mode == "pct":
        tracker_price_pct = pd.Series([
            float(portfolio_return_result["price"][index]) - 100
            for index in tracker_indexes
        ], index=tracker_price_dollar.index)
        tracker_total_pct = pd.Series([
            float(portfolio_return_result["total"][index]) - 100
            for index in tracker_indexes
        ], index=tracker_price_dollar.index)
        result["performance"] = {
            "capital_gain": _cs(tracker_price_pct),
            "dividends": _cs(tracker_total_pct - tracker_price_pct),
            "total": _cs(tracker_total_pct),
        }
        result["profit_unit"] = "%"
    else:
        result["performance"] = {
            "capital_gain": _cs(tracker_price_dollar),
            "dividends": _cs(tracker_distribution_dollar),
            "total": _cs(tracker_total_dollar),
        }
        result["profit_unit"] = "$"
    result["performance_dates"] = performance_dates

    result["summary"] = {
        "start_value": (
            _clean(round(float(chart_value.iloc[0]), 2)) if len(chart_value) else None
        ),
        "end_value": (
            _clean(round(float(chart_value.iloc[-1]), 2)) if len(chart_value) else None
        ),
        "total_profit_amount": (
            _clean(round(float(portfolio_return_metrics["total_return_dollar"]), 2))
            if portfolio_return_metrics
            else None
        ),
        "total_profit_pct": (
            portfolio_return_metrics.get("total_return_pct")
            if portfolio_return_metrics
            else None
        ),
        "total_return_pct": (
            portfolio_return_metrics.get("total_return_pct")
            if portfolio_return_metrics
            else None
        ),
        "price_return_amount": (
            _clean(round(float(portfolio_return_metrics["price_return_dollar"]), 2))
            if portfolio_return_metrics
            else None
        ),
        "distribution_amount": (
            _clean(round(float(portfolio_return_metrics["distribution_dollar"]), 2))
            if portfolio_return_metrics
            else None
        ),
        "distribution_source": (
            portfolio_return_metrics.get("distribution_source")
            if portfolio_return_metrics
            else None
        ),
        "cash_value": round(cash_value, 2) if include_cash else 0,
    }

    # This page's End Value already carries cash, so the only thing left between
    # it and a broker's net liquidating value is any open option contract.
    result["summary"]["account_reconciliation"] = _app._account_value_reconciliation(
        is_aggregate,
        profile_ids,
        position_profile_ids,
        end_value=result["summary"]["end_value"],
        cash_included=include_cash,
        filtered=bool(filter_tickers),
        ends_today=use_current_value_scale,
    )

    # A per-ticker/per-category breakdown used to be computed here and shipped
    # as per_ticker/per_category. Nothing ever read it: the "Group by" control
    # on the page was wired to the request but not to any rendering, so the
    # only effect of changing it was a second round trip. It was also built on
    # the old today's-shares projection, so its lines would not have summed to
    # the tracker total now charted above. Rebuilding grouping on the replay is
    # a feature, not a repair, so the dead computation is simply gone.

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
