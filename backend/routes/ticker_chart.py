"""Ticker Return Chart

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import pandas as pd
import re
import sqlite3
import urllib.request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator




def _ticker_return_holding_context(conn, ticker):
    """Resolve the Dashboard holding represented by the current profile scope."""
    is_aggregate, profile_ids = _app.get_profile_filter()
    profile_ids = list(dict.fromkeys(int(pid) for pid in profile_ids))
    placeholders = ",".join("?" * len(profile_ids))
    ticker_aliases = _app._accounting_aliases_for_ticker(ticker)
    ticker_placeholders = ",".join("?" * len(ticker_aliases))

    if is_aggregate:
        basis_total = _app._basis_total_expr("a")
        row = conn.execute(
            f"""SELECT
                    MIN(NULLIF(a.purchase_date, '')) AS purchase_date,
                    MIN(NULLIF(a.import_date, '')) AS import_date,
                    CASE
                        WHEN SUM(COALESCE(a.quantity, 0)) > 0
                        THEN SUM({basis_total}) / SUM(COALESCE(a.quantity, 0))
                        ELSE 0
                    END AS price_paid,
                    MAX(NULLIF(a.description, '')) AS description
                FROM all_account_info a
                WHERE a.ticker IN ({ticker_placeholders})
                  AND a.profile_id IN ({placeholders})
                  AND COALESCE(a.quantity, 0) > 1e-9
                HAVING SUM(COALESCE({basis_total}, 0)) > 0""",
            list(ticker_aliases) + profile_ids,
        ).fetchone()
    else:
        row = conn.execute(
            f"""SELECT purchase_date, price_paid, description, quantity,
                      import_date,
                      purchase_value, original_price_paid, original_purchase_value,
                      broker_price_paid, broker_purchase_value
               FROM all_account_info
               WHERE ticker IN ({ticker_placeholders}) AND profile_id = ?
                 AND COALESCE(quantity, 0) > 1e-9""",
            list(ticker_aliases) + [profile_ids[0]],
        ).fetchone()
        if row:
            holding = dict(row)
            selected_total = _app._basis_fallback_total(holding)
            if not selected_total or selected_total <= 0:
                row = None
            else:
                holding["price_paid"] = _app._basis_fallback_price(holding)
                row = holding

    history_profile_ids = _app._position_history_profile_ids(conn, is_aggregate, profile_ids)
    history_placeholders = ",".join("?" * len(history_profile_ids))
    txn_row = conn.execute(
        f"""SELECT transaction_date, price_per_share
            FROM transactions
            WHERE ticker IN ({ticker_placeholders})
              AND profile_id IN ({history_placeholders})
              AND UPPER(COALESCE(transaction_type, '')) = 'BUY'
              AND shares > 0
              AND price_per_share > 0
              AND date(transaction_date) IS NOT NULL
            ORDER BY date(transaction_date), {_app._transaction_order_expression(conn)}, id
            LIMIT 1""",
        list(ticker_aliases) + history_profile_ids,
    ).fetchone()
    return row, txn_row


@_route("/api/ticker-return/<ticker>", methods=["GET"])
def ticker_return_chart(ticker):
    """Return the same transaction-aware price/total-return index as Total Return.

    This powers the holding modal on the main dashboard.  Keeping it on the
    shared portfolio-series engine means a holding's chart can be reconciled
    directly with that holding on Total Return: dated purchases and sales alter
    weights without being performance, while adjusted close supplies the
    dividend-reinvested total-return leg.
    """
    import warnings
    import yfinance as yf
    warnings.filterwarnings("ignore")

    ticker = ticker.strip().upper()
    period = request.args.get("period", "1y").strip().lower()
    custom_start = request.args.get("start_date", "").strip()
    custom_end = request.args.get("end_date", "").strip()
    conn = _app.get_connection()
    try:
        row, txn_row = _ticker_return_holding_context(conn, ticker)
        is_aggregate, profile_ids = _app.get_profile_filter()
        profile_ids = _app._position_history_profile_ids(conn, is_aggregate, profile_ids)
        placeholders = ",".join("?" * len(profile_ids))
        ticker_aliases = _app._accounting_aliases_for_ticker(ticker)
        ticker_placeholders = ",".join("?" * len(ticker_aliases))
        holding_rows = conn.execute(
            f"""SELECT ticker, profile_id, quantity, purchase_date, import_date
                FROM all_account_info
                WHERE ticker IN ({ticker_placeholders})
                  AND profile_id IN ({placeholders})
                  AND COALESCE(quantity, 0) > 1e-9""",
            list(ticker_aliases) + profile_ids,
        ).fetchall()
        transaction_rows = conn.execute(
            f"""SELECT ticker, profile_id, transaction_type, transaction_date,
                       shares, price_per_share, fees, notes
                FROM transactions
                WHERE ticker IN ({ticker_placeholders})
                  AND profile_id IN ({placeholders})
                  AND transaction_date IS NOT NULL
                ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
            list(ticker_aliases) + profile_ids,
        ).fetchall()
    finally:
        conn.close()

    if not row:
        return jsonify({"error": f"No data found for {ticker}"}), 404

    purchase_date = pd.to_datetime(row["purchase_date"], errors="coerce")
    purchase_date_known = not pd.isna(purchase_date)
    price_paid = float(row["price_paid"] or 0)
    description = row["description"] or ticker

    if pd.isna(purchase_date) and txn_row:
        purchase_date = pd.to_datetime(txn_row["transaction_date"], errors="coerce")
        price_paid = float(txn_row["price_per_share"] or 0)
        purchase_date_known = not pd.isna(purchase_date)
    if pd.isna(purchase_date):
        import_date = row["import_date"] if "import_date" in row.keys() else None
        purchase_date = pd.to_datetime(import_date, errors="coerce")
    if price_paid <= 0 and txn_row:
        price_paid = float(txn_row["price_per_share"] or 0)

    if price_paid <= 0:
        return jsonify({"error": f"Missing purchase price for {ticker}"}), 404

    # The chart headline uses the displayed purchase date, but its history
    # must include every recorded ownership event.  Otherwise a partial sell
    # or a later-added transaction can make this holding chart start later
    # than the same holding on Total Return.
    ownership_dates = [] if pd.isna(purchase_date) else [purchase_date]
    for holding in holding_rows:
        for field in ("purchase_date", "import_date"):
            value = pd.to_datetime(holding[field], errors="coerce")
            if not pd.isna(value):
                ownership_dates.append(value)
    for transaction in transaction_rows:
        value = pd.to_datetime(transaction["transaction_date"], errors="coerce")
        if not pd.isna(value):
            ownership_dates.append(value)
    history_start = min(ownership_dates) if ownership_dates else pd.Timestamp.today()
    start_str = None if pd.isna(purchase_date) else purchase_date.strftime("%Y-%m-%d")
    try:
        period_range = _app._resolve_total_return_period(
            period,
            start_date=custom_start,
            end_date=custom_end,
            inception_date=history_start.strftime("%Y-%m-%d"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    # Detect ticker rename (e.g. TOPW → WPAY)
    accounting_ticker = _app._accounting_symbol_for_ticker(ticker)
    dl_ticker = _app._yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
    try:
        _info = _app._yf_ticker(ticker).info or {}
        _new_sym = (_info.get("symbol") or "").upper()
        if _new_sym and _new_sym != ticker:
            dl_ticker = _new_sym
    except Exception:
        pass

    try:
        raw = _app._chunked_yf_download(
            dl_ticker,
            **period_range["yf_kwargs"],
            progress=False,
            auto_adjust=False,
            actions=True,
        )
    except Exception as e:
        return jsonify({"error": f"Yahoo Finance error for {ticker}: {str(e)}"}), 404

    if raw.empty:
        return jsonify({"error": f"No Yahoo Finance data for {ticker}"}), 404

    try:
        def _field_series(field, fallback=None):
            available_fields = (
                raw.columns.get_level_values(0)
                if isinstance(raw.columns, pd.MultiIndex)
                else raw.columns
            )
            if field not in available_fields:
                return fallback
            values = raw[field]
            if isinstance(values, pd.DataFrame):
                if dl_ticker in values.columns:
                    values = values[dl_ticker]
                elif ticker in values.columns:
                    values = values[ticker]
                else:
                    values = values.iloc[:, 0]
            return pd.to_numeric(values, errors="coerce")

        close_col = _field_series("Close")
        if close_col is None or len(close_col.dropna()) < 2:
            return jsonify({"error": f"Not enough price history for {ticker}"}), 404
        adjusted_col = _field_series("Adj Close", close_col)
        divs_col = _field_series("Dividends", pd.Series(0.0, index=close_col.index))
        cap_gains_col = _field_series("Capital Gains", pd.Series(0.0, index=close_col.index))
        splits_col = _field_series("Stock Splits", pd.Series(0.0, index=close_col.index))
        close_frame = pd.DataFrame({dl_ticker: close_col})
        adjusted_frame = pd.DataFrame({dl_ticker: adjusted_col}).reindex(close_frame.index)
        divs_frame = pd.DataFrame({dl_ticker: divs_col}).reindex(close_frame.index).fillna(0)
        cap_gains_frame = pd.DataFrame({dl_ticker: cap_gains_col}).reindex(close_frame.index).fillna(0)
        splits_frame = pd.DataFrame({dl_ticker: splits_col}).fillna(0)
        splits_frame = _app._stock_split_history_for_period(
            [dl_ticker],
            splits_frame,
            period_range,
            history_start.strftime("%Y-%m-%d"),
        )

        canonical_transactions = []
        for raw_row in transaction_rows:
            tx = dict(raw_row)
            tx["ticker"] = accounting_ticker
            tx["market_symbol"] = dl_ticker
            tx["position_key"] = (tx.get("profile_id"), accounting_ticker)
            canonical_transactions.append(tx)
        canonical_holdings = []
        for raw_row in holding_rows:
            holding = dict(raw_row)
            holding["ticker"] = accounting_ticker
            holding["market_symbol"] = dl_ticker
            holding["position_key"] = (holding.get("profile_id"), accounting_ticker)
            canonical_holdings.append(holding)

        # When ownership began is unknown, an import timestamp is only a
        # tracking marker; it must not collapse YTD/1Y/etc. to one market day.
        # Show the ticker's market return over the requested window instead.
        # The current share count is sufficient because a single-security
        # percentage return is independent of position size.
        return_basis = "owned_period"
        if not purchase_date_known:
            return_basis = "market_period"
            market_seed_date = close_frame.index[0].date().isoformat()
            canonical_transactions = []
            for holding in canonical_holdings:
                holding["purchase_date"] = market_seed_date
                holding["import_date"] = None

        series = _app._build_transaction_aware_portfolio_series(
            close_frame, adjusted_frame, divs_frame, cap_gains_frame,
            canonical_transactions, canonical_holdings,
            stock_splits=splits_frame,
        )
        valid_indexes = [
            index for index, value in enumerate(series["total"])
            if value is not None
        ]
        if len(valid_indexes) < 2 and return_basis == "owned_period":
            # A genuinely recent purchase can have only one owned close even
            # though the selected market window has ample history. Keep the
            # chart useful by falling back to ticker performance, clearly
            # labelled as such in the response/UI.
            return_basis = "market_period"
            market_seed_date = close_frame.index[0].date().isoformat()
            for holding in canonical_holdings:
                holding["purchase_date"] = market_seed_date
                holding["import_date"] = None
            series = _app._build_transaction_aware_portfolio_series(
                close_frame, adjusted_frame, divs_frame, cap_gains_frame,
                [], canonical_holdings, stock_splits=splits_frame,
            )
            valid_indexes = [
                index for index, value in enumerate(series["total"])
                if value is not None
            ]
        if len(valid_indexes) < 2:
            return jsonify({
                "ticker": ticker,
                "description": description,
                "purchase_date": start_str,
                "price_paid": price_paid,
                "return_basis": return_basis,
                "history_pending": True,
                "message": (
                    "Owned-period return history needs at least two market closes. "
                    "It will appear after another close, or after earlier purchase "
                    "history is added."
                ),
                "effective_start_date": series.get("actual_start_date"),
                "effective_end_date": series.get("actual_end_date"),
                "requested_start_date": period_range.get("start_date"),
                "requested_end_date": period_range.get("end_date"),
                "period_key": period_range.get("key"),
                "period_label": (
                    "Since Purchase"
                    if period_range.get("key") == "all"
                    else period_range.get("label")
                ),
            })
        first_index, last_index = valid_indexes[0], valid_indexes[-1]
        dates = close_frame.index[first_index:last_index + 1].strftime("%Y-%m-%d").tolist()
        price_return = [
            round(float(value) - 100, 2) if value is not None else None
            for value in series["price"][first_index:last_index + 1]
        ]
        total_return = [
            round(float(value) - 100, 2) if value is not None else None
            for value in series["total"][first_index:last_index + 1]
        ]

        return jsonify({
            "ticker": ticker,
            "description": description,
            "purchase_date": start_str,
            "price_paid": price_paid,
            "return_basis": return_basis,
            "dates": dates,
            "price_return": price_return,
            "total_return": total_return,
            "effective_start_date": series.get("actual_start_date"),
            "effective_end_date": series.get("actual_end_date"),
            "requested_start_date": period_range.get("start_date"),
            "requested_end_date": period_range.get("end_date"),
            "period_key": period_range.get("key"),
            "period_label": (
                "Since Purchase"
                if period_range.get("key") == "all"
                else period_range.get("label")
            ),
            "calculation_method": (
                "Purchase date unavailable: selected-period ticker market return; "
                "total return uses dividend-reinvested adjusted prices."
                if return_basis == "market_period"
                else "Same transaction-aware return and selected date window as Total Return: dated buys and sells change weights without counting as performance; total return uses dividend-reinvested adjusted prices."
            ),
        })
    except Exception as e:
        return jsonify({"error": f"Could not compute return data for {ticker}: {str(e)}"}), 500


@_route("/api/ticker-return-1y/<ticker>", methods=["GET"])
def ticker_return_1y(ticker):
    """Return 1-year price return % and total return % for any ticker (no portfolio required)."""
    import warnings
    import yfinance as yf
    warnings.filterwarnings("ignore")

    ticker = ticker.strip().upper()
    start_date = (pd.Timestamp.now() - pd.DateOffset(years=1)).strftime("%Y-%m-%d")

    dl_ticker = _app._yahoo_symbol_for_ticker(ticker)
    description = ticker
    try:
        _info = _app._yf_ticker(dl_ticker).info or {}
        description = _info.get("longName") or _info.get("shortName") or ticker
        _new_sym = (_info.get("symbol") or "").upper()
        if _new_sym and _new_sym != dl_ticker:
            dl_ticker = _new_sym
    except Exception:
        pass

    try:
        raw = _app._chunked_yf_download(dl_ticker, start=start_date, progress=False, auto_adjust=False, actions=True)
    except Exception as e:
        return jsonify({"error": f"Yahoo Finance error for {ticker}: {str(e)}"}), 404

    if raw.empty:
        return jsonify({"error": f"No Yahoo Finance data for {ticker}"}), 404

    try:
        close_col, divs_col = _app._research_price_and_dividend_series(raw, dl_ticker)

        if len(close_col) < 2:
            return jsonify({"error": f"Not enough price history for {ticker}"}), 404

        start_price = float(close_col.iloc[0])
        if start_price <= 0:
            return jsonify({"error": f"Invalid start price for {ticker}"}), 404

        cum_divs = divs_col.cumsum()
        price_return = ((close_col - start_price) / start_price * 100).round(2)
        total_return = ((close_col - start_price + cum_divs) / start_price * 100).round(2)

        return jsonify({
            "ticker": dl_ticker,
            "requested_ticker": ticker,
            "description": description,
            "start_price": round(start_price, 2),
            "dates": close_col.index.strftime("%Y-%m-%d").tolist(),
            "price_return": price_return.tolist(),
            "total_return": total_return.tolist(),
        })
    except Exception as e:
        return jsonify({"error": f"Could not compute return data for {ticker}: {str(e)}"}), 500


@_route("/api/ticker-return-1y-bulk", methods=["GET"])
def ticker_return_1y_bulk():
    """Return the last 1-year total return % for a list of tickers in one call."""
    import warnings
    import yfinance as yf
    warnings.filterwarnings("ignore")

    tickers_param = request.args.get("tickers", "")
    tickers = [t.strip().upper() for t in tickers_param.split(",") if t.strip()]
    if not tickers:
        return jsonify({})

    start_date = (pd.Timestamp.now() - pd.DateOffset(years=1)).strftime("%Y-%m-%d")

    # Map each portfolio ticker to its Yahoo download symbol
    dl_map = {t: _app._yahoo_symbol_for_ticker(t) for t in tickers}
    dl_symbols = list(set(dl_map.values()))

    try:
        raw = _app._chunked_yf_download(dl_symbols, start=start_date,
                                   auto_adjust=False, actions=True, group_by="ticker")
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    result = {}
    for ticker, dl_ticker in dl_map.items():
        try:
            if len(dl_symbols) == 1:
                ticker_raw = raw
            else:
                if dl_ticker not in raw.columns.get_level_values(0):
                    continue
                ticker_raw = raw[dl_ticker]

            close_col, divs_col = _app._research_price_and_dividend_series(ticker_raw, dl_ticker)
            if len(close_col) < 2:
                continue
            start_price = float(close_col.iloc[0])
            if start_price <= 0:
                continue
            cum_divs = divs_col.cumsum()
            total_ret = float((close_col.iloc[-1] - start_price + cum_divs.iloc[-1]) / start_price * 100)
            result[ticker] = round(total_ret, 2)
        except Exception:
            pass

    return jsonify(result)


def _research_market_price(yf_ticker_obj, info, symbol):
    """Resolve a current market price when Yahoo's quote summary is sparse.

    Security Research and the ETF Comparer both need a current price to express
    distributions as periodic and annualized yields.  The quote summary is the
    fastest source, but newer ETFs can have a complete distribution record with
    no quote fields, so fall back to fast_info and then the market-data download.
    """
    price = _app._research_money(
        _app._research_info_value(info or {}, "regularMarketPrice", "currentPrice", "previousClose")
    )
    if price is not None and price > 0:
        return price

    try:
        fast_info = yf_ticker_obj.fast_info
        price = _app._research_money(
            getattr(fast_info, "last_price", None)
            or (fast_info.get("last_price") if hasattr(fast_info, "get") else None)
            or getattr(fast_info, "previous_close", None)
            or (fast_info.get("previous_close") if hasattr(fast_info, "get") else None)
        )
        if price is not None and price > 0:
            return price
    except Exception:
        pass

    try:
        frame = _app._chunked_yf_download(
            [symbol], period="5d", interval="1d", auto_adjust=False, progress=False,
        )
        closes = frame.get("Close") if frame is not None and not frame.empty else None
        if isinstance(closes, pd.DataFrame):
            closes = closes[symbol] if symbol in closes.columns else closes.iloc[:, 0]
        closes = pd.to_numeric(closes, errors="coerce").dropna()
        if not closes.empty:
            price = _app._research_money(closes.iloc[-1])
            if price is not None and price > 0:
                return price
    except Exception:
        pass
    return None


_RESEARCH_FREQUENCY_LABELS = {
    "D": "Daily",
    "W": "Weekly",
    "M": "Monthly",
    "Q": "Quarterly",
    "SA": "Semiannual",
    "A": "Annual",
}


def _research_initial_dividend_frequency(ticker):
    code = _app._INITIAL_DIVIDEND_FREQUENCY_CODES.get((ticker or "").strip().upper())
    return _RESEARCH_FREQUENCY_LABELS.get(code)


def _holding_table_dividend_fields(*tickers):
    """Dividend metadata from the Holding table when this ticker is held.

    Security Research and the comparer chart use the holding row whenever the
    current profile owns the ticker. DRMY is weekly, and locked, on that row;
    issuer research must not replace it with a misread Annual cadence.
    """
    symbols = []
    for ticker in tickers:
        value = str(ticker or "").strip().upper()
        if not value:
            continue
        aliases = [value]
        try:
            aliases.extend(_app._accounting_aliases_for_ticker(value) or [])
        except Exception:
            pass
        for alias in aliases:
            alias = str(alias or "").strip().upper()
            if alias and alias not in symbols:
                symbols.append(alias)
    if not symbols:
        return None

    try:
        _is_aggregate, profile_ids = _app.get_profile_filter()
    except Exception:
        return None
    profile_ids = [int(pid) for pid in (profile_ids or []) if pid is not None]
    if not profile_ids:
        return None

    conn = _app.get_connection()
    try:
        conn.row_factory = sqlite3.Row
        ticker_placeholders = ",".join("?" * len(symbols))
        profile_placeholders = ",".join("?" * len(profile_ids))
        rows = conn.execute(
            f"""SELECT div_frequency, div_frequency_locked, quantity
                FROM all_account_info
                WHERE UPPER(ticker) IN ({ticker_placeholders})
                  AND profile_id IN ({profile_placeholders})
                  AND COALESCE(quantity, 0) > 1e-9
                ORDER BY COALESCE(div_frequency_locked, 0) DESC,
                         COALESCE(quantity, 0) DESC""",
            symbols + profile_ids,
        ).fetchall()
    except Exception:
        return None
    finally:
        conn.close()

    if not rows:
        return None

    chosen = None
    for row in rows:
        freq = str(row["div_frequency"] or "").strip()
        if freq:
            chosen = row
            break
    if chosen is None:
        chosen = rows[0]

    freq = str(chosen["div_frequency"] or "").strip()
    label = _RESEARCH_FREQUENCY_LABELS.get(freq.upper(), freq) if freq else None
    return {
        "held": True,
        "dividend_frequency": label,
    }


def _apply_holding_table_dividends(response, *tickers):
    """Prefer Holding-table dividend frequency when the current profile holds the ticker."""
    holding = _holding_table_dividend_fields(*tickers)
    if not holding:
        return response
    if holding.get("dividend_frequency"):
        response["dividend_frequency"] = holding["dividend_frequency"]
        response["distribution_frequency"] = holding["dividend_frequency"]
        response["holding_frequency"] = holding["dividend_frequency"]
    response["held"] = True
    return response


def _research_dividend_frequency(dividends, ticker=None):
    if dividends is None or dividends.empty:
        return _research_initial_dividend_frequency(ticker)
    divs = dividends[dividends > 0].dropna()
    if divs.empty:
        return _research_initial_dividend_frequency(ticker)

    dates = list(dict.fromkeys(divs.sort_index().index))[-9:]
    if len(dates) < 2:
        return (
            _research_initial_dividend_frequency(ticker)
            or "Annual/Irregular"
        )

    gaps = sorted(
        abs((dates[i] - dates[i - 1]).total_seconds()) / 86400.0
        for i in range(1, len(dates))
    )
    median_gap = gaps[len(gaps) // 2]
    if median_gap <= 3:
        return "Daily"
    if median_gap <= 10:
        return "Weekly"
    if median_gap <= 45:
        return "Monthly"
    if median_gap <= 115:
        return "Quarterly"
    if median_gap <= 240:
        return "Semiannual"
    return "Annual"


def _fetch_neos_top_holdings(ticker, limit=25):
    """Fetch the full NEOS holdings CSV and keep the top securities rows."""
    import csv
    import requests
    from io import StringIO

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return []

    url = f"https://neosfunds.com/wp-admin/admin-ajax.php?action=download_holdings_csv&ticker={ticker}"
    try:
        resp = requests.get(url, timeout=15, headers={"User-Agent": "PortfolioTrackingClient/1.0"})
        resp.raise_for_status()
    except Exception:
        return []

    try:
        reader = csv.DictReader(StringIO(resp.text or ""))
    except Exception:
        return []

    rows = []
    for row in reader:
        symbol = (row.get("StockTicker") or "").strip()
        name = (row.get("SecurityName") or "").strip()
        if not symbol or symbol.lower() in {"cash&other", "cash"}:
            continue
        if name.lower() in {"cash & other", "cash and other"}:
            continue
        try:
            weight = round(float((row.get("Weightings") or "").replace("%", "").strip()), 2)
        except Exception:
            weight = None
        rows.append({
            "symbol": symbol,
            "name": name or symbol,
            "weight_pct": weight,
        })
        if len(rows) >= limit:
            break
    return rows


def _income_blast_number(value):
    text = str(value or "").strip()
    if not text or text.lower() in {"null", "nan", "n/a", "--", "-"}:
        return None
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def _income_blast_page(ticker):
    import requests

    ticker = (ticker or "").strip().lower()
    if not ticker:
        return "", None

    url = f"https://www.incomeblastetfs.com/etf/{ticker}"
    try:
        resp = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 PortfolioTrackingClient/1.0"})
        if resp.status_code == 404:
            return "", url
        resp.raise_for_status()
        return resp.text or "", url
    except Exception:
        return "", url


def _income_blast_csv_url(html_text):
    import html as html_lib

    if not html_text:
        return None
    match = re.search(
        r"https://docs\.google\.com/spreadsheets/export\?[^\"'<> ]*exportFormat=csv[^\"'<> ]*",
        html_text,
        flags=re.I,
    )
    if match:
        return html_lib.unescape(match.group(0))
    match = re.search(r'href=["\']([^"\']*docs\.google\.com/spreadsheets/export[^"\']*)["\']', html_text, flags=re.I)
    return html_lib.unescape(match.group(1)) if match else None


def _fetch_income_blast_csv_holdings(csv_url, limit=25):
    import csv
    import requests
    from io import StringIO

    if not csv_url:
        return []
    try:
        resp = requests.get(csv_url, timeout=20, headers={"User-Agent": "Mozilla/5.0 PortfolioTrackingClient/1.0"})
        resp.raise_for_status()
    except Exception:
        return []

    try:
        reader = csv.DictReader(StringIO(resp.text or ""))
    except Exception:
        return []

    rows = []
    for row in reader:
        symbol = (row.get("Stock Ticker") or row.get("Ticker") or row.get("CUSIP") or "").strip()
        name = (row.get("Security Name") or row.get("Security Description") or "").strip()
        if not symbol and not name:
            continue
        weight = _income_blast_number(row.get("Weightings") or row.get("% of Funds") or row.get("Weight"))
        rows.append({
            "symbol": symbol or name,
            "name": name or symbol,
            "weight_pct": round(weight, 2) if weight is not None else None,
        })

    rows.sort(key=lambda r: (r["weight_pct"] is not None, r["weight_pct"] or -999999), reverse=True)
    return rows[:limit]


def _income_blast_text_from_html(html_text):
    import html as html_lib

    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", html_text or "")
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|td|th|h[1-6]|section|a)>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _fetch_income_blast_table_holdings(html_text, limit=25):
    text = _income_blast_text_from_html(html_text)
    section = _vistashares_section(
        text,
        r"Holdings\s+As of:.*?Ticker\s+Security Description\s+CUSIP / ISIN\s+% of Funds\s+Shares\s+Market Value\s+(.*?)\s+Fund holdings and allocations",
    )
    if not section:
        return []

    lines = [line.strip() for line in section.splitlines() if line.strip()]
    rows = []
    i = 0
    while i + 5 < len(lines):
        symbol, name, _cusip, weight_text, _shares, _market_value = lines[i:i + 6]
        weight = _income_blast_number(weight_text)
        if symbol and name and weight is not None:
            rows.append({
                "symbol": symbol,
                "name": name,
                "weight_pct": round(weight, 2),
            })
            i += 6
        else:
            i += 1

    rows.sort(key=lambda r: (r["weight_pct"] is not None, r["weight_pct"] or -999999), reverse=True)
    return rows[:limit]


def _fetch_income_blast_top_holdings(ticker, limit=25):
    """Fetch Tuttle Capital Income Blast holdings from the official fund page."""
    html_text, _url = _income_blast_page(ticker)
    if not html_text:
        return []

    rows = _fetch_income_blast_csv_holdings(_income_blast_csv_url(html_text), limit=limit)
    if rows:
        return rows
    return _fetch_income_blast_table_holdings(html_text, limit=limit)


# Distributions table token: an issuer date ("Jul 2, 2026") or a per-share amount.
_INCOME_BLAST_DIST_TOKEN_RE = re.compile(
    r"(?P<date>[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4})|(?P<amt>\d+\.\d{2,6})"
)


def _fetch_income_blast_distribution_snapshot(ticker):
    """Fetch official Tuttle Capital distribution data from incomeblastetfs.com.

    Each fund page publishes a Distributions table with Declaration / Record /
    Ex-Date / Pay Date / Amount columns.  Parsing the declared rows lets the
    dashboard dividend calendar use the issuer's real ex/pay dates and amount
    instead of a Yahoo-based estimate, which mis-dates the weekly pay by weeks.
    Returns None so callers transparently fall back to Yahoo when the page is
    unavailable or its layout has changed.
    """
    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    html_text, _url = _income_blast_page(ticker)
    if not html_text:
        return None

    text = _income_blast_text_from_html(html_text)
    if not _app._is_tuttle_capital_fund(ticker, text):
        return None
    distribution_rate_pct = _app._research_pct(
        _vistashares_match(
            text,
            r"Distribution Rate\s+([0-9.]+)\s+X\.XX%",
        )
    )

    header = re.search(r"Ex-Date\s*\n\s*Pay Date\s*\n\s*Amount\b", text, re.S)
    if not header:
        return None

    rest = text[header.end():]
    tail = re.search(
        r"(The Fund currently expects|Distributions include a return of capital|\nHoldings\b)",
        rest,
        re.S,
    )
    region = rest[: tail.start()] if tail else rest

    # Distribution frequency straight from the issuer's distribution-policy text.
    freq = None
    disc = rest.lower()
    if "weekly basis" in disc or "on a weekly" in disc:
        freq = "W"
    elif "monthly basis" in disc or "on a monthly" in disc:
        freq = "M"
    elif "quarterly basis" in disc or "on a quarterly" in disc:
        freq = "Q"

    # Each declared row is 4 dates (Declaration, Record, Ex, Pay) then the amount.
    rows = []
    dates = []
    for match in _INCOME_BLAST_DIST_TOKEN_RE.finditer(region):
        if match.group("date"):
            ts = pd.to_datetime(match.group("date"), format="%b %d, %Y", errors="coerce")
            if pd.isna(ts):
                continue
            dates.append(ts.normalize())
            if len(dates) > 4:
                dates = dates[-4:]
        else:
            if len(dates) >= 4:
                _decl, _record, ex_ts, pay_ts = dates[-4:]
                rows.append((ex_ts, float(match.group("amt")), pay_ts))
            dates = []

    if not rows:
        return None

    rows.sort(key=lambda item: item[0])
    history = pd.Series(
        [amount for _ex, amount, _pay in rows],
        index=pd.DatetimeIndex([ex for ex, _amount, _pay in rows]),
    )
    history = history[~history.index.duplicated(keep="last")].sort_index()
    pay_map = {ex.normalize(): pay for ex, _amount, pay in rows}

    # Median declared ex->pay lag so projected (future) pay dates follow the
    # fund's real cadence (e.g. DRMP pays the Monday after a Thu/Fri ex-date)
    # instead of the generic "next business day" weekly assumption.
    lags = sorted(
        int((pay.normalize() - ex.normalize()).days)
        for ex, _amount, pay in rows
        if pay is not None and pay.normalize() >= ex.normalize()
        and 0 <= int((pay.normalize() - ex.normalize()).days) <= 14
    )
    pay_lag_days = None
    if lags:
        mid = len(lags) // 2
        pay_lag_days = lags[mid] if len(lags) % 2 else round((lags[mid - 1] + lags[mid]) / 2)

    # Surface the nearest upcoming declared row when one exists, else the latest.
    today = pd.Timestamp.now().normalize()
    chosen_ex = history.index[-1]
    upcoming = sorted(ex for ex in history.index if ex >= today)
    if upcoming:
        chosen_ex = upcoming[0]
    chosen_pay = pay_map.get(chosen_ex.normalize())

    if not freq:
        freq = _app._infer_dividend_frequency_from_history(history)

    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.loc[chosen_ex]),
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": freq or "W",
        "history": history,
        "pay_lag_days": pay_lag_days,
        "distribution_rate_pct": distribution_rate_pct,
        "source": "Income Blast (Tuttle Capital)",
    }


