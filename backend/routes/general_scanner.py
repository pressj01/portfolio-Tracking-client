"""General Scanner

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


# ── General Scanner ────────────────────────────────────────────────────────────

@_route("/api/general-scanner/universe", methods=["GET", "POST", "DELETE"])
def general_scanner_universe():
    """Manage the ticker universe for the general scanner."""
    conn = _app.get_connection()

    if request.method == "POST":
        data = request.get_json(force=True)
        tickers = data.get("tickers", [])
        asset_type = data.get("asset_type", "Stock")
        added = 0
        for t in tickers:
            t = str(t).strip().upper()
            if not t:
                continue
            conn.execute(
                "INSERT OR IGNORE INTO general_scanner_universe (ticker, asset_type) VALUES (?, ?)",
                (t, asset_type),
            )
            added += 1
        conn.commit()
        conn.close()
        return jsonify(ok=True, added=added)

    if request.method == "DELETE":
        data = request.get_json(force=True)
        tickers = data.get("tickers", [])
        if tickers:
            placeholders = ",".join("?" for _ in tickers)
            conn.execute(f"DELETE FROM general_scanner_universe WHERE ticker IN ({placeholders})",
                         [t.upper() for t in tickers])
            conn.execute(f"DELETE FROM general_scanner_cache WHERE ticker IN ({placeholders})",
                         [t.upper() for t in tickers])
        conn.commit()
        conn.close()
        return jsonify(ok=True)

    # GET
    rows = conn.execute(
        "SELECT ticker, asset_type, added_date FROM general_scanner_universe ORDER BY ticker"
    ).fetchall()
    conn.close()
    return jsonify(rows=[{"ticker": r["ticker"], "asset_type": r["asset_type"]} for r in rows])

_OPTION_INCOME_TEXT_KEYWORDS = (
    "option income",
    "covered call",
    "buy write",
    "monthly option",
    "option premium",
)


def _general_scanner_refresh_impl(tickers, type_map, force_info=False):
    """Fetch/refresh scanner data for a supplied ticker list."""
    import yfinance as yf
    import warnings
    warnings.filterwarnings("ignore")
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import numpy as np

    if not tickers:
        return {"ok": True, "refreshed": 0, "errors": [], "info_fetched": 0, "info_skipped": 0}

    conn = _app.get_connection()
    cached = conn.execute("SELECT ticker FROM general_scanner_cache WHERE name IS NOT NULL AND name != ''").fetchall()
    cached_set = {r["ticker"] for r in cached}
    conn.close()
    info_tickers = tickers if force_info else [t for t in tickers if t not in cached_set]

    import time as _time

    # ── 1. Bulk download price history in batches to avoid rate limits ────────
    BATCH_SIZE = 50
    all_hist = {}  # ticker -> {Close: Series, Volume: Series}

    for i in range(0, len(tickers), BATCH_SIZE):
        batch = tickers[i:i + BATCH_SIZE]
        try:
            hist = _app._chunked_yf_download(batch, period="1y", interval="1d",
                               auto_adjust=True, progress=False, threads=True)
            multi = len(batch) > 1
            for t in batch:
                try:
                    if multi:
                        close = hist["Close"][t].dropna()
                        vol = hist["Volume"][t].dropna()
                        high = hist["High"][t].dropna()
                        low = hist["Low"][t].dropna()
                    else:
                        close = hist["Close"].dropna()
                        vol = hist["Volume"].dropna()
                        high = hist["High"].dropna()
                        low = hist["Low"].dropna()
                    all_hist[t] = {"Close": close, "Volume": vol, "High": high, "Low": low}
                except Exception:
                    pass
        except Exception:
            pass
        if i + BATCH_SIZE < len(tickers):
            _time.sleep(2)  # pause between batches to avoid rate limits

    def _compute_technicals(t):
        """Compute SMA-20/50/200, RSI-14, MACD, Slow Stochastic, change% from downloaded price data."""
        try:
            data = all_hist.get(t)
            if not data:
                return t, {}
            close = data["Close"]
            vol = data["Volume"]

            if len(close) < 2:
                return t, {}

            price = float(close.iloc[-1])
            prev = float(close.iloc[-2])
            change_pct = round((price - prev) / prev * 100, 2) if prev else None

            sma_20 = round(float(close.rolling(20).mean().iloc[-1]), 2) if len(close) >= 20 else None
            sma_50 = round(float(close.rolling(50).mean().iloc[-1]), 2) if len(close) >= 50 else None
            sma_200 = round(float(close.rolling(200).mean().iloc[-1]), 2) if len(close) >= 200 else None

            # Previous-day SMAs (for cross detection)
            prev_sma_20 = round(float(close.rolling(20).mean().iloc[-2]), 2) if len(close) >= 21 else None
            prev_sma_50 = round(float(close.rolling(50).mean().iloc[-2]), 2) if len(close) >= 51 else None
            prev_sma_200 = round(float(close.rolling(200).mean().iloc[-2]), 2) if len(close) >= 201 else None

            # RSI 14
            rsi_14 = None
            if len(close) >= 15:
                delta = close.diff()
                gain = delta.where(delta > 0, 0.0).rolling(14).mean().iloc[-1]
                loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean().iloc[-1]
                if loss != 0:
                    rs = gain / loss
                    rsi_14 = round(100 - (100 / (1 + rs)), 2)

            # MACD (12, 26, 9)
            macd_line = macd_signal = macd_hist = None
            if len(close) >= 35:
                ema_12 = close.ewm(span=12, adjust=False).mean()
                ema_26 = close.ewm(span=26, adjust=False).mean()
                macd_series = ema_12 - ema_26
                signal_series = macd_series.ewm(span=9, adjust=False).mean()
                hist_series = macd_series - signal_series
                macd_line = round(float(macd_series.iloc[-1]), 4)
                macd_signal = round(float(signal_series.iloc[-1]), 4)
                macd_hist = round(float(hist_series.iloc[-1]), 4)
                # Previous day for cross detection
                prev_macd = round(float(macd_series.iloc[-2]), 4)
                prev_signal = round(float(signal_series.iloc[-2]), 4)

            # Slow Stochastic (14, 3, 3)
            stoch_k = stoch_d = None
            if len(close) >= 17 and "High" in data and "Low" in data:
                high = data["High"]
                low = data["Low"]
                low_14 = low.rolling(14).min()
                high_14 = high.rolling(14).max()
                fast_k = 100 * (close - low_14) / (high_14 - low_14)
                slow_k = fast_k.rolling(3).mean()  # %K (smoothed)
                slow_d = slow_k.rolling(3).mean()  # %D
                stoch_k = round(float(slow_k.iloc[-1]), 2) if not np.isnan(slow_k.iloc[-1]) else None
                stoch_d = round(float(slow_d.iloc[-1]), 2) if not np.isnan(slow_d.iloc[-1]) else None

            avg_volume = round(float(vol.tail(50).mean()), 0) if len(vol) >= 5 else None
            volume = float(vol.iloc[-1]) if len(vol) > 0 else None
            week52_high = round(float(close.tail(252).max()), 2) if len(close) >= 20 else None
            week52_low = round(float(close.tail(252).min()), 2) if len(close) >= 20 else None

            return t, {
                "price": round(price, 2), "change_pct": change_pct,
                "sma_20": sma_20, "sma_50": sma_50, "sma_200": sma_200,
                "prev_sma_20": prev_sma_20, "prev_sma_50": prev_sma_50, "prev_sma_200": prev_sma_200,
                "rsi_14": rsi_14,
                "macd_line": macd_line, "macd_signal": macd_signal, "macd_hist": macd_hist,
                "stoch_k": stoch_k, "stoch_d": stoch_d,
                "avg_volume": avg_volume, "volume": volume,
                "week52_high": week52_high, "week52_low": week52_low,
            }
        except Exception:
            return t, {}

    tech_data = {}
    for t in tickers:
        ticker, vals = _compute_technicals(t)
        tech_data[ticker] = vals

    # ── 2. Fetch fundamentals via Ticker.info (batched + threaded) ───────────
    errors = []
    fund_data = {}

    def _fetch_info(t):
        """Fundamentals for one ticker, falling back to the last good scrape.

        `.info` is the slowest and most throttle-prone call in the app, and this
        loop makes one per ticker. Fundamentals barely move day to day, so a
        throttled scrape is far better served by the previous good answer than
        by an error row that blanks the ticker's whole fundamentals block.
        """

        def _load():
            info = _app._yf_ticker(t).info or {}
            if not info:
                # Distinguishable from a successful scrape of a sparse ticker:
                # an empty payload means the request did not really land, and
                # persisting it would overwrite good stored fundamentals.
                raise ValueError("empty info payload")
            etf_cat = info.get("category", "")
            etf_category, etf_strategy, etf_cap_size = _app._classify_etf(etf_cat, t)
            return {
                "name": info.get("shortName") or info.get("longName", ""),
                "sector": info.get("sector", ""),
                "industry": info.get("industry", ""),
                "country": info.get("country", ""),
                "market_cap": info.get("marketCap"),
                "pe_ratio": info.get("trailingPE"),
                "forward_pe": info.get("forwardPE"),
                "peg_ratio": info.get("trailingPegRatio"),
                "ps_ratio": info.get("priceToSalesTrailing12Months"),
                "pb_ratio": info.get("priceToBook"),
                "dividend_yield": round(float(info["dividendYield"]), 2) if info.get("dividendYield") else None,
                "eps": info.get("trailingEps"),
                "revenue": info.get("totalRevenue"),
                "profit_margin": round(info.get("profitMargins", 0) * 100, 2) if info.get("profitMargins") else None,
                "roe": round(info.get("returnOnEquity", 0) * 100, 2) if info.get("returnOnEquity") else None,
                "debt_to_equity": info.get("debtToEquity"),
                "current_ratio": info.get("currentRatio"),
                "beta": info.get("beta"),
                "expense_ratio": round(float(info["netExpenseRatio"]), 4) if info.get("netExpenseRatio") else (round(float(info["annualReportExpenseRatio"]), 4) if info.get("annualReportExpenseRatio") else None),
                "aum": info.get("totalAssets"),
                "etf_category": etf_category,
                "etf_strategy": etf_strategy,
                "etf_cap_size": etf_cap_size,
                "three_year_return": round(info["threeYearAverageReturn"] * 100, 8) if info.get("threeYearAverageReturn") else None,
                "five_year_return": round(info["fiveYearAverageReturn"] * 100, 8) if info.get("fiveYearAverageReturn") else None,
                "ytd_return": round(info["ytdReturn"], 8) if info.get("ytdReturn") else None,
                "beta_3y": info.get("beta3Year"),
                "fund_family": info.get("fundFamily", ""),
            }

        mapped, meta = _app.yahoo_gateway.fetch("scanner_fundamentals", t, _load)
        if mapped is None:
            return t, {"_error": meta["error"] or "no fundamentals returned"}
        return t, ({**mapped, "_stale": True} if meta["stale"] else mapped)

    INFO_BATCH = 10
    stale_fundamentals = []
    feed_cooldown_sec = 0.0
    for i in range(0, len(info_tickers), INFO_BATCH):
        # Stop rather than grind through the remaining batches once the breaker
        # has shut. Every further request is refused locally anyway, and the
        # ones that do slip through only extend the throttle. The tickers not
        # reached simply keep the fundamentals already in the cache.
        if _app.yahoo_gateway.is_cooling_down():
            feed_cooldown_sec = _app.yahoo_gateway.cooldown_remaining()
            break
        batch = info_tickers[i:i + INFO_BATCH]
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = {pool.submit(_fetch_info, t): t for t in batch}
            for fut in as_completed(futures):
                t, result = fut.result()
                if "_error" in result:
                    errors.append({"ticker": t, "error": result["_error"]})
                else:
                    # `_stale` is bookkeeping, not a column: the upsert below
                    # builds its column list straight from these keys.
                    if result.pop("_stale", False):
                        stale_fundamentals.append(t)
                    fund_data[t] = result
        if i + INFO_BATCH < len(info_tickers):
            _time.sleep(1)  # pause between info batches to avoid rate limits
    # Whatever was buffered during the sweep, on disk before the response says
    # the refresh succeeded.
    _app.yahoo_gateway.flush_persisted()

    # ── 3. Merge and upsert into cache ───────────────────────────────────────
    # Commit every UPSERT_BATCH rows so concurrent readers/writers aren't
    # blocked for the entire refresh (avoids "database is locked" errors on
    # /scan and /universe while a force refresh is in flight).
    UPSERT_BATCH = 25
    conn = _app.get_connection()
    refreshed = 0
    since_commit = 0
    strategy_overrides = _app._ticker_strategy_overrides()
    for t in tickers:
        tech = tech_data.get(t, {})
        fund = fund_data.get(t, {})
        if not tech and not fund:
            continue
        # Apply ticker-based strategy override if info wasn't fetched
        if "etf_strategy" not in fund and t in strategy_overrides:
            fund["etf_strategy"] = strategy_overrides[t]
        merged = {**tech, **fund, "asset_type": type_map.get(t, "Stock")}
        cols = ["ticker"] + list(merged.keys()) + ["updated_at"]
        vals = [t] + list(merged.values()) + [pd.Timestamp.now().isoformat()]
        placeholders = ",".join("?" for _ in cols)
        upsert_cols = ",".join(cols)
        update_set = ",".join(f"{c}=excluded.{c}" for c in cols if c != "ticker")
        conn.execute(
            f"INSERT INTO general_scanner_cache ({upsert_cols}) VALUES ({placeholders}) "
            f"ON CONFLICT(ticker) DO UPDATE SET {update_set}",
            vals,
        )
        refreshed += 1
        since_commit += 1
        if since_commit >= UPSERT_BATCH:
            conn.commit()
            since_commit = 0

    conn.commit()
    conn.close()
    return {
        "ok": True,
        "refreshed": refreshed,
        "errors": errors,
        "info_fetched": len(fund_data),
        "info_skipped": len(tickers) - len(info_tickers) if not force_info else 0,
        # A refresh that was cut short by the rate limiter still reports ok:
        # the rows it did write are good. These say how complete it actually
        # was, so the screen can offer a retry instead of implying the cache is
        # now current.
        "stale_fundamentals": stale_fundamentals,
        "feed_cooling_down": feed_cooldown_sec > 0,
        "feed_retry_after_sec": round(feed_cooldown_sec, 1),
    }


@_route("/api/general-scanner/refresh", methods=["POST"])
def general_scanner_refresh():
    """Fetch/refresh data from yfinance for universe tickers. Uses ThreadPoolExecutor."""
    conn = _app.get_connection()
    try:
        rows = conn.execute("SELECT ticker, asset_type FROM general_scanner_universe ORDER BY ticker").fetchall()
        if not rows:
            _app._ensure_general_scanner_default_universe(conn)
            conn.commit()
            rows = conn.execute("SELECT ticker, asset_type FROM general_scanner_universe ORDER BY ticker").fetchall()
    finally:
        conn.close()
    total = len(rows)
    try:
        offset = max(0, int(request.args.get("offset", 0)))
    except (TypeError, ValueError):
        offset = 0
    limit_arg = request.args.get("limit")
    if limit_arg is not None:
        try:
            limit = max(1, min(100, int(limit_arg)))
        except (TypeError, ValueError):
            limit = 50
        rows = rows[offset:offset + limit]
    else:
        limit = None
        rows = rows[offset:]
    tickers = [r["ticker"] for r in rows]
    type_map = {r["ticker"]: r["asset_type"] for r in rows}
    force_info = request.args.get("force", "false").lower() == "true"
    result = _general_scanner_refresh_impl(tickers, type_map, force_info=force_info)
    processed = len(tickers)
    result.update({
        "total": total,
        "offset": offset,
        "limit": limit,
        "processed": processed,
        "has_more": offset + processed < total,
    })
    return jsonify(result)


@_route("/api/general-scanner/pull", methods=["POST"])
def general_scanner_pull():
    """Fetch scanner data for ad hoc tickers without adding them to the saved universe."""
    data = request.get_json(force=True)
    raw_tickers = data.get("tickers", [])
    asset_type = data.get("asset_type", "Stock")
    force_info = bool(data.get("force", False))
    tickers = []
    type_map = {}
    for t in raw_tickers:
        ticker = str(t).strip().upper()
        if not ticker:
            continue
        if ticker not in type_map:
            tickers.append(ticker)
        type_map[ticker] = asset_type
    return jsonify(_general_scanner_refresh_impl(tickers, type_map, force_info=force_info))


@_route("/api/general-scanner/scan")
def general_scanner_scan():
    """Return cached scanner data with server-side filtering, sorting, and pagination."""
    conn = _app.get_connection()

    # Filters
    asset_type = request.args.get("asset_type", "")
    sector = request.args.get("sector", "")
    industry = request.args.get("industry", "")
    country = request.args.get("country", "")
    etf_strategy = request.args.get("etf_strategy", "")
    etf_cap_size = request.args.get("etf_cap_size", "")
    signal = request.args.get("signal", "")
    tickers_param = request.args.get("tickers", "")

    # Range filters: param_min / param_max
    range_cols = [
        "market_cap", "price", "pe_ratio", "forward_pe", "peg_ratio", "ps_ratio",
        "pb_ratio", "dividend_yield", "eps", "profit_margin", "roe",
        "debt_to_equity", "current_ratio", "beta", "rsi_14", "change_pct",
        "volume", "avg_volume", "expense_ratio", "sma_20", "sma_50", "sma_200",
    ]

    where = []
    params = []

    if asset_type:
        where.append("c.asset_type = ?")
        params.append(asset_type)
    if sector:
        where.append("c.sector = ?")
        params.append(sector)
    if industry:
        where.append("c.industry = ?")
        params.append(industry)
    if country:
        where.append("c.country = ?")
        params.append(country)
    if etf_strategy:
        where.append("c.etf_strategy = ?")
        params.append(etf_strategy)
    if etf_cap_size:
        where.append("c.etf_cap_size = ?")
        params.append(etf_cap_size)
    if tickers_param:
        tickers = [t.strip().upper() for t in tickers_param.split(",") if t.strip()]
        if tickers:
            placeholders = ",".join("?" for _ in tickers)
            where.append(f"c.ticker IN ({placeholders})")
            params.extend(tickers)

    signal_sort_override = None
    signal_dir_override = None
    if signal == "top_gainers":
        where.append("c.change_pct IS NOT NULL AND c.change_pct > 0")
        signal_sort_override = "change_pct"
        signal_dir_override = "DESC"
    elif signal == "top_losers":
        where.append("c.change_pct IS NOT NULL AND c.change_pct < 0")
        signal_sort_override = "change_pct"
        signal_dir_override = "ASC"
    elif signal == "new_high":
        where.append("c.week52_high IS NOT NULL AND c.price IS NOT NULL AND c.price >= c.week52_high * 0.995")
        signal_sort_override = "change_pct"
        signal_dir_override = "DESC"
    elif signal == "new_low":
        where.append("c.week52_low IS NOT NULL AND c.price IS NOT NULL AND c.price <= c.week52_low * 1.005")
        signal_sort_override = "change_pct"
        signal_dir_override = "ASC"
    elif signal == "most_volatile":
        where.append("c.change_pct IS NOT NULL")
        signal_sort_override = "change_pct"
        signal_dir_override = "DESC"
    elif signal == "most_active":
        where.append("c.volume IS NOT NULL")
        signal_sort_override = "volume"
        signal_dir_override = "DESC"
    elif signal == "unusual_volume":
        where.append("c.volume IS NOT NULL AND c.avg_volume IS NOT NULL AND c.avg_volume > 0 AND (c.volume / c.avg_volume) >= 2")
        signal_sort_override = "volume"
        signal_dir_override = "DESC"
    elif signal == "overbought":
        where.append("c.rsi_14 IS NOT NULL AND c.rsi_14 >= 70")
        signal_sort_override = "rsi_14"
        signal_dir_override = "DESC"
    elif signal == "oversold":
        where.append("c.rsi_14 IS NOT NULL AND c.rsi_14 <= 30")
        signal_sort_override = "rsi_14"
        signal_dir_override = "ASC"
    elif signal == "price_above_sma20":
        where.append("c.price IS NOT NULL AND c.sma_20 IS NOT NULL AND c.price > c.sma_20")
    elif signal == "price_above_sma50":
        where.append("c.price IS NOT NULL AND c.sma_50 IS NOT NULL AND c.price > c.sma_50")
    elif signal == "price_above_sma200":
        where.append("c.price IS NOT NULL AND c.sma_200 IS NOT NULL AND c.price > c.sma_200")
    elif signal == "golden_cross_setup":
        where.append("c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_50 > c.sma_200")
    elif signal == "death_cross_setup":
        where.append("c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_50 < c.sma_200")

    for col in range_cols:
        lo = request.args.get(f"{col}_min")
        hi = request.args.get(f"{col}_max")
        if lo is not None and lo != "":
            where.append(f"c.{col} >= ?")
            params.append(float(lo))
        if hi is not None and hi != "":
            where.append(f"c.{col} <= ?")
            params.append(float(hi))

    # ── 20-Day SMA filter ──
    sma20_f = request.args.get("sma20_filter", "")
    _sma_map_20 = {
        "price_above":       "c.price > c.sma_20 AND c.sma_20 IS NOT NULL",
        "price_below":       "c.price < c.sma_20 AND c.sma_20 IS NOT NULL",
        "price_crossed_above": "c.price > c.sma_20 AND c.prev_sma_20 IS NOT NULL AND c.price - c.sma_20 >= 0 AND (SELECT c2.price FROM general_scanner_cache c2 WHERE c2.ticker = c.ticker) IS NOT NULL AND c.prev_sma_20 IS NOT NULL",
        "price_10pct_above": "c.sma_20 IS NOT NULL AND c.price > c.sma_20 * 1.10",
        "price_10pct_below": "c.sma_20 IS NOT NULL AND c.price < c.sma_20 * 0.90",
        "price_20pct_above": "c.sma_20 IS NOT NULL AND c.price > c.sma_20 * 1.20",
        "price_20pct_below": "c.sma_20 IS NOT NULL AND c.price < c.sma_20 * 0.80",
        "price_30pct_below": "c.sma_20 IS NOT NULL AND c.price < c.sma_20 * 0.70",
        "price_50pct_above": "c.sma_20 IS NOT NULL AND c.price > c.sma_20 * 1.50",
        "price_50pct_below": "c.sma_20 IS NOT NULL AND c.price < c.sma_20 * 0.50",
    }
    if sma20_f in _sma_map_20:
        where.append(_sma_map_20[sma20_f])

    # ── 50-Day SMA filter ──
    sma50_f = request.args.get("sma50_filter", "")
    _sma_map_50 = {
        "price_above":       "c.price > c.sma_50 AND c.sma_50 IS NOT NULL",
        "price_below":       "c.price < c.sma_50 AND c.sma_50 IS NOT NULL",
        "price_10pct_above": "c.sma_50 IS NOT NULL AND c.price > c.sma_50 * 1.10",
        "price_10pct_below": "c.sma_50 IS NOT NULL AND c.price < c.sma_50 * 0.90",
        "price_20pct_above": "c.sma_50 IS NOT NULL AND c.price > c.sma_50 * 1.20",
        "price_20pct_below": "c.sma_50 IS NOT NULL AND c.price < c.sma_50 * 0.80",
        "price_30pct_below": "c.sma_50 IS NOT NULL AND c.price < c.sma_50 * 0.70",
        "price_50pct_above": "c.sma_50 IS NOT NULL AND c.price > c.sma_50 * 1.50",
        "price_50pct_below": "c.sma_50 IS NOT NULL AND c.price < c.sma_50 * 0.50",
        "sma20_above":       "c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.sma_20 > c.sma_50",
        "sma20_below":       "c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.sma_20 < c.sma_50",
        "sma20_cross_above": "c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.prev_sma_20 IS NOT NULL AND c.prev_sma_50 IS NOT NULL AND c.sma_20 > c.sma_50 AND c.prev_sma_20 <= c.prev_sma_50",
        "sma20_cross_below": "c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.prev_sma_20 IS NOT NULL AND c.prev_sma_50 IS NOT NULL AND c.sma_20 < c.sma_50 AND c.prev_sma_20 >= c.prev_sma_50",
    }
    if sma50_f in _sma_map_50:
        where.append(_sma_map_50[sma50_f])

    # ── 200-Day SMA filter ──
    sma200_f = request.args.get("sma200_filter", "")
    _sma_map_200 = {
        "price_above":       "c.price > c.sma_200 AND c.sma_200 IS NOT NULL",
        "price_below":       "c.price < c.sma_200 AND c.sma_200 IS NOT NULL",
        "price_10pct_above": "c.sma_200 IS NOT NULL AND c.price > c.sma_200 * 1.10",
        "price_10pct_below": "c.sma_200 IS NOT NULL AND c.price < c.sma_200 * 0.90",
        "price_20pct_above": "c.sma_200 IS NOT NULL AND c.price > c.sma_200 * 1.20",
        "price_20pct_below": "c.sma_200 IS NOT NULL AND c.price < c.sma_200 * 0.80",
        "price_30pct_below": "c.sma_200 IS NOT NULL AND c.price < c.sma_200 * 0.70",
        "price_50pct_above": "c.sma_200 IS NOT NULL AND c.price > c.sma_200 * 1.50",
        "price_50pct_below": "c.sma_200 IS NOT NULL AND c.price < c.sma_200 * 0.50",
        "sma50_above":       "c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_50 > c.sma_200",
        "sma50_below":       "c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_50 < c.sma_200",
        "sma50_cross_above": "c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.prev_sma_50 IS NOT NULL AND c.prev_sma_200 IS NOT NULL AND c.sma_50 > c.sma_200 AND c.prev_sma_50 <= c.prev_sma_200",
        "sma50_cross_below": "c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.prev_sma_50 IS NOT NULL AND c.prev_sma_200 IS NOT NULL AND c.sma_50 < c.sma_200 AND c.prev_sma_50 >= c.prev_sma_200",
        "sma20_above":       "c.sma_20 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_20 > c.sma_200",
        "sma20_below":       "c.sma_20 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_20 < c.sma_200",
    }
    if sma200_f in _sma_map_200:
        where.append(_sma_map_200[sma200_f])

    # ── Combined SMA alignment filters ──
    sma_align = request.args.get("sma_alignment", "")
    if sma_align == "20_above_50_above_200":
        where.append("c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_20 > c.sma_50 AND c.sma_50 > c.sma_200")
    elif sma_align == "20_below_50_below_200":
        where.append("c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.sma_20 < c.sma_50 AND c.sma_50 < c.sma_200")
    elif sma_align == "price_above_all":
        where.append("c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.price > c.sma_20 AND c.price > c.sma_50 AND c.price > c.sma_200")
    elif sma_align == "price_below_all":
        where.append("c.sma_20 IS NOT NULL AND c.sma_50 IS NOT NULL AND c.sma_200 IS NOT NULL AND c.price < c.sma_20 AND c.price < c.sma_50 AND c.price < c.sma_200")

    # ── MACD filter ──
    macd_f = request.args.get("macd_filter", "")
    _macd_map = {
        "bullish":           "c.macd_line IS NOT NULL AND c.macd_line > c.macd_signal",
        "bearish":           "c.macd_line IS NOT NULL AND c.macd_line < c.macd_signal",
        "bullish_cross":     "c.macd_line IS NOT NULL AND c.macd_hist > 0 AND c.macd_hist IS NOT NULL",
        "bearish_cross":     "c.macd_line IS NOT NULL AND c.macd_hist < 0 AND c.macd_hist IS NOT NULL",
        "positive":          "c.macd_line IS NOT NULL AND c.macd_line > 0",
        "negative":          "c.macd_line IS NOT NULL AND c.macd_line < 0",
    }
    if macd_f in _macd_map:
        where.append(_macd_map[macd_f])

    # ── Stochastic filter ──
    stoch_f = request.args.get("stoch_filter", "")
    _stoch_map = {
        "overbought":    "c.stoch_k IS NOT NULL AND c.stoch_k > 80",
        "oversold":      "c.stoch_k IS NOT NULL AND c.stoch_k < 20",
        "bullish":       "c.stoch_k IS NOT NULL AND c.stoch_d IS NOT NULL AND c.stoch_k > c.stoch_d",
        "bearish":       "c.stoch_k IS NOT NULL AND c.stoch_d IS NOT NULL AND c.stoch_k < c.stoch_d",
        "neutral":       "c.stoch_k IS NOT NULL AND c.stoch_k >= 20 AND c.stoch_k <= 80",
    }
    if stoch_f in _stoch_map:
        where.append(_stoch_map[stoch_f])

    # Keep backwards compatibility with old checkbox filters
    if request.args.get("above_sma_20") == "true":
        where.append("c.price > c.sma_20 AND c.sma_20 IS NOT NULL")
    if request.args.get("below_sma_20") == "true":
        where.append("c.price < c.sma_20 AND c.sma_20 IS NOT NULL")
    if request.args.get("above_sma_50") == "true":
        where.append("c.price > c.sma_50 AND c.sma_50 IS NOT NULL")
    if request.args.get("below_sma_50") == "true":
        where.append("c.price < c.sma_50 AND c.sma_50 IS NOT NULL")
    if request.args.get("above_sma_200") == "true":
        where.append("c.price > c.sma_200 AND c.sma_200 IS NOT NULL")
    if request.args.get("below_sma_200") == "true":
        where.append("c.price < c.sma_200 AND c.sma_200 IS NOT NULL")

    # 52-week filters
    pct_52hi = request.args.get("pct_from_52high")
    if pct_52hi:
        where.append("c.week52_high > 0 AND ((c.week52_high - c.price) / c.week52_high * 100) <= ?")
        params.append(float(pct_52hi))
    pct_52lo = request.args.get("pct_from_52low")
    if pct_52lo:
        where.append("c.week52_low > 0 AND ((c.price - c.week52_low) / c.week52_low * 100) <= ?")
        params.append(float(pct_52lo))

    # Sorting
    sort_col = signal_sort_override or request.args.get("sort", "ticker")
    sort_dir = signal_dir_override or ("DESC" if request.args.get("dir", "asc").lower() == "desc" else "ASC")
    allowed_sort = {
        "ticker", "name", "sector", "industry", "country", "market_cap", "price",
        "pe_ratio", "forward_pe", "peg_ratio", "ps_ratio", "pb_ratio",
        "dividend_yield", "eps", "revenue", "profit_margin", "roe",
        "debt_to_equity", "current_ratio", "beta", "week52_high", "week52_low",
        "avg_volume", "sma_20", "sma_50", "sma_200", "rsi_14", "change_pct",
        "volume", "asset_type", "expense_ratio", "aum",
        "etf_category", "etf_strategy", "etf_cap_size",
        "macd_line", "macd_signal", "macd_hist", "stoch_k", "stoch_d",
    }
    if sort_col not in allowed_sort:
        sort_col = "ticker"

    # Pagination
    page = max(1, int(request.args.get("page", 1)))
    per_page = min(200, max(10, int(request.args.get("per_page", 50))))
    offset = (page - 1) * per_page

    where_clause = (" WHERE " + " AND ".join(where)) if where else ""

    count_sql = f"SELECT COUNT(*) FROM general_scanner_cache c{where_clause}"
    total = conn.execute(count_sql, params).fetchone()[0]

    data_sql = (
        f"SELECT * FROM general_scanner_cache c{where_clause} "
        f"ORDER BY c.{sort_col} {sort_dir} LIMIT ? OFFSET ?"
    )
    rows = conn.execute(data_sql, params + [per_page, offset]).fetchall()

    # Also get distinct values for dropdown filters
    sectors = [r[0] for r in conn.execute(
        "SELECT DISTINCT sector FROM general_scanner_cache WHERE sector != '' ORDER BY sector"
    ).fetchall()]
    industries = [r[0] for r in conn.execute(
        "SELECT DISTINCT industry FROM general_scanner_cache WHERE industry != '' ORDER BY industry"
    ).fetchall()]
    countries = [r[0] for r in conn.execute(
        "SELECT DISTINCT country FROM general_scanner_cache WHERE country != '' ORDER BY country"
    ).fetchall()]
    etf_strategies = [r[0] for r in conn.execute(
        "SELECT DISTINCT etf_strategy FROM general_scanner_cache WHERE etf_strategy IS NOT NULL AND etf_strategy != '' ORDER BY etf_strategy"
    ).fetchall()]
    etf_cap_sizes = [r[0] for r in conn.execute(
        "SELECT DISTINCT etf_cap_size FROM general_scanner_cache WHERE etf_cap_size IS NOT NULL AND etf_cap_size != '' ORDER BY etf_cap_size"
    ).fetchall()]

    conn.close()

    results = [dict(r) for r in rows]

    return jsonify(
        rows=results, total=total, page=page, per_page=per_page,
        pages=(total + per_page - 1) // per_page,
        filters={
            "sectors": sectors, "industries": industries, "countries": countries,
            "etf_strategies": etf_strategies, "etf_cap_sizes": etf_cap_sizes,
        },
    )


@_route("/api/general-scanner/presets")
def general_scanner_presets():
    """Return preset ticker lists the user can load into the universe."""
    presets = {
        "sp500_top50": [
            "AAPL", "MSFT", "AMZN", "NVDA", "GOOGL", "META", "BRK-B", "LLY", "AVGO", "JPM",
            "TSLA", "UNH", "V", "XOM", "MA", "PG", "COST", "JNJ", "HD", "ABBV",
            "MRK", "WMT", "BAC", "KO", "PEP", "NFLX", "ORCL", "CRM", "AMD", "TMO",
            "CVX", "LIN", "ADBE", "MCD", "ACN", "CSCO", "ABT", "WFC", "DHR", "TXN",
            "NEE", "PM", "CMCSA", "AMGN", "IBM", "RTX", "INTC", "HON", "UNP", "QCOM",
        ],
        "popular_etfs": [
            "SPY", "QQQ", "VTI", "VOO", "IWM", "DIA", "ARKK", "XLF", "XLE", "XLK",
            "XLV", "XLI", "XLP", "XLU", "XLY", "XLB", "XLRE", "VNQ", "GLD", "SLV",
            "TLT", "HYG", "LQD", "BND", "EMB", "VWO", "EFA", "IEMG", "VEA", "SCHD",
            "JEPI", "JEPQ", "VIG", "DVY", "HDV", "DGRO", "VYM", "SPHD", "PFF", "QYLD",
        ],
        "dividend_kings": [
            "ABT", "ABBV", "ADM", "AFL", "APD", "AWR", "BDX", "BKH", "CAH", "CBU",
            "CL", "CINF", "CTAS", "CWT", "DOV", "ED", "EMR", "FRT", "GD", "GPC",
            "HRL", "ITW", "JNJ", "KMB", "KO", "LANC", "LEG", "LOW", "MCD", "MMM",
            "MKC", "NDSN", "NFG", "NWN", "PEP", "PG", "PH", "PPG", "SEIC", "SJW",
            "SWK", "SYY", "TGT", "TR", "UVV", "VFC", "WAB",
        ],
        "growth_stocks": [
            "NVDA", "AMD", "AVGO", "TSLA", "META", "NFLX", "AMZN", "CRM", "NOW", "SNOW",
            "PANW", "CRWD", "DDOG", "NET", "SHOP", "SQ", "MELI", "SE", "UBER", "ABNB",
            "COIN", "PLTR", "ENPH", "SEDG", "RIVN", "LCID", "SOFI", "ARM", "SMCI", "MSTR",
        ],
    }
    return jsonify(presets=presets)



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
