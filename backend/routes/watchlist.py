"""Watchlist

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd
import re

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Watchlist ──────────────────────────────────────────────────────────────────

def _watchlist_security_description(ticker, stored_description="", ticker_obj=None):
    """Return a concise display name, preferring an existing holding name."""
    ticker = str(ticker or "").strip().upper()
    stored = _app.clean_security_description(stored_description or "").strip()
    if stored and stored.upper() != ticker:
        return stored[:200]

    try:
        if ticker_obj is None:
            import yfinance as yf
            ticker_obj = _app._yf_ticker(ticker)
        info = _app._cached_yf_info(ticker_obj, ticker)
        description = _app.clean_security_description(
            info.get("longName") or info.get("shortName") or ""
        ).strip()
        if description.upper() != ticker:
            return description[:200]
    except Exception:
        pass
    return ""


@_route("/api/watchlist/watching", methods=["GET", "POST"])
def watchlist_watching_list():
    """Flat ticker list used by scanners and the command palette.

    POST replaces the Home watchlist and leaves every other list alone.
    """
    from watchlist_lists import ensure_watchlist_schema, replace_default_items

    conn = _app.get_connection()
    try:
        ensure_watchlist_schema(conn)
        if request.method == "POST":
            data = request.get_json(force=True) or {}
            rows = data.get("rows", [])
            preserve_notes = bool(data.get("preserve_notes"))
            existing_notes = {
                r["ticker"]: r["notes"] or ""
                for r in conn.execute("SELECT ticker, notes FROM watchlist_watching").fetchall()
            }
            cleaned = []
            for raw in rows:
                ticker = str(raw.get("ticker", "")).strip().upper()
                if not ticker:
                    continue
                notes_value = existing_notes.get(ticker, "") if preserve_notes else raw.get("notes", existing_notes.get(ticker, ""))
                cleaned.append({
                    "ticker": ticker,
                    "notes": str(notes_value or "")[:500],
                    "div_yield_override": raw.get("div_yield_override"),
                    "nav_erosion_scope": raw.get("nav_erosion_scope") or "auto",
                    "nav_benchmark_override": raw.get("nav_benchmark_override") or "",
                })
            replace_default_items(conn, cleaned)
            conn.commit()
            return jsonify(ok=True)

        rows = conn.execute(
            "SELECT ticker, notes, added_date, div_yield_override, "
            "nav_erosion_scope, nav_benchmark_override "
            "FROM watchlist_watching ORDER BY sort_order, id"
        ).fetchall()
        result = []
        for r in rows:
            result.append({
                "ticker": r["ticker"],
                "notes": r["notes"] or "",
                "added_date": r["added_date"] or "",
                "div_yield_override": r["div_yield_override"],
                "nav_erosion_scope": r["nav_erosion_scope"] or "auto",
                "nav_benchmark_override": r["nav_benchmark_override"] or "",
            })
        return jsonify(rows=result)
    finally:
        conn.close()


def _watchlist_json_error(exc):
    return jsonify(error=str(exc)), 400


@_route("/api/watchlists", methods=["GET", "POST"])
def watchlists_collection():
    from watchlist_lists import (
        create_watchlist,
        ensure_watchlist_schema,
        fetch_watchlists,
        read_market_cache,
    )

    conn = _app.get_connection()
    try:
        ensure_watchlist_schema(conn)
        if request.method == "POST":
            data = request.get_json(force=True) or {}
            try:
                created = create_watchlist(
                    conn,
                    data.get("name"),
                    data.get("description") or "",
                    data.get("icon") or "chart",
                    data.get("color") or "",
                    data.get("tickers") or [],
                )
            except ValueError as exc:
                return _watchlist_json_error(exc)
            conn.commit()
            return jsonify(list=created)
        lists = fetch_watchlists(conn)
        tickers = sorted({item["ticker"] for entry in lists for item in entry["items"]})
        return jsonify(lists=lists, market=read_market_cache(conn, tickers))
    finally:
        conn.close()


@_route("/api/watchlists/<int:list_id>", methods=["PATCH", "DELETE"])
def watchlists_item(list_id):
    from watchlist_lists import delete_watchlist, ensure_watchlist_schema, update_watchlist

    conn = _app.get_connection()
    try:
        ensure_watchlist_schema(conn)
        if request.method == "DELETE":
            if not delete_watchlist(conn, list_id):
                return jsonify(error="Watchlist not found."), 404
            conn.commit()
            return jsonify(ok=True)
        data = request.get_json(force=True) or {}
        try:
            updated = update_watchlist(conn, list_id, data)
        except ValueError as exc:
            return _watchlist_json_error(exc)
        if not updated:
            return jsonify(error="Watchlist not found."), 404
        conn.commit()
        return jsonify(list=updated)
    finally:
        conn.close()


@_route("/api/watchlists/<int:list_id>/items", methods=["POST"])
def watchlist_items_add(list_id):
    from watchlist_lists import add_item, ensure_watchlist_schema

    conn = _app.get_connection()
    try:
        ensure_watchlist_schema(conn)
        data = request.get_json(force=True) or {}
        try:
            item = add_item(
                conn,
                list_id,
                data.get("ticker"),
                data.get("name") or "",
                data.get("notes") or "",
            )
        except ValueError as exc:
            return _watchlist_json_error(exc)
        if item is None:
            return jsonify(error="Watchlist not found."), 404
        conn.commit()
        return jsonify(item=item)
    finally:
        conn.close()


@_route("/api/watchlists/<int:list_id>/items/<path:ticker>", methods=["PATCH", "DELETE"])
def watchlist_items_edit(list_id, ticker):
    from watchlist_lists import ensure_watchlist_schema, remove_item, update_item

    conn = _app.get_connection()
    try:
        ensure_watchlist_schema(conn)
        if request.method == "DELETE":
            if not remove_item(conn, list_id, ticker):
                return jsonify(error="Symbol not found."), 404
            conn.commit()
            return jsonify(ok=True)
        data = request.get_json(force=True) or {}
        item = update_item(conn, list_id, ticker, data)
        if item is None:
            return jsonify(error="Symbol not found."), 404
        conn.commit()
        return jsonify(item=item)
    finally:
        conn.close()


@_route("/api/watchlist/lookup")
def watchlist_lookup():
    """Symbol search that prefers an exact ticker, including TappAlpha's TDAQ."""
    from watchlist_lists import normalize_ticker, select_lookup_results

    query = str(request.args.get("q") or "").strip()
    if not query:
        return jsonify(results=[])
    upper = query.upper()
    hits = []
    conn = _app.get_connection()
    try:
        if re.fullmatch(r"[A-Za-z0-9.\-]{1,15}", query):
            try:
                held = conn.execute(
                    """
                    SELECT UPPER(TRIM(ticker)) AS ticker,
                           MAX(NULLIF(TRIM(description), '')) AS description
                    FROM all_account_info
                    WHERE UPPER(TRIM(ticker)) = ?
                    GROUP BY UPPER(TRIM(ticker))
                    """,
                    (upper,),
                ).fetchone()
                if held and held["description"]:
                    hits.append({
                        "symbol": held["ticker"],
                        "name": held["description"],
                        "issuer": "Holding",
                    })
            except Exception:
                pass
        like = f"%{upper}%"
        prefix = f"{upper}%"
        try:
            catalog = conn.execute(
                """
                SELECT f.symbol, f.fund_name, p.provider
                FROM etf_provider_funds f
                LEFT JOIN etf_providers p ON p.id = f.provider_id
                WHERE UPPER(f.symbol) = ?
                   OR UPPER(f.symbol) LIKE ?
                   OR UPPER(f.fund_name) LIKE ?
                ORDER BY CASE WHEN UPPER(f.symbol) = ? THEN 0
                              WHEN UPPER(f.symbol) LIKE ? THEN 1
                              ELSE 2 END, f.symbol
                LIMIT 30
                """,
                (upper, prefix, like, upper, prefix),
            ).fetchall()
            for row in catalog:
                hits.append({
                    "symbol": row["symbol"],
                    "name": row["fund_name"],
                    "issuer": row["provider"] or "",
                })
        except Exception:
            pass
    finally:
        conn.close()

    results = select_lookup_results(query, hits)
    exact = any(hit["symbol"] == upper for hit in results)
    looks_like_ticker = bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9.\-]{0,14}", query))
    if looks_like_ticker and not exact:
        try:
            info = _app._cached_yf_info(_app._yf_ticker(upper), upper) or {}
            name = _app.clean_security_description(info.get("longName") or info.get("shortName") or "").strip()
            issuer = info.get("fundFamily") or ""
            if name:
                results = select_lookup_results(query, hits + [{
                    "symbol": upper,
                    "name": name,
                    "issuer": issuer,
                }])
        except Exception:
            pass
    return jsonify(results=results)