def _strip_html_text(value):
    import html
    import re

    text = re.sub(r"(?s)<!--.*?-->", "", str(value or ""))
    text = re.sub(r"(?s)<[^>]+>", "", text)
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


def _fetch_stockanalysis_top_holdings(ticker, limit=25):
    """Fetch the free Top 25 holdings table exposed on StockAnalysis ETF pages."""
    import re
    import requests

    ticker = (ticker or "").strip().lower()
    if not ticker:
        return []

    url = f"https://stockanalysis.com/etf/{ticker}/holdings/"
    try:
        resp = requests.get(url, timeout=15, headers={"User-Agent": "PortfolioTrackingClient/1.0"})
        if resp.status_code == 404:
            # CEFs live under /stocks/ on StockAnalysis, not /etf/
            alt_url = f"https://stockanalysis.com/stocks/{ticker}/holdings/"
            try:
                resp = requests.get(alt_url, timeout=15, headers={"User-Agent": "PortfolioTrackingClient/1.0"})
                if resp.status_code != 200:
                    return []
            except Exception:
                return []
        else:
            resp.raise_for_status()
    except Exception:
        return []

    html = resp.text or ""
    start = html.lower().find("top 25 holdings")
    if start >= 0:
        html = html[start:]

    rows = []
    for row_html in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", html):
        cells = re.findall(r"(?is)<td[^>]*>(.*?)</td>", row_html)
        if len(cells) < 4:
            continue

        rank = _strip_html_text(cells[0])
        symbol = _strip_html_text(cells[1])
        name = _strip_html_text(cells[2])
        weight_text = _strip_html_text(cells[3])

        if not rank.isdigit() or not symbol or symbol.lower() == "symbol":
            continue
        if not weight_text.endswith("%"):
            continue
        try:
            weight = round(float(weight_text.replace("%", "").replace(",", "").strip()), 2)
        except Exception:
            weight = None

        rows.append({
            "symbol": symbol,
            "name": name or symbol,
            "weight_pct": weight,
        })
        if len(rows) >= limit:
            break
    return rows


