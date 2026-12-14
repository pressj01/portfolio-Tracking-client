"""ETF Evaluate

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


# ── ETF Evaluate ────────────────────────────────────────────────────────────────

def _strip_tz_index(series):
    """Return the series with a tz-naive DatetimeIndex so histories fetched via
    different yfinance code paths (batch download vs Ticker.history) compare."""
    try:
        if getattr(series.index, "tz", None) is not None:
            series = series.copy()
            series.index = series.index.tz_localize(None)
    except Exception:
        pass
    return series


def _annualized_return_pct(series):
    """Annualized return (%) over a price series, or None if under 6 months."""
    try:
        years = (series.index[-1] - series.index[0]).days / 365.25
        if years < 0.5 or series.iloc[0] <= 0:
            return None, None
        return round(((series.iloc[-1] / series.iloc[0]) ** (1 / years) - 1) * 100, 8), years
    except Exception:
        return None, None


def _has_price_discontinuity(series, threshold=0.40):
    """True if the series contains a PERSISTENT single-session level shift
    beyond ±threshold (default 40%) — the fingerprint of an unadjusted split /
    reverse-split that corrupts every endpoint-to-endpoint CAGR. NUSI is the
    motivating case: it reverse-split 1-for-2 and became QQQH on 2025-02-21,
    and yfinance's dead NUSI series shows a ~+100% one-day jump that inflated
    its total CAGR to ~30%/yr.

    A one-day bad tick that immediately reverts (QQQH itself has a transient
    -50% print in Jun 2024) is NOT flagged: the level before and after the
    jump is unchanged, so first-to-last CAGRs are unaffected.
    """
    try:
        rets = series.pct_change().dropna()
        big = rets[rets.abs() > threshold]
        if not len(big):
            return False
        for ts in big.index:
            pos = series.index.get_loc(ts)
            before = series.iloc[max(0, pos - 6):pos]
            after = series.iloc[pos:pos + 6]
            if not len(before) or not len(after):
                continue
            level_shift = float(after.median()) / float(before.median())
            if abs(level_shift - 1.0) > threshold:
                return True
        return False
    except Exception:
        return False


# Metric keys _etf_peer_history_metrics can produce for a peer, used when
# copying enrichment results onto peer dicts.
_ETF_HISTORY_METRIC_KEYS = (
    "price_cagr", "total_cagr", "history_years",
    "matched_years", "matched_price_cagr", "matched_total_cagr",
    "ref_matched_price_cagr", "ref_matched_total_cagr",
)


def _etf_peer_history_metrics(tickers, ref_close=None, ref_adj=None):
    """Batch-download full price history for peer tickers and compute, per ticker:
    price_cagr (annualized price-only return — the NAV-erosion signal),
    total_cagr (annualized dividend-reinvested return), history_years,
    ttm_yield (trailing-12-month distributions / latest price), and last_price.

    When ref_close / ref_adj (the evaluated fund's own price history) are
    supplied, also computes matched-window metrics over the pair's overlapping
    history — both funds' CAGRs measured from the later of the two first trade
    dates. Full-history CAGRs are not comparable across launch dates (a fund
    that listed at a market bottom shows a flattering number), so alternative
    ranking prefers these matched values.

    Uses one batched (chunked) download so enriching dozens of peers stays fast.
    Best-effort: tickers with insufficient data are simply omitted.
    """
    out = {}
    tickers = [t for t in tickers if t]
    if not tickers:
        return out
    if ref_close is not None:
        ref_close = _strip_tz_index(ref_close)
        if len(ref_close) < 2:
            ref_close = None
    if ref_adj is not None:
        ref_adj = _strip_tz_index(ref_adj)
        if len(ref_adj) < 2:
            ref_adj = None
    try:
        df = _app._chunked_yf_download(
            tickers, chunk_size=25, period="max",
            auto_adjust=False, actions=True, group_by="ticker",
        )
    except Exception:
        return out
    if df is None or df.empty:
        return out

    have_multi = isinstance(df.columns, pd.MultiIndex)
    lvl0 = set(df.columns.get_level_values(0)) if have_multi else set()
    for t in tickers:
        try:
            if have_multi:
                if t not in lvl0:
                    continue
                sub = df[t]
            else:
                sub = df
            if "Close" not in sub:
                continue
            close = _strip_tz_index(sub["Close"].dropna())
            if len(close) < 30 or close.iloc[0] <= 0:
                continue
            # Drop funds whose price history has a split/rename artifact — their
            # CAGRs are meaningless and would rank spuriously high (see NUSI).
            if _has_price_discontinuity(close):
                continue
            years = (close.index[-1] - close.index[0]).days / 365.25
            if years < 0.5:
                continue
            price_cagr = round(((close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1) * 100, 8)
            total_cagr = None
            adj = None
            if "Adj Close" in sub:
                adj = _strip_tz_index(sub["Adj Close"].dropna())
                if len(adj) >= 2 and adj.iloc[0] > 0:
                    total_cagr = round(((adj.iloc[-1] / adj.iloc[0]) ** (1 / years) - 1) * 100, 8)
            last_price = float(close.iloc[-1])
            ttm_yield = None
            if "Dividends" in sub:
                divs = sub["Dividends"].dropna()
                if len(divs):
                    cutoff = close.index[-1] - pd.Timedelta(days=365)
                    ttm = float(divs[divs.index >= cutoff].sum())
                    if last_price > 0 and ttm > 0:
                        ttm_yield = round(ttm / last_price * 100, 4)
            entry = {
                "price_cagr": price_cagr,
                "total_cagr": total_cagr,
                "history_years": round(years, 2),
                "ttm_yield": ttm_yield,
                "last_price": round(last_price, 4),
            }
            if ref_close is not None:
                start = max(close.index[0], ref_close.index[0])
                peer_win = close[close.index >= start]
                ref_win = ref_close[ref_close.index >= start]
                if len(peer_win) >= 2 and len(ref_win) >= 2:
                    m_price, m_years = _annualized_return_pct(peer_win)
                    r_price, _ = _annualized_return_pct(ref_win)
                    if m_price is not None and r_price is not None:
                        entry["matched_years"] = round(m_years, 2)
                        entry["matched_price_cagr"] = m_price
                        entry["ref_matched_price_cagr"] = r_price
                        if ref_adj is not None and adj is not None and len(adj) >= 2:
                            peer_adj_win = adj[adj.index >= start]
                            ref_adj_win = ref_adj[ref_adj.index >= start]
                            if len(peer_adj_win) >= 2 and len(ref_adj_win) >= 2:
                                m_total, _ = _annualized_return_pct(peer_adj_win)
                                r_total, _ = _annualized_return_pct(ref_adj_win)
                                if m_total is not None and r_total is not None:
                                    entry["matched_total_cagr"] = m_total
                                    entry["ref_matched_total_cagr"] = r_total
            out[t] = entry
        except Exception:
            continue
    return out


@_route("/api/etf-type-overrides", methods=["GET"])
def get_etf_type_overrides():
    conn = _app.get_connection()
    rows = conn.execute("SELECT ticker, fund_kind, note FROM etf_type_overrides ORDER BY ticker").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@_route("/api/etf-type-overrides/<ticker>", methods=["POST"])
def set_etf_type_override(ticker):
    ticker = ticker.upper().strip()
    data = request.get_json(force=True)
    fund_kind = data.get("fund_kind", "option_income")
    note = data.get("note", "")
    if fund_kind not in ("option_income", "etf", "cef"):
        return jsonify({"error": "Invalid fund_kind"}), 400
    conn = _app.get_connection()
    conn.execute(
        "INSERT INTO etf_type_overrides (ticker, fund_kind, note) VALUES (?,?,?) "
        "ON CONFLICT(ticker) DO UPDATE SET fund_kind=excluded.fund_kind, note=excluded.note",
        (ticker, fund_kind, note),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "ticker": ticker, "fund_kind": fund_kind})


@_route("/api/etf-type-overrides/<ticker>", methods=["DELETE"])
def delete_etf_type_override(ticker):
    ticker = ticker.upper().strip()
    conn = _app.get_connection()
    conn.execute("DELETE FROM etf_type_overrides WHERE ticker=?", (ticker,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@_route("/api/etf-evaluate/<ticker>")
def etf_evaluate(ticker):
    """Fetch yfinance data for an ETF and return it alongside category peers from the scanner cache."""
    import yfinance as yf

    ticker = ticker.strip().upper()
    if not ticker:
        return jsonify(error="Ticker is required."), 400

    official_profile = None
    if _app._is_neos_fund(ticker) or _app._is_tappalpha_fund(ticker) or _app._is_quantify_fund(ticker):
        try:
            if _app._is_neos_fund(ticker):
                official_profile = _app._fetch_neos_etf_profile(ticker)
            elif _app._is_tappalpha_fund(ticker):
                official_profile = _app._fetch_tappalpha_etf_profile(ticker)
            else:
                official_profile = _app._fetch_quantify_etf_profile(ticker)
        except Exception:
            official_profile = None

    info_error = None
    try:
        info = _app._cached_yf_info(_app._yf_ticker(ticker), ticker) or {}
        if not info:
            info_error = RuntimeError("market data is temporarily unavailable")
    except Exception as exc:
        info = {}
        info_error = exc

    # Supported issuer sites publish the facts needed by the checklist. Treat
    # those values as authoritative and let Yahoo fill live market fields only.
    if official_profile:
        info = dict(info)
        info["quoteType"] = "ETF"
        info["shortName"] = official_profile.get("name") or info.get("shortName") or ticker
        info["longBusinessSummary"] = official_profile.get("description") or info.get("longBusinessSummary")
        info["fundFamily"] = official_profile.get("issuer") or info.get("fundFamily")
        info["category"] = official_profile.get("category") or info.get("category")
        if official_profile.get("total_assets") is not None:
            info["totalAssets"] = official_profile["total_assets"]
        if official_profile.get("expense_ratio_pct") is not None:
            info["netExpenseRatio"] = official_profile["expense_ratio_pct"]
        if official_profile.get("estimated_yield_pct") is not None:
            info["yield"] = float(official_profile["estimated_yield_pct"]) / 100.0
        if official_profile.get("nav_price") is not None:
            info["navPrice"] = official_profile["nav_price"]
        if official_profile.get("price") is not None:
            info["regularMarketPrice"] = official_profile["price"]
        if official_profile.get("inception_date"):
            try:
                info["fundInceptionDate"] = pd.Timestamp(official_profile["inception_date"]).timestamp()
            except Exception:
                pass

    if not info and info_error is not None:
        return jsonify(error=f"yfinance lookup failed for {ticker}: {info_error}"), 502

    if not info.get("shortName") and not info.get("longName"):
        return jsonify(error=f"Ticker {ticker} not found in yfinance."), 404

    def _safe_pct_from(source, key):
        v = source.get(key)
        if v is None:
            return None
        try:
            return round(float(v) * 100, 8)
        except (TypeError, ValueError):
            return None

    def _safe_pct(key):
        return _safe_pct_from(info, key)

    def _safe_raw_pct(source, *keys):
        for key in keys:
            v = source.get(key)
            if v is None:
                continue
            try:
                return round(float(v), 4)
            except (TypeError, ValueError):
                continue
        return None

    def _live_peer_from_yfinance(peer_ticker):
        import time as _time
        _time.sleep(0.4)
        try:
            peer_info = _app._yf_ticker(peer_ticker).info or {}
        except Exception:
            return None
        name = peer_info.get("shortName") or peer_info.get("longName", "")
        if not name:
            return None
        peer_cat = peer_info.get("category", "")
        peer_category, peer_strategy, peer_cap_size = _app._classify_etf(peer_cat, peer_ticker)
        return {
            "ticker": peer_ticker,
            "name": name,
            "category": peer_cat,
            "price": peer_info.get("regularMarketPrice") or peer_info.get("previousClose"),
            "nav": peer_info.get("navPrice"),
            "yield_pct": _safe_pct_from(peer_info, "yield"),
            "dividend_yield": _safe_raw_pct(peer_info, "dividendYield"),
            "expense_ratio": _safe_raw_pct(peer_info, "netExpenseRatio", "annualReportExpenseRatio"),
            "aum": peer_info.get("totalAssets"),
            "avg_volume": peer_info.get("averageVolume") or peer_info.get("averageDailyVolume10Day"),
            "etf_strategy": peer_strategy,
            "etf_category": peer_category,
            "etf_cap_size": peer_cap_size,
            "three_year_return": _safe_pct_from(peer_info, "threeYearAverageReturn"),
            "five_year_return": _safe_pct_from(peer_info, "fiveYearAverageReturn"),
            "ytd_return": _safe_raw_pct(peer_info, "ytdReturn"),
            "beta_3y": peer_info.get("beta3Year"),
            "fund_family": peer_info.get("fundFamily", ""),
            "is_single_stock": peer_ticker in _app._get_single_stock_etfs(),
        }

    etf_cat = info.get("category", "")
    etf_category, etf_strategy, etf_cap_size = _app._classify_etf(etf_cat, ticker)

    try:
        _ov_conn = _app.get_connection()
        _ov_row = _ov_conn.execute(
            "SELECT fund_kind FROM etf_type_overrides WHERE ticker=?", (ticker,)
        ).fetchone()
        _ov_conn.close()
        _override_kind = _ov_row["fund_kind"] if _ov_row else None
    except Exception:
        _override_kind = None

    is_option_income = (
        _override_kind == "option_income"
        or (
            _override_kind is None
            and (
                etf_strategy == "Options Income"
                or ticker in _app._option_income_tickers()
                or _app._has_option_income_text(info)
            )
        )
    )

    inception_ts = info.get("fundInceptionDate")
    inception_date = None
    if inception_ts:
        try:
            from datetime import datetime
            inception_date = datetime.utcfromtimestamp(int(inception_ts)).strftime("%Y-%m-%d")
        except Exception:
            pass

    # ── NAV erosion / CAGR signals from full price history ───────────────────
    # Annualized price-only return (CAGR) is the real NAV-erosion signal: a fund
    # paying a high distribution while its share price chronically declines is
    # funding the payout from capital. Annualized total return (dividends
    # reinvested) is used as a performance/sustainability fallback for funds too
    # new to have a 3Y/5Y average return from yfinance.
    price_cagr = None
    total_cagr = None
    history_years = None
    risk_ratios = None
    fund_close = None
    fund_adj = None
    price_history_suspect = False
    try:
        hist = _app._yf_ticker(ticker).history(period="max", auto_adjust=False)
        if hist is not None and not hist.empty and len(hist) >= 30:
            close = hist["Close"].dropna()
            # A split/rename artifact (e.g. the dead NUSI series) makes every
            # CAGR meaningless — flag it and skip the price-derived signals
            # rather than reporting a fabricated return.
            price_history_suspect = _has_price_discontinuity(close)
            years = (close.index[-1] - close.index[0]).days / 365.25
            if not price_history_suspect and years >= 0.5 and len(close) >= 2 and close.iloc[0] > 0:
                history_years = round(years, 2)
                price_cagr = round(((close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1) * 100, 8)
                fund_close = close
                adj = hist["Adj Close"].dropna() if "Adj Close" in hist.columns else None
                if adj is not None and len(adj) >= 2 and adj.iloc[0] > 0:
                    total_cagr = round(((adj.iloc[-1] / adj.iloc[0]) ** (1 / years) - 1) * 100, 8)
                    fund_adj = adj
                # Risk-adjusted ratios on the total-return (dividend-adjusted)
                # series so high-distribution funds aren't double-penalized for
                # the NAV erosion the NAV criterion already measures. Same shape
                # the scan endpoints return, so the bundled criterion in the JS
                # grader lights up on the single-ticker deep dive too.
                from grading import ticker_score
                ratio_close = adj if (adj is not None and len(adj) >= 30) else close
                ratio_ret = ratio_close.pct_change().dropna()
                score, sharpe, sortino, calmar, omega, mdd, _dc, ulcer = ticker_score(
                    ratio_close, ratio_ret, grading_settings=_app._request_grading_settings(),
                )
                sufficient = len(ratio_close) >= 250
                risk_ratios = {
                    "composite": round(score, 1) if (sufficient and score) else None,
                    "sharpe": sharpe, "sortino": sortino, "calmar": calmar,
                    "omega": omega, "ulcer_index": ulcer,
                    "max_drawdown": round(mdd * 100, 2) if mdd is not None else None,
                    "history_years": round(years, 2), "sufficient": sufficient,
                }
    except Exception:
        pass

    history_price = None
    if fund_close is not None and not fund_close.empty:
        try:
            history_price = round(float(fund_close.iloc[-1]), 4)
        except (TypeError, ValueError):
            history_price = None

    fund = {
        "ticker": ticker,
        "name": info.get("shortName") or info.get("longName", ""),
        "category": etf_cat,
        "etf_category": etf_category,
        "etf_strategy": etf_strategy,
        "etf_cap_size": etf_cap_size,
        "fund_family": info.get("fundFamily", ""),
        "price": info.get("regularMarketPrice") or info.get("previousClose") or history_price,
        "nav": info.get("navPrice"),
        "yield_pct": _safe_pct("yield"),
        "dividend_yield": round(float(info["dividendYield"]), 8) if info.get("dividendYield") is not None else None,
        "expense_ratio": round(float(info["netExpenseRatio"]), 4) if info.get("netExpenseRatio") is not None else (round(float(info["annualReportExpenseRatio"]), 4) if info.get("annualReportExpenseRatio") is not None else None),
        "three_year_return": _safe_pct("threeYearAverageReturn"),
        "five_year_return": _safe_pct("fiveYearAverageReturn"),
        "ytd_return": round(float(info["ytdReturn"]), 4) if info.get("ytdReturn") else None,
        "beta_3y": info.get("beta3Year"),
        "aum": info.get("totalAssets"),
        "avg_volume": info.get("averageVolume") or info.get("averageDailyVolume10Day"),
        "inception_date": inception_date,
        "is_option_income": is_option_income,
        "week52_high": info.get("fiftyTwoWeekHigh"),
        "week52_low": info.get("fiftyTwoWeekLow"),
        "price_cagr": price_cagr,
        "total_cagr": total_cagr,
        "history_years": history_years,
        "risk_ratios": risk_ratios,
        "price_history_suspect": price_history_suspect,
        "data_source": official_profile.get("data_source") if official_profile else "Yahoo Finance",
        "source_url": official_profile.get("source_url") if official_profile else None,
    }

    # ── Fetch peers from scanner cache ───────────────────────────────────────
    option_universe_tickers = []
    conn = _app.get_connection()
    if is_option_income:
        peer_tickers = sorted(_app._option_income_tickers() - {ticker})
        option_universe_tickers = peer_tickers
        if peer_tickers:
            placeholders = ",".join("?" for _ in peer_tickers)
            peer_rows = conn.execute(
                f"""
                SELECT * FROM general_scanner_cache
                WHERE ticker != ?
                  AND (
                    etf_strategy = 'Options Income'
                    OR ticker IN ({placeholders})
                  )
                """,
                [ticker] + peer_tickers,
            ).fetchall()
        else:
            peer_rows = conn.execute(
                "SELECT * FROM general_scanner_cache WHERE ticker != ? AND etf_strategy = 'Options Income'",
                (ticker,),
            ).fetchall()
    else:
        if etf_strategy:
            peer_rows = conn.execute(
                "SELECT * FROM general_scanner_cache WHERE etf_strategy = ? AND ticker != ?",
                (etf_strategy, ticker),
            ).fetchall()
        else:
            peer_rows = []
    conn.close()

    # Build base peer dicts from cache. Cap the candidate set to the largest funds
    # by AUM so the live history enrichment below stays bounded and fast — tiny
    # funds are poor alternatives anyway.
    single_stock_set = _app._get_single_stock_etfs()

    def _cache_val(row, key):
        try:
            return row[key] if key in row.keys() else None
        except Exception:
            return None

    base_peers = []
    for row in peer_rows:
        base_peers.append({
            "ticker": row["ticker"],
            "name": row["name"],
            "price": row["price"],
            "dividend_yield": _cache_val(row, "dividend_yield"),
            "expense_ratio": _cache_val(row, "expense_ratio"),
            "aum": _cache_val(row, "aum"),
            "avg_volume": _cache_val(row, "avg_volume"),
            "etf_strategy": _cache_val(row, "etf_strategy"),
            "etf_category": _cache_val(row, "etf_category"),
            "three_year_return": _cache_val(row, "three_year_return"),
            "five_year_return": _cache_val(row, "five_year_return"),
            "ytd_return": _cache_val(row, "ytd_return"),
            "beta_3y": _cache_val(row, "beta_3y"),
            "fund_family": _cache_val(row, "fund_family"),
            "is_single_stock": row["ticker"] in single_stock_set,
        })

    def _option_peer_seed(peer):
        total = peer.get("total_cagr")
        price = peer.get("price_cagr")
        yld = peer.get("yield_pct") or peer.get("dividend_yield")
        aum = peer.get("aum")
        score = 0
        if total is not None:
            score += float(total) * 1.4
        if price is not None:
            score += float(price) * 1.1
            if float(price) < -5:
                score -= 25
        if yld is not None:
            score += min(float(yld), 20) * 0.25
        if aum:
            score += min(math.log10(max(float(aum), 1)) - 6, 6)
        if peer.get("is_single_stock"):
            score -= 30
        return score

    metrics = {}
    if is_option_income:
        discovered = {p["ticker"] for p in base_peers}
        discovery_tickers = sorted((set(option_universe_tickers) | discovered) - {ticker})
        metrics = _etf_peer_history_metrics(discovery_tickers, ref_close=fund_close, ref_adj=fund_adj)

        for p in base_peers:
            m = metrics.get(p["ticker"])
            if not m:
                continue
            for k in _ETF_HISTORY_METRIC_KEYS:
                p[k] = m.get(k)
            if m["last_price"] is not None:
                p["price"] = m["last_price"]
            if m["ttm_yield"] is not None:
                p["yield_pct"] = m["ttm_yield"]
            elif p.get("dividend_yield") is not None:
                p["yield_pct"] = p["dividend_yield"]

        discovered = {p["ticker"] for p in base_peers}
        for peer_ticker, m in metrics.items():
            if peer_ticker in discovered or peer_ticker == ticker:
                continue
            synthetic = {
                "ticker": peer_ticker,
                "name": peer_ticker,
                "price": m.get("last_price"),
                "yield_pct": m.get("ttm_yield"),
                "dividend_yield": m.get("ttm_yield"),
                "expense_ratio": None,
                "aum": None,
                "avg_volume": None,
                "etf_strategy": "Options Income",
                "etf_category": "Derivative Income",
                "three_year_return": None,
                "five_year_return": None,
                "ytd_return": None,
                "beta_3y": None,
                "fund_family": "",
                "is_single_stock": peer_ticker in single_stock_set,
            }
            for k in _ETF_HISTORY_METRIC_KEYS:
                synthetic[k] = m.get(k)
            base_peers.append(synthetic)
            discovered.add(peer_ticker)

        live_info_targets = [
            p["ticker"] for p in sorted(base_peers, key=_option_peer_seed, reverse=True)
            if p["name"] == p["ticker"]
        ][:20]
        if live_info_targets:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = {pool.submit(_live_peer_from_yfinance, t): t for t in live_info_targets}
                live_by_ticker = {}
                for fut in as_completed(futures):
                    live = fut.result()
                    if live:
                        live_by_ticker[live["ticker"]] = live
            for i, p in enumerate(base_peers):
                live = live_by_ticker.get(p["ticker"])
                if live:
                    base_peers[i] = {**p, **live, **{k: p.get(k) for k in ("price_cagr", "total_cagr", "history_years", "yield_pct")}}

    PEER_ENRICH_CAP = 40
    if is_option_income:
        base_peers.sort(key=_option_peer_seed, reverse=True)
        candidates = base_peers
    else:
        base_peers.sort(key=lambda p: (p["aum"] or 0), reverse=True)
        candidates = base_peers[:PEER_ENRICH_CAP]

    # Hybrid enrichment: live-fetch the price-derived metrics that the cache cannot
    # provide (price/total CAGR, trailing yield), keeping cached fundamentals.
    if not is_option_income:
        metrics = _etf_peer_history_metrics(
            [p["ticker"] for p in candidates], ref_close=fund_close, ref_adj=fund_adj
        )
    for p in candidates:
        m = metrics.get(p["ticker"])
        if not m:
            continue
        for k in _ETF_HISTORY_METRIC_KEYS:
            p[k] = m.get(k)
        if m["last_price"] is not None:
            p["price"] = m["last_price"]
        # Trailing-12-month distribution yield is the authoritative income figure;
        # fall back to the (possibly stale) cached yield only when unavailable.
        if m["ttm_yield"] is not None:
            p["yield_pct"] = m["ttm_yield"]
        elif p.get("dividend_yield") is not None:
            p["yield_pct"] = p["dividend_yield"]

    peers = candidates

    return jsonify(
        fund=fund,
        peers=peers,
        strategy=etf_strategy,
        category=etf_cat,
        is_option_income=is_option_income,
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