@_route("/api/watchlist/market/refresh", methods=["POST"])
def watchlist_market_refresh():
    """Fill cached market columns. The screen does not wait on this call."""
    from watchlist_lists import (
        HISTORY_FIELDS,
        QUOTE_FIELDS,
        ensure_watchlist_schema,
        item_settings,
        merge_market_cache,
        normalize_ticker,
        read_market_cache,
        remember_names,
    )
    from watchlist_market import refresh_history, refresh_quotes

    data = request.get_json(force=True) or {}
    part = str(data.get("part") or "quote").strip().lower()
    if part not in ("quote", "history"):
        part = "quote"
    symbols = []
    seen = set()
    for raw in data.get("tickers") or []:
        symbol = normalize_ticker(raw)
        if symbol and symbol not in seen:
            seen.add(symbol)
            symbols.append(symbol)
    symbols = symbols[:80]
    if not symbols:
        return jsonify(market={})

    conn = _app.get_connection()
    try:
        ensure_watchlist_schema(conn)
        settings_by_ticker = item_settings(conn, symbols)
    finally:
        conn.close()

    def persist(rows, keys):
        write = _app.get_connection()
        try:
            merge_market_cache(write, rows, keys)
            remember_names(write, {
                ticker: fields.get("name")
                for ticker, fields in rows.items()
                if isinstance(fields, dict)
            })
            write.commit()
        finally:
            write.close()

    if part == "history":
        formula = _app._request_signal_formula()
        blank = {
            "nav_erosion_scope": "auto",
            "nav_benchmark_override": "",
            "div_yield_override": None,
        }
        settings = {
            "formula": formula,
            "scopes": {
                ticker: settings_by_ticker.get(ticker, blank)["nav_erosion_scope"]
                for ticker in symbols
            },
            "benches": {
                ticker: settings_by_ticker.get(ticker, blank)["nav_benchmark_override"]
                for ticker in symbols
            },
            "overrides": {
                ticker: settings_by_ticker.get(ticker, blank)["div_yield_override"]
                for ticker in symbols
            },
        }
        refresh_history(symbols, settings, on_rows=lambda rows: persist(rows, HISTORY_FIELDS))
        keys = HISTORY_FIELDS
    else:
        refresh_quotes(symbols, on_rows=lambda rows: persist(rows, QUOTE_FIELDS))
        keys = QUOTE_FIELDS

    conn = _app.get_connection()
    try:
        market = read_market_cache(conn, symbols)
    finally:
        conn.close()
    return jsonify(market=market, part=part, fields=list(keys))