def _fetch_cefconnect_top_holdings(ticker, limit=25):
    """Fetch top holdings for a CEF from CEF Connect's fund page HTML."""
    if not ticker:
        return []
    sym = ticker.strip().upper()
    try:
        html = _app._cefconnect_text(f"/fund/{urllib.parse.quote(sym)}", f"fund-html:{sym}")
    except Exception:
        return []
    if not html:
        return []
    holding_rows = _app._cef_extract_table(html, "ucPortChar_TopHoldingsGrid")
    # First row is often the header
    if holding_rows and len(holding_rows[0]) >= 3 and not holding_rows[0][2].replace(".", "").replace("%", "").strip().lstrip("-").isdigit():
        holding_rows = holding_rows[1:]
    rows = []
    for row in holding_rows[:limit]:
        if len(row) < 2:
            continue
        name = row[0].strip()
        pct_text = row[-1].strip().replace("%", "").replace(",", "")
        try:
            weight = round(float(pct_text), 2)
        except Exception:
            weight = None
        if not name:
            continue
        rows.append({"symbol": "", "name": name, "weight_pct": weight})
    return rows


def _research_top_holdings(fund_data, limit=25, ticker=None, description=""):
    if _app._is_tuttle_capital_fund(ticker, description):
        income_blast_rows = _fetch_income_blast_top_holdings(ticker, limit=limit)
        if income_blast_rows:
            return income_blast_rows

    if _app._is_neos_fund(ticker, description):
        neos_rows = _fetch_neos_top_holdings(ticker, limit=limit)
        if neos_rows:
            return neos_rows

    stockanalysis_rows = _fetch_stockanalysis_top_holdings(ticker, limit=limit)
    if len(stockanalysis_rows) >= 5:
        return stockanalysis_rows

    cefconnect_rows = _fetch_cefconnect_top_holdings(ticker, limit=limit)
    if len(cefconnect_rows) >= 3:
        return cefconnect_rows

    try:
        holdings = fund_data.top_holdings
    except Exception:
        return stockanalysis_rows
    if holdings is None or holdings.empty:
        return stockanalysis_rows

    rows = []
    for symbol, row in holdings.head(limit).iterrows():
        percent = _app._research_clean_value(row.get("Holding Percent"))
        rows.append({
            "symbol": str(symbol) if symbol is not None else "",
            "name": row.get("Name") or str(symbol),
            "weight_pct": round(float(percent) * 100, 2) if percent is not None and abs(float(percent)) <= 1 else _app._research_pct(percent),
        })
    return stockanalysis_rows if len(stockanalysis_rows) > len(rows) else rows


def _research_weight_map(value):
    if not isinstance(value, dict):
        return []
    rows = []
    for key, weight in value.items():
        clean = _app._research_clean_value(weight)
        if clean is None:
            continue
        label = str(key).replace("_", " ").replace("-", " ").title()
        rows.append({"name": label, "weight_pct": round(float(clean) * 100, 2)})
    return sorted(rows, key=lambda r: r["weight_pct"], reverse=True)


def _research_trim_to_period(series, period):
    """Clip a close series to a preset window, or return it whole.

    Bounds come from _etf_screen_period_bounds, the ETF Comparer's own resolver,
    so "1Y" means the identical span on both screens and their alphas agree
    instead of merely being close.
    """
    key = str(period or "").strip().lower()
    if key in ("", "max", "all", "lifetime", "inception"):
        return series
    bounds = _app._etf_screen_period_bounds(key)
    if bounds is None:
        return series
    start_date, end_date = bounds
    try:
        return series.loc[
            (series.index >= pd.Timestamp(start_date))
            & (series.index <= pd.Timestamp(end_date))
        ]
    except Exception:
        return series


def _research_with_yahoo_beta_fallback(profile, info):
    """Keep Yahoo's beta as a last resort, but never pair it with our alpha.

    If the regression could not run there is no benchmark and no alpha, so a
    surviving Yahoo beta is reported on its own with beta_benchmark left None —
    which is how the ETF screen already labels an unregressed beta.
    """
    if profile.get("beta") is not None:
        return profile
    fallback = _app._research_clean_value(_app._research_info_value(info, "beta"))
    return dict(profile, beta=fallback)