@_route("/api/watchlist/data")
def watchlist_data():
    """Analysis data for all watchlist tickers."""
    import yfinance as yf
    import numpy as np
    import warnings
    import math
    warnings.filterwarnings("ignore")

    conn = _app.get_connection()
    try:
        watching_rows = conn.execute(
            "SELECT ticker, notes, div_yield_override, "
            "nav_erosion_scope, nav_benchmark_override "
            "FROM watchlist_watching ORDER BY sort_order, id"
        ).fetchall()
    except Exception:
        watching_rows = []

    watching_tickers = [r["ticker"] for r in watching_rows]
    stored_descriptions = {}
    if watching_tickers:
        placeholders = ",".join("?" for _ in watching_tickers)
        try:
            description_rows = conn.execute(
                f"""
                SELECT UPPER(TRIM(ticker)) AS ticker,
                       MAX(NULLIF(TRIM(description), '')) AS description
                FROM all_account_info
                WHERE UPPER(TRIM(ticker)) IN ({placeholders})
                GROUP BY UPPER(TRIM(ticker))
                """,
                watching_tickers,
            ).fetchall()
            stored_descriptions = {
                row["ticker"]: row["description"] or ""
                for row in description_rows
            }
        except Exception:
            stored_descriptions = {}
    conn.close()

    yield_overrides = {
        r["ticker"]: r["div_yield_override"]
        for r in watching_rows
        if r["div_yield_override"] is not None
    }
    nav_scopes = {
        r["ticker"]: (str(r["nav_erosion_scope"] or "auto").strip().lower() or "auto")
        for r in watching_rows
    }
    nav_bench_overrides = {
        r["ticker"]: (str(r["nav_benchmark_override"] or "").strip().upper())
        for r in watching_rows
        if r["nav_benchmark_override"]
    }
    if not watching_tickers:
        return jsonify(watching=[], counts={"BUY": 0, "SELL": 0, "NEUTRAL": 0})

    # Resolve benchmark per ticker once (per-row override > global override > auto-detect),
    # but only for tickers that will actually be NAV-tested.
    resolved_benchmark = {}
    for t in watching_tickers:
        scope = nav_scopes.get(t, "auto")
        if not _app._should_test_nav_erosion(t, scope=scope):
            continue
        resolved_benchmark[t] = nav_bench_overrides.get(t) or _app._nav_benchmark_for_ticker(t)
    benchmark_tickers = sorted({
        part
        for bench in resolved_benchmark.values()
        for part in _app._nav_benchmark_parts(bench)
    })
    download_tickers = sorted(set(watching_tickers + benchmark_tickers))

    error = None
    result_rows = []
    counts = {"BUY": 0, "SELL": 0, "NEUTRAL": 0}
    formula = _app._request_signal_formula()

    # ── Indicator helpers ──

    def _ao(high, low):
        if len(high) < 34:
            return "NEUTRAL", None, ""
        mid = (high + low) / 2
        ao_v = (mid.rolling(5).mean() - mid.rolling(34).mean()).dropna()
        if len(ao_v) < 2:
            return "NEUTRAL", None, ""
        cur, prv = float(ao_v.iloc[-1]), float(ao_v.iloc[-2])
        direction = "Rising" if cur > prv else ("Falling" if cur < prv else "Flat")
        if cur > 0 and cur > prv:
            return "BUY", cur, direction
        if cur < 0 and cur < prv:
            return "SELL", cur, direction
        return "NEUTRAL", cur, direction

    def _rsi(close, period=14):
        if len(close) < period + 1:
            return "NEUTRAL", None
        delta = close.diff()
        avg_gain = delta.clip(lower=0).ewm(com=period - 1, adjust=False, min_periods=period).mean()
        avg_loss = (-delta).clip(lower=0).ewm(com=period - 1, adjust=False, min_periods=period).mean()
        rs = avg_gain / avg_loss
        val = float((100 - 100 / (1 + rs)).iloc[-1])
        if pd.isna(val):
            return "NEUTRAL", None
        if val < 30:
            return "BUY", val
        if val > 70:
            return "SELL", val
        return "NEUTRAL", val

    def _macd(close):
        if len(close) < 26:
            return "NEUTRAL"
        macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
        sig_line = macd_line.ewm(span=9, adjust=False).mean()
        m, s = float(macd_line.iloc[-1]), float(sig_line.iloc[-1])
        if pd.isna(m) or pd.isna(s):
            return "NEUTRAL"
        return "BUY" if m > s else "SELL"

    def _sma(close, period):
        if len(close) < period:
            return "NEUTRAL", None, None
        sma_val = close.rolling(period).mean().iloc[-1]
        price = close.iloc[-1]
        if pd.isna(sma_val) or pd.isna(price) or float(sma_val) == 0:
            return "NEUTRAL", None, None
        sma_f, price_f = float(sma_val), float(price)
        pct = (price_f - sma_f) / sma_f * 100
        if price_f > sma_f * 1.01:
            return "BUY", sma_f, pct
        if price_f < sma_f * 0.99:
            return "SELL", sma_f, pct
        return "NEUTRAL", sma_f, pct

    def _vote(signals):
        valid = [s for s in signals if s is not None]
        if not valid:
            return "NEUTRAL"
        threshold = len(valid) / 2
        if valid.count("BUY") > threshold:
            return "BUY"
        if valid.count("SELL") > threshold:
            return "SELL"
        return "NEUTRAL"

    def _sharpe(close, risk_free_annual=0.05):
        try:
            if len(close) < 30:
                return None
            daily_ret = close.pct_change().dropna()
            if len(daily_ret) < 30:
                return None
            std = float(daily_ret.std())
            if std == 0 or np.isnan(std):
                return None
            daily_rf = risk_free_annual / 252
            excess = float(daily_ret.mean()) - daily_rf
            return round(excess / std * np.sqrt(252), 2)
        except Exception:
            return None

    def _sortino(close, risk_free_annual=0.05):
        try:
            if len(close) < 30:
                return None
            daily_ret = close.pct_change().dropna()
            if len(daily_ret) < 30:
                return None
            daily_rf = risk_free_annual / 252
            neg_ret = daily_ret[daily_ret < 0]
            if len(neg_ret) == 0:
                return None
            down_std = float(neg_ret.std())
            if down_std == 0 or np.isnan(down_std):
                return None
            excess = float(daily_ret.mean()) - daily_rf
            return round(excess / down_std * np.sqrt(252), 2)
        except Exception:
            return None

    try:
        raw = _app._chunked_yf_download(
            " ".join(download_tickers),
            # One chunk for a typical list (a second chunk costs a 1s pause), and
            # parallel fetches: ~40 sequential history calls took ~5s cold.
            chunk_size=45,
            period="1y",
            interval="1d",
            auto_adjust=False,
            actions=True,
            progress=False,
            ignore_tz=True,
            threads=True,
        )

        if raw.empty:
            return jsonify(watching=[], counts=counts, error="No price data returned.")

        try:
            _top = raw.columns.get_level_values(0)
            has_multi = True
        except AttributeError:
            has_multi = False

        if has_multi:
            close_df = raw["Adj Close"] if "Adj Close" in _top else raw["Close"]
            unadj_close_df = raw["Close"]
            high_df = raw["High"]
            low_df = raw["Low"]
            divs_df = raw["Dividends"] if "Dividends" in _top else None
        else:
            single_symbol = download_tickers[0] if len(download_tickers) == 1 else None
            close_col = "Adj Close" if "Adj Close" in raw.columns else "Close"
            close_df = raw[[close_col]]
            unadj_close_df = raw[["Close"]]
            high_df = raw[["High"]]
            low_df = raw[["Low"]]
            divs_df = raw[["Dividends"]] if "Dividends" in raw.columns else None
            if single_symbol:
                close_df.columns = [single_symbol]
                unadj_close_df.columns = [single_symbol]
                high_df.columns = [single_symbol]
                low_df.columns = [single_symbol]
                if divs_df is not None:
                    divs_df.columns = [single_symbol]

        empty = pd.Series([], dtype=float)
        ticker_info = {}

        # NEOS publishes its own Net Assets; prefer it to Yahoo's totalAssets.
        neos_facts = _app._neos_fund_facts_batch(watching_tickers)

        for ticker in watching_tickers:
            yf_ticker_obj = _app._yf_ticker(ticker)
            description = _watchlist_security_description(
                ticker,
                stored_descriptions.get(ticker, ""),
                yf_ticker_obj,
            )
            try:
                ticker_info_data = _app._cached_yf_info(yf_ticker_obj, ticker)
                aum = ticker_info_data.get("totalAssets") or ticker_info_data.get("totalNetAssets")
                aum = float(aum) if aum is not None else None
            except Exception:
                aum = None
            if (neos_facts.get(str(ticker).upper()) or {}).get("assets"):
                aum = float(neos_facts[str(ticker).upper()]["assets"])
            has_data = (ticker in close_df.columns and
                        ticker in high_df.columns and
                        ticker in low_df.columns)
            if has_data:
                close = close_df[ticker].dropna()
                high = high_df[ticker].dropna()
                low = low_df[ticker].dropna()
            else:
                close = high = low = empty

            ao_sig, ao_val, ao_dir = _app._bss_ao(high, low, formula["ao_zero_buffer"])
            rsi_sig, rsi_val = _app._bss_rsi(
                close,
                buy_below=formula["rsi_buy_below"],
                sell_above=formula["rsi_sell_above"],
            )
            macd_sig = _app._bss_macd(close)
            sma50_sig, sma50_v, sma50_pct = _app._bss_sma(close, 50, formula["sma_buffer_pct"])
            sma200_sig, sma200_v, sma200_pct = _app._bss_sma(close, 200, formula["sma_buffer_pct"])
            # Benchmark-adjusted NAV erosion ratio
            cov_ratio, cov_sig, cov_erosion = None, None, None
            scope = nav_scopes.get(ticker, "auto")
            bench_used = resolved_benchmark.get(ticker)
            bench_valid = True
            nav_tested = False
            if divs_df is not None and has_data and bench_used:
                try:
                    t_divs_cov = divs_df[ticker].dropna() if ticker in divs_df.columns else pd.Series([], dtype=float)
                    t_divs_cov = t_divs_cov[t_divs_cov > 0]
                    nav_close = unadj_close_df[ticker].dropna() if ticker in unadj_close_df.columns else close
                    div_yield_override = yield_overrides.get(ticker)
                    if div_yield_override is not None and len(nav_close) >= 1:
                        try:
                            override_yield = float(div_yield_override) / 100.0
                            nav_price = float(nav_close.iloc[-1])
                            if override_yield > 0 and nav_price > 0:
                                t_divs_cov = pd.Series([nav_price * override_yield], dtype=float)
                        except (TypeError, ValueError):
                            pass
                    bench_close = _app._nav_benchmark_close_from_df(close_df, bench_used, close)
                    # Detect when no benchmark history was returned for an explicit override.
                    if bench_used and bench_close is close:
                        bench_parts = _app._nav_benchmark_parts(bench_used)
                        if not any(part in close_df.columns and len(close_df[part].dropna()) >= 2 for part in bench_parts):
                            bench_valid = False
                    if bench_valid:
                        cov_ratio, cov_sig, cov_erosion = _app._bss_coverage(
                            nav_close,
                            t_divs_cov,
                            bench_close,
                            low_ratio=formula["nav_buy_max_ratio"],
                            high_ratio=formula["nav_sell_above_ratio"],
                            hard_decline_pct=formula["nav_hard_decline_pct"],
                            hard_deficit_pct=formula["nav_hard_deficit_pct"],
                        )
                        nav_tested = True
                except Exception:
                    pass

            signal = _app._bss_vote(
                [ao_sig, rsi_sig, macd_sig, sma50_sig, sma200_sig, cov_sig],
                _app._signal_formula_weights(formula),
                formula["majority_pct"],
            )

            sharpe_val = _sharpe(close)
            sortino_val = _sortino(close)

            price = float(close.iloc[-1]) if len(close) >= 1 else None
            prev_price = float(close.iloc[-2]) if len(close) >= 2 else None
            change_1d = round((price - prev_price) / prev_price * 100, 2) \
                if price is not None and prev_price else None

            div_yield = None
            div_yield_source = None
            t_divs = pd.Series([], dtype=float)
            if divs_df is not None and ticker in divs_df.columns:
                try:
                    t_divs = divs_df[ticker].dropna()
                    t_divs = t_divs[t_divs > 0]
                except Exception:
                    t_divs = pd.Series([], dtype=float)

            expected_divs = t_divs
            expected_frequency = None
            official_rate = None
            official_source = None
            try:
                official_snapshot = _app._fetch_official_distribution_snapshot(ticker)
                if official_snapshot:
                    official_history = official_snapshot.get("history")
                    if official_history is not None and not official_history.empty:
                        expected_divs = official_history
                    expected_frequency = official_snapshot.get("freq")
                    official_rate = official_snapshot.get("distribution_rate_pct")
                    official_source = official_snapshot.get("source") or "Fund Site"
            except Exception:
                pass

            price_history = (
                unadj_close_df[ticker].dropna()
                if ticker in unadj_close_df.columns
                else close
            )
            div_yield, annualization_source = _app._expected_annual_distribution_yield_pct(
                ticker,
                price,
                expected_divs,
                frequency=expected_frequency,
                price_history=price_history,
                distribution_rate_pct=official_rate,
            )
            if div_yield is not None:
                base_source = official_source or "Yahoo Finance"
                source_labels = {
                    "issuer_distribution_rate": "issuer distribution rate",
                    "annualized_since_launch": "annualized since launch",
                    "annualized_recent_distributions": "annualized current distributions",
                    "annualized_average_distribution": "annualized average distribution",
                    "latest_distribution_rate": "latest distribution annualized",
                    "trailing_12_month": "trailing 12 months",
                }
                detail = source_labels.get(annualization_source, "annualized distributions")
                div_yield_source = f"{base_source} - {detail}"

            div_yield_override = yield_overrides.get(ticker)
            if div_yield_override is not None:
                try:
                    div_yield = round(float(div_yield_override), 2)
                    div_yield_source = "Manual override"
                except (TypeError, ValueError):
                    pass

            one_yr_ret = None
            if len(close) >= 2:
                first_price = float(close.iloc[0])
                if first_price > 0:
                    one_yr_ret = round((price - first_price) / first_price * 100, 2)

            nav_erosion = False
            unadj_close = unadj_close_df[ticker].dropna() if ticker in unadj_close_df.columns else pd.Series([], dtype=float)
            if len(unadj_close) >= 2:
                unadj_first = float(unadj_close.iloc[0])
                unadj_last = float(unadj_close.iloc[-1])
                if unadj_first > 0:
                    unadj_ret = (unadj_last - unadj_first) / unadj_first * 100
                    if unadj_ret < -5:
                        nav_erosion = True

            ticker_info[ticker] = {
                "description": description,
                "aum": aum,
                "price": round(price, 2) if price is not None else None,
                "change_1d": change_1d,
                "div_yield": div_yield,
                "div_yield_source": div_yield_source,
                "div_yield_overridden": ticker in yield_overrides,
                "signal": signal,
                "ao_sig": ao_sig,
                "ao_val": round(ao_val, 4) if ao_val is not None else None,
                "ao_dir": ao_dir,
                "rsi_sig": rsi_sig,
                "rsi_val": round(rsi_val, 1) if rsi_val is not None else None,
                "macd_sig": macd_sig,
                "sma50_sig": sma50_sig,
                "sma50_pct": round(sma50_pct, 1) if sma50_pct is not None else None,
                "sma200_sig": sma200_sig,
                "sma200_pct": round(sma200_pct, 1) if sma200_pct is not None else None,
                "one_yr_ret": one_yr_ret,
                "nav_erosion": nav_erosion,
                "sharpe": round(sharpe_val, 2) if sharpe_val is not None else None,
                "sortino": round(sortino_val, 2) if sortino_val is not None else None,
                "cov_ratio": round(cov_ratio, 4) if cov_ratio is not None else None,
                "cov_sig": cov_sig,
                "nav_erosion_prob": cov_erosion,
                "nav_erosion_scope": scope,
                "nav_benchmark_override": nav_bench_overrides.get(ticker, ""),
                "benchmark": bench_used,
                "benchmark_valid": bench_valid,
                "nav_tested": nav_tested,
            }

        # Build watching result rows
        for wr in watching_rows:
            t = wr["ticker"]
            info = ticker_info.get(t, {})
            result_rows.append({
                "ticker": t,
                "notes": wr["notes"] or "",
                **info,
            })

    except Exception:
        import traceback
        error = traceback.format_exc(limit=5)

    # Scrub NaN/NaT
    def _scrub(obj):
        if isinstance(obj, list):
            return [_scrub(v) for v in obj]
        if isinstance(obj, dict):
            return {k: _scrub(v) for k, v in obj.items()}
        if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
            return None
        if obj is pd.NaT:
            return None
        if hasattr(obj, 'isoformat'):
            return obj.isoformat()
        return obj

    result_rows = _scrub(result_rows)

    counts = {"BUY": 0, "SELL": 0, "NEUTRAL": 0}
    for row in result_rows:
        sig = row.get("signal", "NEUTRAL")
        counts[sig] = counts.get(sig, 0) + 1

    return jsonify(watching=result_rows, counts=counts, error=error)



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