_KNOWN_FUND_ISSUERS = (
    "iShares", "BlackRock", "Vanguard", "Schwab", "SPDR", "State Street",
    "Invesco", "JPMorgan", "JP Morgan", "Fidelity", "Goldman Sachs", "PIMCO",
    "First Trust", "Eaton Vance", "Nuveen", "Cohen & Steers", "Calamos",
    "Allspring", "T. Rowe Price", "Franklin", "WisdomTree", "Direxion",
    "ProShares", "Global X", "Hartford", "Putnam", "Neuberger Berman",
    "Tortoise", "DoubleLine", "Western Asset", "Guggenheim", "Virtus",
    "Wells Fargo", "Aberdeen", "Gabelli", "Royce", "Tri-Continental",
    "John Hancock", "MFS", "BNY Mellon", "DWS", "Pioneer", "Voya",
    "Columbia", "Lazard", "Pacer", "Roundhill", "YieldMax", "REX",
    "Defiance", "Innovator", "Amplify", "Simplify", "KraneShares", "VistaShares",
)


def _derive_issuer(info, name):
    family = _app._research_info_value(info, "fundFamily")
    if family:
        return family
    name_l = (name or "").lower()
    for issuer in _KNOWN_FUND_ISSUERS:
        if issuer.lower() in name_l:
            return issuer
    return None


def _derive_fund_type(legal_type, quote_type):
    if legal_type:
        if "Business Development" in legal_type:
            return "BDC"
        if "Closed" in legal_type:
            return "CEF"
        if "Real Estate" in legal_type:
            return "REIT"
        if "Exchange" in legal_type or legal_type == "ETF":
            return "ETF"
        if "Mutual" in legal_type:
            return "Mutual Fund"
    if quote_type == "ETF":
        return "ETF"
    if quote_type == "MUTUALFUND":
        return "Mutual Fund"
    return "Fund"


_XFUNDS_BASE_URL = "https://nicholasx.com"
_XFUNDS_LIVE_DATA_URL = f"{_XFUNDS_BASE_URL}/wp-json/twm/v1/data"
_XFUNDS_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
}


def _xfunds_iso_date(value):
    if value in (None, "", "-", "—") or "XX" in str(value).upper():
        return None
    parsed = pd.to_datetime(value, errors="coerce")
    return parsed.strftime("%Y-%m-%d") if not pd.isna(parsed) else None


def _xfunds_page_section(page_html, heading, max_paragraphs=2):
    headings = list(re.finditer(r"(?is)<h[1-6]\b[^>]*>(.*?)</h[1-6]>", page_html or ""))
    for index, match in enumerate(headings):
        if _app._research_html_text(match.group(1)).lower() != heading.lower():
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(page_html)
        section_html = page_html[match.end():end]
        paragraphs = []
        for paragraph in re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", section_html):
            text = _app._research_html_text(paragraph)
            if text and text not in paragraphs:
                paragraphs.append(text)
            if len(paragraphs) >= max_paragraphs:
                break
        return " ".join(paragraphs)
    return None


def _xfunds_page_name(page_html):
    generic = {"fund summary", "fund objective", "fund details", "fund data & price"}
    for heading in re.findall(r"(?is)<h[1-3]\b[^>]*>(.*?)</h[1-3]>", page_html or ""):
        text = _app._research_html_text(heading)
        if text and text.lower() not in generic:
            return text
    return None


def _xfunds_holdings_from_csv(csv_text, limit=25):
    import csv
    import io

    holdings = []
    meta = {}
    try:
        reader = csv.DictReader(io.StringIO((csv_text or "").lstrip("\ufeff")))
        for row in reader:
            account = str(row.get("Account") or "").strip().upper()
            if not account:
                continue
            if not meta:
                meta = {
                    "ticker": account,
                    "as_of": _xfunds_iso_date(row.get("Date")),
                    "net_assets": _app._xfunds_money(row.get("NetAssets")),
                }
            weight = _app._research_pct(row.get("Weightings"))
            name = str(row.get("SecurityName") or "").strip()
            symbol = str(row.get("StockTicker") or row.get("CUSIP") or "").strip()
            if not name or weight is None:
                continue
            holdings.append({
                "symbol": symbol or name,
                "name": name,
                "weight_pct": round(float(weight), 2),
            })
            if len(holdings) >= limit:
                break
    except Exception:
        return [], {}
    return holdings, meta


def _merge_official_research_profile(response, official_profile):
    """Overlay non-empty official values and identify Yahoo as the fallback feed."""
    if not official_profile:
        return response
    merged = dict(response)
    for key, value in official_profile.items():
        if _app._research_has_value(value):
            merged[key] = value
    if official_profile.get("data_source") and official_profile.get("data_source") != "Yahoo Finance":
        merged["fallback_source"] = "Yahoo Finance"
    return merged


def _vistashares_page_text(ticker):
    try:
        from html import unescape
        from urllib.request import Request, urlopen
        url = f"https://www.vistashares.com/etf/{ticker.lower()}/"
        req = Request(url, headers={"User-Agent": "PortfolioTrackingClient/1.0"})
        with urlopen(req, timeout=12) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
        html = re.sub(r"(?i)<br\s*/?>", "\n", html)
        html = re.sub(r"(?i)</(p|div|li|tr|td|th|h[1-6]|section)>", "\n", html)
        text = re.sub(r"(?s)<[^>]+>", " ", html)
        text = unescape(text)
        lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
        return "\n".join(line for line in lines if line), url
    except Exception:
        return "", None


def _vistashares_match(text, pattern, flags=re.I | re.S):
    m = re.search(pattern, text, flags)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else None


def _vistashares_section(text, pattern, flags=re.I | re.S):
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def _vistashares_money(value):
    if not value:
        return None
    clean = re.sub(r"[^0-9.\-]", "", value)
    try:
        return round(float(clean), 2)
    except Exception:
        return None


def _fetch_vistashares_etf_profile(ticker):
    text, url = _vistashares_page_text(ticker)
    if not text or "VistaShares" not in text:
        return None

    summary = _vistashares_match(text, r"ETF Summary\s+(.*?)\s+ETF Objective")
    objective = _vistashares_match(text, r"ETF Objective\s+(.*?)\s+Key Information")
    description = " ".join(part for part in [summary, objective] if part)
    title = _vistashares_match(text, rf"#{re.escape(ticker)}\s+###\s+(.*?)\s+Factsheet")

    key_info = {}
    for label in ("Inception Date", "Expense Ratio", "Net Assets", "NAV", "Distribution Frequency"):
        value = _vistashares_match(
            text,
            rf"{re.escape(label)}\s+(.+?)(?=\s+(?:Inception Date|Expense Ratio|Net Assets|NAV|Distribution Frequency|Trading Details)\b)"
        )
        if value:
            key_info[label] = value

    dist_rate = _vistashares_match(text, r"Distribution Rate\s+.*?([0-9.]+%)\s+30-Day SEC Yield")
    if not dist_rate:
        dist_rate = _vistashares_match(text, r"Distribution Rate\s+([0-9.]+%)")
    sec_yield = _vistashares_match(text, r"30-Day SEC Yield\s+.*?(-?[0-9.]+%)\s+As of")

    holdings = []
    holdings_section = _vistashares_section(text, r"Top 10 Holdings\s+.*?Ticker\s+Market Value\s+Weightings\s+(.*?)\s+Swipe to view more")
    if holdings_section:
        lines = [line.strip() for line in holdings_section.splitlines() if line.strip()]
        i = 0
        while i + 3 < len(lines):
            name_symbol, symbol, market_value, weight = lines[i:i + 4]
            if re.match(r"^[A-Z][A-Z0-9.-]{0,8}$", symbol) and market_value.startswith("$") and weight.endswith("%"):
                name = re.sub(rf"\s+{re.escape(symbol)}$", "", name_symbol).strip()
                try:
                    holdings.append({
                        "symbol": symbol,
                        "name": name or name_symbol,
                        "weight_pct": round(float(weight.replace("%", "").strip()), 2),
                    })
                except Exception:
                    pass
                i += 4
            else:
                i += 1

    exposure = []
    exposure_section = _vistashares_section(text, r"Exposure\s+.*?Industry\s+Sector\s+Country\s+MCap\s+(.*?)\s+ETF Documents")
    if exposure_section:
        exp_lines = [line.strip(" *") for line in exposure_section.splitlines() if line.strip(" *")]
        for i in range(len(exp_lines) - 1):
            if re.match(r"^-?[0-9.]+\s*%$", exp_lines[i + 1]):
                try:
                    exposure.append({
                        "name": exp_lines[i],
                        "weight_pct": round(float(exp_lines[i + 1].replace("%", "").strip()), 2),
                    })
                except Exception:
                    pass

    return {
        "name": title,
        "fund_type": "ETF",
        "description": description or objective or summary,
        "objective": objective or summary,
        "issuer": "VistaShares",
        "legal_type": "Exchange Traded Fund",
        "expense_ratio_pct": _app._research_expense_pct(key_info.get("Expense Ratio")),
        "total_assets": _vistashares_money(key_info.get("Net Assets")),
        "total_assets_label": "Net Assets",
        "nav_price": _vistashares_money(key_info.get("NAV")),
        "nav_label": "NAV",
        "inception_date": key_info.get("Inception Date"),
        "dividend_frequency": key_info.get("Distribution Frequency"),
        "estimated_yield_pct": _app._research_pct(dist_rate),
        "distribution_rate_pct": _app._research_pct(dist_rate),
        "sec_30_day_yield_pct": _app._research_pct(sec_yield),
        "target_yield_label": "Distribution Rate",
        "top_holdings": holdings,
        "sector_weightings": exposure[:10],
        "source_url": url,
        "data_source": "VistaShares",
    }


def _fetch_income_blast_etf_profile(ticker):
    html_text, url = _income_blast_page(ticker)
    if not html_text or "Tuttle Capital" not in html_text:
        return None

    text = _income_blast_text_from_html(html_text)
    if not _app._is_tuttle_capital_fund(ticker, text):
        return None

    title = _vistashares_match(text, rf"#\s*{re.escape((ticker or '').strip().upper())}\s+(.*?)\s+Prospectus")
    objective = _vistashares_match(text, r"Investment Objective:\s+(.*?)\s+NAV Price")
    holdings = _fetch_income_blast_top_holdings(ticker, limit=25)

    dist_rate = _vistashares_match(text, r"Distribution Rate\s+([0-9.]+)\s+X\.XX%")
    sec_yield = _vistashares_match(text, r"30 Day SEC\s*Yield\s+(-?[0-9.]+)\s+X\.XX%")
    expense_ratio = _vistashares_match(text, r"Expense Ratio\s+([0-9.]+)\s+X\.XX%")
    net_assets = _vistashares_match(text, r"Net Assets\s+([0-9.,]+)\s+\$XXX")
    nav_price = _vistashares_match(text, r"NAV Price\s+([0-9.]+)\s+\$XX")
    inception = _vistashares_match(text, r"inception date\s+([A-Za-z]{3}\s+\d{1,2},\s+\d{4})\s+MM/DD/YYYY")

    return {
        "name": title,
        "fund_type": "ETF",
        "description": objective,
        "objective": objective,
        "issuer": "Tuttle Capital Management",
        "legal_type": "Exchange Traded Fund",
        "expense_ratio_pct": _app._research_expense_pct(expense_ratio),
        "total_assets": _vistashares_money(net_assets),
        "total_assets_label": "Net Assets",
        "nav_price": _vistashares_money(nav_price),
        "nav_label": "NAV",
        "inception_date": inception,
        "estimated_yield_pct": _app._research_pct(dist_rate),
        "distribution_rate_pct": _app._research_pct(dist_rate),
        "sec_30_day_yield_pct": _app._research_pct(sec_yield),
        "target_yield_label": "Distribution Rate",
        "top_holdings": holdings,
        "source_url": url,
        "data_source": "Income Blast ETFs",
    }


def _neos_detail_value(html, label):
    """Value cell for a label row in the neosfunds.com fund-details table.

    Some fund pages footnote their labels ("Total Annual Fund Operating
    Expenses*" on HYBI), so a trailing asterisk still matches.
    """
    m = re.search(
        r">\s*" + re.escape(label) + r"\s*\**\s*</td>\s*"
        r"<td class=\"fund-details-table-sizing\"[^>]*>\s*(.*?)\s*</td>",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not m:
        return None
    value = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip()
    return value or None


def _neos_stat_value(html, title):
    """Headline <div class=\"stat\"> value that follows a popover <small> title."""
    m = re.search(
        r"title=\"" + re.escape(title) + r"\"[^>]*>.*?</small>\s*"
        r"<div class=\"stat\">\s*([^<]+?)\s*</div>",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return m.group(1).strip() if m else None


def _neos_official_fund_facts(ticker, use_cache=True):
    """Current Net Assets, expense ratio, and inception for one NEOS fund.

    The bundled ETF provider catalog is a point-in-time StockAnalysis snapshot,
    so fast-growing NEOS funds read months-old AUM there -- MLPI showed $46M
    against NEOS's $943M, and the Boosted XSPI/XQQI/XBCI a fifth to a third of
    their size -- which tripped the closure warning. The issuer's page is
    authoritative. A failed fetch falls back to the last good figures, and
    returns None only when there never were any (the caller keeps its own).
    """
    ticker = (ticker or "").strip().upper()
    if not ticker or not _app._is_neos_fund(ticker):
        return None

    if use_cache:
        cached = _app._cache_get(_app._NEOS_FUND_FACTS_CACHE, ticker, _app._NEOS_FUND_FACTS_TTL_SEC)
        if cached is not None:
            return dict(cached)
        persisted = _app._load_persisted_market_payload(
            "neos", ticker, "fund_facts", ttl=_app._NEOS_FUND_FACTS_TTL_SEC
        )
        if persisted is not None:
            _app._cache_set(_app._NEOS_FUND_FACTS_CACHE, ticker, dict(persisted))
            return dict(persisted)
        if _app._cache_get(_app._NEOS_FUND_FACTS_MISSES, ticker, _app._NEOS_FUND_FACTS_MISS_TTL_SEC):
            stale = _app._load_persisted_market_payload("neos", ticker, "fund_facts")
            return dict(stale) if stale is not None else None

    try:
        profile = _app._fetch_neos_etf_profile(ticker) or {}
    except Exception:
        profile = {}
    assets = _app._json_float(profile.get("total_assets"))
    if assets is None or assets <= 0:
        _app._cache_set(_app._NEOS_FUND_FACTS_MISSES, ticker, True)
        stale = _app._load_persisted_market_payload("neos", ticker, "fund_facts")
        return dict(stale) if stale is not None else None

    facts = {
        "assets": assets,
        "exp_ratio": profile.get("expense_ratio_pct"),
        "inception_date": profile.get("inception_date"),
        "source": "NEOS Investments",
        "source_url": profile.get("source_url"),
        "as_of": datetime.date.today().isoformat(),
    }
    _app._NEOS_FUND_FACTS_MISSES.pop(ticker, None)
    _app._cache_set(_app._NEOS_FUND_FACTS_CACHE, ticker, dict(facts))
    _app._persist_market_payload("neos", ticker, "fund_facts", dict(facts))
    return facts


def _research_needs_provider_fallback(response):
    fields = (
        "description", "issuer", "category", "expense_ratio_pct",
        "total_assets", "nav_price", "inception_date",
        "dividend_frequency", "estimated_yield_pct",
    )
    present = sum(1 for field in fields if _app._research_has_value(response.get(field)))
    has_holdings = bool(response.get("top_holdings"))
    return present < 6 or not has_holdings


@_route("/api/security-research/<kind>/<ticker>", methods=["GET"])
def security_research(kind, ticker):
    """Return ETF or stock research facts for a user-entered symbol."""
    import yfinance as yf

    kind = (kind or "").strip().lower()
    ticker = (ticker or "").strip().upper()
    lookup_symbol = _app._yahoo_symbol_for_ticker(ticker)
    risk_period = (request.args.get("risk_period") or _app.RESEARCH_RISK_DEFAULT_PERIOD).strip().lower()
    if kind not in {"etf", "stock"}:
        return jsonify({"error": "kind must be etf or stock"}), 400
    if not ticker:
        return jsonify({"error": "ticker is required"}), 400

    # Supported issuer sites are authoritative for fund facts. Fetch them before
    # Yahoo so a complete or rate-limited Yahoo response can never prevent the
    # provider data from winning; Yahoo still fills any omitted market fields.
    preferred_official_profile = None
    if kind == "etf" and (
        _app._is_xfunds_fund(ticker)
        or _app._is_neos_fund(ticker)
        or _app._is_tappalpha_fund(ticker)
        or _app._is_quantify_fund(ticker)
    ):
        try:
            if _app._is_xfunds_fund(ticker):
                preferred_official_profile = _app._fetch_xfunds_etf_profile(ticker)
            elif _app._is_neos_fund(ticker):
                preferred_official_profile = _app._fetch_neos_etf_profile(ticker)
            elif _app._is_tappalpha_fund(ticker):
                preferred_official_profile = _app._fetch_tappalpha_etf_profile(ticker)
            else:
                preferred_official_profile = _app._fetch_quantify_etf_profile(ticker)
        except Exception:
            preferred_official_profile = None

    yf_ticker = None
    info = {}
    try:
        yf_ticker = _app._yf_ticker(lookup_symbol)
        info = _app._cached_yf_info(yf_ticker, lookup_symbol)
        info_symbol = (info.get("symbol") or "").upper()
        if info_symbol and info_symbol != lookup_symbol:
            lookup_symbol = info_symbol
            yf_ticker = _app._yf_ticker(lookup_symbol)
            info = _app._cached_yf_info(yf_ticker, lookup_symbol)
    except Exception as exc:
        if not preferred_official_profile:
            return jsonify({"error": f"Could not load {ticker}: {exc}"}), 404
        # Continue with official issuer facts when Yahoo is unavailable. The
        # guarded Yahoo calls below will simply return gaps.
        yf_ticker = _app._yf_ticker(lookup_symbol)
        info = {}

    name = (
        (preferred_official_profile or {}).get("name")
        or _app._research_info_value(info, "longName", "shortName", "displayName")
        or ticker
    )
    quote_type = (_app._research_info_value(info, "quoteType") or "").upper()
    summary = _app._research_info_value(info, "longBusinessSummary") or ""

    dividends = (
        _app._cached_yf_dividends(yf_ticker, lookup_symbol)
        if yf_ticker is not None
        else pd.Series(dtype=float)
    )

    dividend_frequency = _research_dividend_frequency(dividends, lookup_symbol)
    ttm_dividend = None
    last_dividend = None
    if dividends is not None and not dividends.empty:
        divs = dividends[dividends > 0].dropna()
        if not divs.empty:
            last_dividend = {
                "date": divs.index[-1].strftime("%Y-%m-%d"),
                "amount": round(float(divs.iloc[-1]), 4),
            }
            trailing = divs[divs.index >= (pd.Timestamp.now(tz=divs.index.tz) - pd.DateOffset(years=1))]
            ttm_dividend = round(float(trailing.sum()), 4) if not trailing.empty else None

    market_price = _research_market_price(yf_ticker, info, lookup_symbol)

    if kind == "etf":
        fund_data = None
        fund_overview = {}
        fund_operations = {}
        try:
            fund_data = yf_ticker.funds_data
            fund_overview = getattr(fund_data, "fund_overview", None) or {}
            ops = getattr(fund_data, "fund_operations", None)
            if ops is not None and not ops.empty:
                for attr in ops.index:
                    value = _app._research_clean_value(ops.iloc[ops.index.get_loc(attr), 0])
                    if value is not None:
                        fund_operations[str(attr)] = value
        except Exception:
            fund_data = None

        objective = summary
        if fund_data is not None:
            try:
                objective = getattr(fund_data, "description", None) or objective
            except Exception:
                pass

        type_disp = _app._research_info_value(info, "typeDisp")
        industry_value = _app._research_info_value(info, "industry", "industryDisp")
        legal_type = _app._derive_legal_type(quote_type, summary, fund_overview, type_disp, name, industry_value)
        fund_type = _derive_fund_type(legal_type, quote_type)
        is_traded_fund = legal_type in {"Closed-End Fund", "Business Development Company", "Real Estate Investment Trust"}
        is_cef = is_traded_fund

        category = _app._research_info_value(info, "category") or (fund_overview.get("categoryName") if isinstance(fund_overview, dict) else None)
        if category is None:
            industry = _app._research_info_value(info, "industry")
            sector = _app._research_info_value(info, "sector")
            if industry and sector and industry != sector:
                category = f"{industry} \u2014 {sector}"
            else:
                category = industry or sector

        total_assets = _app._research_money(_app._research_info_value(info, "totalAssets") or (fund_operations.get("Total Net Assets") if isinstance(fund_operations, dict) else None))
        total_assets_label = "Total Assets"
        if total_assets is None:
            try:
                bs = yf_ticker.balance_sheet
                if bs is not None and not bs.empty and "Total Assets" in bs.index:
                    total_assets = _app._research_money(bs.loc["Total Assets", bs.columns[0]])
            except Exception:
                pass
        if total_assets is None and is_traded_fund:
            total_assets = _app._research_money(_app._research_info_value(info, "marketCap"))
            if total_assets is not None:
                total_assets_label = "Market Cap"

        nav_price = _app._research_money(_app._research_info_value(info, "navPrice"))
        nav_label = "NAV"
        if nav_price is None:
            book_value = _app._research_money(_app._research_info_value(info, "bookValue"))
            if book_value is not None:
                nav_price = book_value
                nav_label = "NAV / Share" if is_traded_fund else "Book Value / Share"
        if nav_price is None and is_traded_fund:
            nav_price = market_price
            if nav_price is not None:
                nav_label = "Market Price"

        response = {
            "kind": "etf",
            "ticker": lookup_symbol,
            "requested_ticker": ticker,
            "name": name,
            "quote_type": quote_type,
            "fund_type": fund_type,
            "description": objective,
            "objective": objective,
            "issuer": _derive_issuer(info, name) or (fund_overview.get("family") if isinstance(fund_overview, dict) else None),
            "category": category,
            "legal_type": legal_type,
            "expense_ratio_pct": _app._research_expense_pct(
                _app._research_info_value(info, "netExpenseRatio", "annualReportExpenseRatio"),
                fund_operations.get("Annual Report Expense Ratio") if isinstance(fund_operations, dict) else None,
            ),
            "total_assets": total_assets,
            "total_assets_label": total_assets_label,
            "price": market_price,
            "nav_price": nav_price,
            "nav_label": nav_label,
            "inception_date": None,
            "dividend_frequency": dividend_frequency,
            "last_dividend": last_dividend,
            "ttm_dividend_per_share": ttm_dividend,
            "estimated_yield_pct": _app._research_pct(_app._research_info_value(info, "yield", "dividendYield", "trailingAnnualDividendYield")),
            "target_yield_label": "Estimated forward yield",
            "top_holdings": (
                (preferred_official_profile or {}).get("top_holdings")
                or _research_top_holdings(fund_data, ticker=lookup_symbol, description=f"{name} {summary}")
            ),
            **_app._research_risk_profile(lookup_symbol, risk_period),
            "sector_weightings": _research_weight_map(getattr(fund_data, "sector_weightings", None)) if fund_data is not None else [],
            "asset_classes": _research_weight_map(getattr(fund_data, "asset_classes", None)) if fund_data is not None else [],
            "data_source": "Yahoo Finance",
        }
        # Supported issuer-first funds always use their official profile;
        # non-empty Yahoo fields remain in place only where the provider omitted
        # a value. Sparse unknown funds still use the general provider fallback.
        is_neos = _app._is_neos_fund(lookup_symbol, f"{name} {summary}")
        is_xfunds = _app._is_xfunds_fund(lookup_symbol, f"{name} {summary}")
        if preferred_official_profile or _research_needs_provider_fallback(response) or is_neos or is_xfunds:
            official_profile = preferred_official_profile or _app._fetch_provider_etf_profile(lookup_symbol, response)
            # Overlays only non-empty official values and records Yahoo as the
            # fallback feed, so the Source row stays accurate.
            response = _merge_official_research_profile(response, official_profile)

        # Rate closure risk last so it can use official AUM (e.g. NEOS Net
        # Assets) when the market feed left it blank. Age softening still applies.
        response["closure_risk"] = _app._assess_etf_closure_risk_with_fallback(info, response)

        # ── Official fund-site yield & distribution history ──────────────
        description_text = " ".join(
            str(response.get(key) or "") for key in ("name", "description", "issuer")
        )
        official_snapshot = None
        try:
            official_snapshot = _app._fetch_official_distribution_snapshot(lookup_symbol, description_text)
        except Exception:
            pass

        dist_history_series = None
        if official_snapshot:
            official_fund_name = official_snapshot.get("fund_name")
            if official_fund_name and response.get("name") in {None, "", ticker, lookup_symbol}:
                response["name"] = official_fund_name
            if official_snapshot.get("source") == "Goldman Sachs" and not response.get("issuer"):
                response["issuer"] = "Goldman Sachs"
            if official_snapshot.get("freq"):
                response["dividend_frequency"] = {
                    "D": "Daily", "W": "Weekly", "M": "Monthly", "Q": "Quarterly",
                    "SA": "Semi-Annual", "A": "Annual",
                }.get(official_snapshot["freq"], response.get("dividend_frequency"))
            if official_snapshot.get("future_schedule"):
                response["future_distribution_schedule"] = official_snapshot["future_schedule"]
        if official_snapshot:
            rate = official_snapshot.get("distribution_rate_pct")
            if rate is not None:
                response["estimated_yield_pct"] = round(float(rate), 2)
                response["target_yield_label"] = "Distribution Rate"
                response["yield_source"] = official_snapshot.get("source") or "Fund Site"
            last_entry = official_snapshot.get("div")
            ex_date = official_snapshot.get("ex_div_date")
            if last_entry and ex_date:
                response["last_dividend"] = {"amount": round(float(last_entry), 4), "date": ex_date}
        if official_snapshot and official_snapshot.get("history") is not None:
            h = official_snapshot["history"]
            if hasattr(h, "empty") and not h.empty:
                dist_history_series = h
                if official_snapshot.get("freq"):
                    response["dividend_frequency"] = {
                        "D": "Daily", "W": "Weekly", "M": "Monthly", "Q": "Quarterly",
                        "SA": "Semi-Annual", "A": "Annual",
                    }.get(official_snapshot["freq"], response.get("dividend_frequency"))
                try:
                    trailing = h[h.index >= (pd.Timestamp.now(tz=h.index.tz) - pd.DateOffset(years=1))]
                    if not trailing.empty:
                        response["ttm_dividend_per_share"] = round(float(trailing.sum()), 4)
                except Exception:
                    pass
                response["yield_source"] = official_snapshot.get("source") or "Fund Site"
                response["distribution_source"] = response["yield_source"]

        if dist_history_series is None and dividends is not None and not dividends.empty:
            divs = dividends[dividends > 0].dropna()
            if not divs.empty:
                dist_history_series = divs
                response["yield_source"] = "Yahoo Finance"
                response["distribution_source"] = "Yahoo Finance"

        response["distribution_history"] = []
        if dist_history_series is not None and not dist_history_series.empty:
            for dt, amt in dist_history_series.items():
                response["distribution_history"].append({
                    "date": dt.strftime("%Y-%m-%d"),
                    "amount": round(float(amt), 4),
                })

        inception = _app._research_info_value(info, "fundInceptionDate")
        if not response.get("inception_date") and inception:
            try:
                response["inception_date"] = pd.to_datetime(int(inception), unit="s").strftime("%Y-%m-%d")
            except Exception:
                response["inception_date"] = None
        if response["inception_date"] is None:
            first_trade_ms = _app._research_info_value(info, "firstTradeDateMilliseconds")
            if first_trade_ms:
                try:
                    response["inception_date"] = pd.to_datetime(int(first_trade_ms), unit="ms").strftime("%Y-%m-%d")
                except Exception:
                    response["inception_date"] = None
        _apply_holding_table_dividends(response, ticker, lookup_symbol)
        return jsonify(response)

    response = {
        "kind": "stock",
        "ticker": lookup_symbol,
        "requested_ticker": ticker,
        "name": name,
        "quote_type": quote_type,
        "business_summary": summary,
        "sector": _app._research_info_value(info, "sector"),
        "industry": _app._research_info_value(info, "industry"),
        "country": _app._research_info_value(info, "country"),
        "website": _app._research_info_value(info, "website"),
        "exchange": _app._research_info_value(info, "exchange", "fullExchangeName"),
        "price": market_price,
        "market_cap": _app._research_money(_app._research_info_value(info, "marketCap")),
        "enterprise_value": _app._research_money(_app._research_info_value(info, "enterpriseValue")),
        # Regressed beta/alpha, same helper the Dashboard and ETF Comparer use.
        # Yahoo's own beta stays only as the fallback when the regression cannot
        # run: it is 5Y monthly vs the S&P, is 0.0/None for many funds, and
        # would not be comparable with the alpha shown beside it.
        **_research_with_yahoo_beta_fallback(_app._research_risk_profile(lookup_symbol, risk_period), info),
        "trailing_pe": _app._research_clean_value(_app._research_info_value(info, "trailingPE")),
        "forward_pe": _app._research_clean_value(_app._research_info_value(info, "forwardPE")),
        "price_to_book": _app._research_clean_value(_app._research_info_value(info, "priceToBook")),
        "price_to_sales_ttm": _app._research_clean_value(_app._research_info_value(info, "priceToSalesTrailing12Months")),
        "revenue": _app._research_money(_app._research_info_value(info, "totalRevenue")),
        "revenue_growth_pct": _app._research_pct(_app._research_info_value(info, "revenueGrowth")),
        "gross_margin_pct": _app._research_pct(_app._research_info_value(info, "grossMargins")),
        "operating_margin_pct": _app._research_pct(_app._research_info_value(info, "operatingMargins")),
        "profit_margin_pct": _app._research_pct(_app._research_info_value(info, "profitMargins")),
        "net_income": _app._research_money(_app._research_info_value(info, "netIncomeToCommon")),
        "ebitda": _app._research_money(_app._research_info_value(info, "ebitda")),
        "free_cash_flow": _app._research_money(_app._research_info_value(info, "freeCashflow")),
        "total_cash": _app._research_money(_app._research_info_value(info, "totalCash")),
        "total_debt": _app._research_money(_app._research_info_value(info, "totalDebt")),
        "debt_to_equity": _app._research_clean_value(_app._research_info_value(info, "debtToEquity")),
        "dividend_frequency": dividend_frequency,
        "last_dividend": last_dividend,
        "ttm_dividend_per_share": ttm_dividend,
        "dividend_rate": _app._research_money(_app._research_info_value(info, "dividendRate")),
        "dividend_yield_pct": None,
        "payout_ratio_pct": _app._research_pct(_app._research_info_value(info, "payoutRatio")),
        "peg_ratio": _app._research_clean_value(_app._research_info_value(info, "pegRatio", "trailingPegRatio")),
        "eps": _app._research_clean_value(_app._research_info_value(info, "trailingEps")),
        "dividend_growth_pct": None,
        "fifty_two_week_low": _app._research_money(_app._research_info_value(info, "fiftyTwoWeekLow")),
        "fifty_two_week_high": _app._research_money(_app._research_info_value(info, "fiftyTwoWeekHigh")),
        "data_source": "Yahoo Finance",
    }
    # Include dividend distribution history for stocks (same as ETF branch)
    response["distribution_history"] = []
    if dividends is not None and not dividends.empty:
        divs = dividends[dividends > 0].dropna()
        if not divs.empty:
            response["distribution_source"] = "Yahoo Finance"
            for dt, amt in divs.items():
                response["distribution_history"].append({
                    "date": dt.strftime("%Y-%m-%d"),
                    "amount": round(float(amt), 4),
                })
    # Compute yield from TTM dividends / price — avoids yfinance field scaling inconsistencies
    try:
        price_val = response.get("price")
        if ttm_dividend and price_val:
            response["dividend_yield_pct"] = round(float(ttm_dividend) / float(price_val) * 100, 8)
    except Exception:
        pass
    if response["dividend_yield_pct"] is None:
        response["dividend_yield_pct"] = _app._research_pct(_app._research_info_value(info, "dividendYield", "trailingAnnualDividendYield"))
    try:
        freq_code = _app._div_calc_infer_frequency(dividends)
        growth = _app._div_calc_growth_pct(dividends, freq_code)
        if growth:
            response["dividend_growth_pct"] = round(growth, 2)
    except Exception:
        pass
    _apply_holding_table_dividends(response, ticker, lookup_symbol)
    return jsonify(response)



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
