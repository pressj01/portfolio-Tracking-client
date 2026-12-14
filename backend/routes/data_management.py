"""Data Management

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


# ── Data Management ───────────────────────────────────────────────────────────

@_route("/api/security-research/risk/<ticker>", methods=["GET"])
def security_research_risk(ticker):
    """Just the beta/alpha bundle for one ticker over one window.

    The full research payload scrapes issuer sites and Yahoo profile data, none
    of which changes when the user only moves the period buttons — so the window
    control calls this instead of re-running all of it.
    """
    symbol = (ticker or "").strip().upper()
    if not symbol:
        return jsonify({"error": "ticker is required"}), 400
    period = (request.args.get("period") or _app.RESEARCH_RISK_DEFAULT_PERIOD).strip().lower()
    return jsonify(_app._research_risk_profile(_app._yahoo_symbol_for_ticker(symbol), period))


@_route("/api/security-research/<kind>/<ticker>/average-return", methods=["GET"])
def security_research_average_return(kind, ticker):
    """Return multi-period total-return comparisons for the research page."""
    import warnings
    warnings.filterwarnings("ignore")

    kind = (kind or "").strip().lower()
    ticker = (ticker or "").strip().upper()
    benchmark = (request.args.get("benchmark", "SPY") or "SPY").strip().upper()

    if kind not in {"etf", "stock"}:
        return jsonify({"error": "kind must be etf or stock"}), 400
    if not ticker:
        return jsonify({"error": "ticker is required"}), 400
    if not benchmark:
        benchmark = "SPY"

    force_refresh = request.args.get("refresh", "0") not in ("", "0")
    primary_series, primary_name = _app._research_adjusted_close_series(ticker, force_refresh=force_refresh)
    benchmark_series, benchmark_name = _app._research_adjusted_close_series(benchmark, force_refresh=force_refresh)

    if primary_series is None or primary_series.empty:
        return jsonify({"error": f"No return data for {ticker}"}), 404

    rows = _app._research_period_return_rows(primary_series, benchmark_series)
    yield_info = _app._research_approx_yield(ticker)
    summary = _app._research_return_summary(ticker, benchmark, rows, yield_info)

    return jsonify({
        "kind": kind,
        "ticker": ticker,
        "ticker_name": primary_name,
        "benchmark": benchmark,
        "benchmark_name": benchmark_name,
        "periods": rows,
        "series": [
            {"name": ticker, "values": [row["ticker_return"] for row in rows], "color": "#4d8dff"},
            {"name": benchmark, "values": [row["benchmark_return"] for row in rows], "color": "#ff8c42"},
        ],
        "summary": summary,
        "note": "Returns are total returns based on split/dividend-adjusted prices and are shown from each period's start date.",
    })


@_route("/api/security-research/<kind>/average-returns", methods=["GET"])
def security_research_average_returns(kind):
    """Return multi-period adjusted returns for multiple research symbols."""
    import warnings
    warnings.filterwarnings("ignore")

    kind = (kind or "").strip().lower()
    symbols = []
    for raw in (request.args.get("tickers", "") or "").split(","):
        symbol = raw.strip().upper()
        if symbol and symbol not in symbols:
            symbols.append(symbol)

    if kind not in {"etf", "stock"}:
        return jsonify({"error": "kind must be etf or stock"}), 400
    if not symbols:
        return jsonify({"error": "tickers are required"}), 400

    force_refresh = request.args.get("refresh", "0") not in ("", "0")
    series_by_symbol = {}
    names = {}
    errors = {}
    for symbol in symbols:
        series, name = _app._research_adjusted_close_series(symbol, force_refresh=force_refresh)
        if series is None or series.empty:
            errors[symbol] = f"No return data for {symbol}"
            continue
        series_by_symbol[symbol] = series
        names[symbol] = name

    rows = _app._research_multi_period_return_rows(
        series_by_symbol,
        common_window=False,
        include_inception=(kind == "etf"),
        include_stock_long_windows=(kind == "stock"),
        annualize_long_windows=True,
    )
    summary = _app._research_multi_return_summary(symbols, rows)

    # ETF comparer: make the "Inception" comparison fair. Each fund's own
    # inception spans a different length (e.g. QQQ since 1999 vs a 2024 income
    # fund), so expose (a) per-fund inception spans for bar labelling and
    # (b) a "Common History" period measured over the identical window shared
    # by every fund (starting at the latest inception), annualized when ≥1yr.
    inception_meta = {}
    common_history = None
    if kind == "etf":
        valid = {s: ser for s, ser in series_by_symbol.items() if ser is not None and not ser.empty}
        for s, ser in valid.items():
            start = ser.index.min()
            inception_meta[s] = {
                "date": start.strftime("%Y-%m-%d"),
                "years": round((ser.index.max() - start).days / 365.25, 1),
            }
        if len(valid) >= 2:
            common_start = max(ser.index.min() for ser in valid.values())
            common_end = min(ser.index.max() for ser in valid.values())
            span_days = (common_end - common_start).days
            if span_days > 5:
                annualized = span_days >= 365
                common_returns = {
                    s: _app._research_window_return(ser.loc[ser.index <= common_end], common_start, annualize=annualized)
                    for s, ser in valid.items()
                }
                rows.append({"label": "Common History", "returns": common_returns})
                common_history = {
                    "start": common_start.strftime("%Y-%m-%d"),
                    "end": common_end.strftime("%Y-%m-%d"),
                    "years": round(span_days / 365.25, 1),
                    "annualized": annualized,
                }

    return jsonify({
        "kind": kind,
        "symbols": [symbol for symbol in symbols if symbol in series_by_symbol],
        "names": names,
        "periods": rows,
        "series": [
            {"name": symbol, "values": [row["returns"].get(symbol) for row in rows]}
            for symbol in symbols
            if symbol in series_by_symbol
        ],
        "summary": summary,
        "errors": errors,
        "inception_meta": inception_meta,
        "common_history": common_history,
        "note": "Returns are based on split/dividend-adjusted prices. 1 Month and YTD are cumulative; longer windows are annualized average returns.",
    })


@_route("/api/data/clear-all", methods=["POST"])
def clear_all_data():
    """Empty the current profile the same way Portfolios → Clear does."""
    blocked = _app._reject_aggregate_single_profile_write("Clearing portfolio data")
    if blocked:
        return blocked
    profile_id = _app.get_profile_id()
    # Snapshot the database before a destructive operation so the user can roll back.
    _app._create_import_backup(profile_id)
    conn = _app.get_connection()
    try:
        counts = _app._profile_reset_counts(conn, profile_id, "clear")
        _app._clear_profile_data(conn, profile_id)
        conn.commit()
    finally:
        conn.close()
    return jsonify({"message": "All data cleared for the current portfolio", "deleted": counts})


@_route("/api/data/stats", methods=["GET"])
def data_stats():
    """Return row counts for key tables."""
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    holdings = conn.execute(
        f"SELECT COUNT(DISTINCT ticker) as c FROM all_account_info WHERE profile_id IN ({placeholders})", pids
    ).fetchone()["c"]
    dividends = conn.execute(
        f"""SELECT COUNT(*) as c FROM all_account_info
             WHERE profile_id IN ({placeholders})
               AND COALESCE(quantity, 0) > 1e-9""",
        pids,
    ).fetchone()["c"]
    income = conn.execute(
        f"SELECT COUNT(*) as c FROM income_tracking WHERE profile_id IN ({placeholders})", pids
    ).fetchone()["c"]
    transactions = conn.execute(
        f"SELECT COUNT(*) as c FROM transactions WHERE profile_id IN ({placeholders})", pids
    ).fetchone()["c"]
    conn.close()
    return jsonify({
        "holdings": holdings,
        "active_holdings": dividends,
        "dividends": dividends,
        "income_tracking": income,
        "transactions": transactions,
    })


def _nav_benchmark_candidates(ticker, override="", name="", category=""):
    """Benchmarks to try in order: the typed pick, the mapped default, then SPY."""
    candidates = []
    for cand in (
        str(override or "").strip().upper(),
        _app._nav_benchmark_for_ticker(ticker, name, category),
        "SPY",
    ):
        if cand and cand not in candidates:
            candidates.append(cand)
    return candidates


def _nav_resolve_benchmark(
    ticker, override, fetch_part, name="", category="", anchor_series=None
):
    """First candidate benchmark that actually has history, and what it replaced.

    A mistyped benchmark used to abandon the whole back-test, including the raw
    NAV numbers that never needed a benchmark. Fall back to the mapped default
    instead and say so. Returns ``(label, series, note)``; ``series`` is None
    only when every candidate — SPY included — came back empty, which points at
    the price feed rather than the symbol, and ``note`` is then the full error.
    """
    candidates = _nav_benchmark_candidates(ticker, override, name, category)
    typed = bool(str(override or "").strip())
    first_label, first_reason = candidates[0], None
    for index, label in enumerate(candidates):
        series, reason = _app._nav_compose_benchmark(
            label, fetch_part, anchor_series=anchor_series
        )
        if series is not None:
            if index == 0:
                return label, series, None
            source = "you entered" if typed else "mapped for this fund"
            note = (
                f"Used {label} — the benchmark {source} ({first_label}) {first_reason}."
            )
            return label, series, note
        if first_reason is None:
            first_reason = reason
    if len(candidates) == 1:
        failure = f"No usable benchmark history: {first_label} {first_reason}."
    else:
        failure = (
            f"No usable benchmark history: {first_label} {first_reason}, and the "
            f"fallback{'s' if len(candidates) > 2 else ''} "
            f"({', '.join(candidates[1:])}) came back empty too."
        )
    return None, None, (
        f"{failure} That points at a price-data outage rather than a bad symbol — "
        "try again shortly."
    )


def _nav_split_adjust_close_and_divs(close, dividends=None, splits=None):
    """Restate Close and Dividends in current-share units.

    Yahoo normally restates historical Close and Dividends for splits even when
    ``auto_adjust=False``. Some histories do not arrive restated, though. Detect
    an actual split-sized discontinuity before changing older observations so a
    reverse split is never applied twice. Adj Close is not used because it also
    rolls distributions into price.
    """
    close = pd.to_numeric(pd.Series(close), errors="coerce")
    close = close[close.notna() & (close > 0)]
    if close.empty:
        empty = pd.Series(dtype=float)
        return empty, empty
    idx = close.index
    if dividends is None:
        dividends = pd.Series(0.0, index=idx)
    else:
        dividends = pd.to_numeric(pd.Series(dividends).reindex(idx), errors="coerce").fillna(0.0)
    if splits is None:
        splits = pd.Series(0.0, index=idx)
    else:
        splits = pd.to_numeric(pd.Series(splits).reindex(idx), errors="coerce").fillna(0.0)
        splits = splits.where(splits > 0, 0.0)
    adjustment = pd.Series(1.0, index=idx, dtype=float)
    for split_date, ratio in splits[splits > 0].items():
        ratio = float(ratio)
        if ratio <= 0 or math.isclose(ratio, 1.0, rel_tol=1e-9, abs_tol=1e-12):
            continue
        before = close[close.index < split_date]
        on_or_after = close[close.index >= split_date]
        if before.empty or on_or_after.empty:
            continue

        observed_jump = float(on_or_after.iloc[0]) / float(before.iloc[-1])
        expected_unadjusted_jump = 1.0 / ratio
        if observed_jump <= 0 or expected_unadjusted_jump <= 0:
            continue

        # If the observed price transition is closer to the split-sized jump
        # than to a continuous series, Yahoo did not restate the older data.
        # Convert those older prices/dividends to current-share units. When the
        # series is already continuous (the normal Yahoo response), leave it
        # untouched to avoid ULTY-style false gains after a reverse split.
        distance_to_split_jump = abs(math.log(observed_jump / expected_unadjusted_jump))
        distance_to_continuous = abs(math.log(observed_jump))
        if distance_to_split_jump < distance_to_continuous:
            adjustment.loc[adjustment.index < split_date] *= expected_unadjusted_jump

    return close * adjustment, dividends * adjustment


def _nav_repair_reverse_split_prices(close, adj_close, dividends):
    """If split events never arrived, Adj Close is the last way to un-explode a penny name."""
    close = pd.Series(close).dropna()
    if close.empty:
        return close, dividends
    first = float(close.iloc[0])
    last = float(close.iloc[-1])
    if first <= 0 or last <= 0:
        return close, dividends
    ratio = first / last
    if ratio < 50 or last >= 5:
        return close, dividends
    if adj_close is None:
        return close, dividends
    adj = pd.to_numeric(pd.Series(adj_close).reindex(close.index), errors="coerce").dropna()
    if len(adj) < 2:
        return close, dividends
    adj_first = float(adj.iloc[0])
    adj_last = float(adj.iloc[-1])
    if adj_last <= 0:
        return close, dividends
    adj_ratio = adj_first / adj_last
    if adj_ratio >= ratio / 5:
        return close, dividends
    scale = (adj / close.replace(0, pd.NA)).fillna(1.0)
    divs = pd.Series(dividends).reindex(close.index).fillna(0.0) * scale
    return adj, divs


def _nav_pick_frame_column(raw, sym, field):
    if raw is None or getattr(raw, "empty", True):
        return None
    cols = raw.columns
    if isinstance(cols, pd.MultiIndex):
        for key in ((sym, field), (field, sym)):
            try:
                if key in cols:
                    series = raw[key]
                    if isinstance(series, pd.DataFrame):
                        series = series.iloc[:, 0]
                    return series
            except Exception:
                continue
        try:
            if sym in cols.get_level_values(0) and field in raw[sym].columns:
                return raw[sym][field]
        except Exception:
            pass
        try:
            if field in cols.get_level_values(0) and sym in raw[field].columns:
                return raw[field][sym]
        except Exception:
            pass
        return None
    if field in cols:
        return raw[field]
    return None


def _nav_ohlc_from_frame(raw, sym):
    close = _nav_pick_frame_column(raw, sym, "Close")
    if close is None:
        close = _nav_pick_frame_column(raw, sym, "Adj Close")
    if close is None:
        return None, None
    divs = _nav_pick_frame_column(raw, sym, "Dividends")
    splits = _nav_pick_frame_column(raw, sym, "Stock Splits")
    adj = _nav_pick_frame_column(raw, sym, "Adj Close")
    close, divs = _nav_split_adjust_close_and_divs(close, divs, splits)
    close, divs = _nav_repair_reverse_split_prices(close, adj, divs)
    close = close.dropna()
    if close.empty:
        return None, None
    return close, pd.Series(divs).reindex(close.index).fillna(0.0)


def _nav_ohlc_from_yahoo_ticker(sym, start_date, fetch_end):
    """Single-name fallback when a batch download silently drops a ticker."""
    import yfinance as yf

    hist = pd.DataFrame()
    try:
        hist = _app._yf_ticker(sym).history(
            start=start_date, end=fetch_end, interval="1d", auto_adjust=False, actions=True,
        )
    except Exception:
        hist = pd.DataFrame()
    if hist is None or hist.empty:
        try:
            hist = _app._yf_ticker(sym).history(period="max", interval="1d", auto_adjust=False, actions=True)
        except Exception:
            return None, None
    if hist is None or hist.empty:
        return None, None
    try:
        start = pd.Timestamp(start_date)
        end = pd.Timestamp(fetch_end)
        idx = pd.to_datetime(hist.index)
        try:
            start = start.tz_localize(idx.tz) if idx.tz is not None else start
            end = end.tz_localize(idx.tz) if idx.tz is not None else end
        except Exception:
            pass
        hist = hist.loc[(idx >= start) & (idx <= end)] if len(hist) else hist
    except Exception:
        pass
    return _nav_ohlc_from_frame(hist, sym)


def _nav_resolve_ohlc(raw, sym, start_date, fetch_end):
    close, divs = _nav_ohlc_from_frame(raw, sym)
    if close is not None and not close.empty:
        return close, divs
    return _nav_ohlc_from_yahoo_ticker(sym, start_date, fetch_end)


def _nav_date_indexed_series(series):
    try:
        s = series.dropna()
        if s.empty:
            return s
        idx = pd.to_datetime(s.index)
        try:
            idx = idx.tz_convert(None)
        except Exception:
            try:
                idx = idx.tz_localize(None)
            except Exception:
                pass
        s = s.copy()
        s.index = idx.normalize()
        return s.groupby(level=0).last()
    except Exception:
        return series


def _nav_monthly_frame(close, divs, benchmark_close):
    """Align fund, distribution, and benchmark data by calendar month.

    Yahoo timestamps crypto in UTC and US-listed funds in America/New_York.
    Resampling those timezone-aware series before normalizing creates distinct
    month-end timestamps (00:00 UTC versus 04:00/05:00 UTC), which silently
    drops every benchmark value when the series are merged. Normalize to
    timezone-free trading dates first so each calendar month has one key.
    """
    fund = _nav_date_indexed_series(close)
    benchmark = _nav_date_indexed_series(benchmark_close)
    if fund is None or benchmark is None or fund.empty or benchmark.empty:
        return pd.DataFrame()

    monthly_close = fund.resample("ME").last()
    monthly_benchmark = benchmark.resample("ME").last()
    if divs is None:
        monthly_divs = pd.Series(0.0, index=monthly_close.index)
    else:
        clean_divs = _nav_date_indexed_series(divs)
        monthly_divs = (
            clean_divs.resample("ME").sum()
            if clean_divs is not None and not clean_divs.empty
            else pd.Series(0.0, index=monthly_close.index)
        )

    frame = pd.DataFrame({
        "price": monthly_close,
        "div": monthly_divs,
        "benchmark_price": monthly_benchmark,
    }).dropna(subset=["price"])
    frame["div"] = frame["div"].fillna(0.0)
    frame["benchmark_price"] = frame["benchmark_price"].ffill()
    # Never manufacture a benchmark from the fund itself. If the benchmark
    # does not overlap, the caller must surface an unavailable/error state.
    return frame.dropna(subset=["benchmark_price"])


def _nav_signal_from_adjusted_ratio(ratio, price_change_pct=None, deficit_pct=None, **bands):
    erosion = _app._nav_erosion_from_adjusted_ratio(
        ratio, price_change_pct, deficit_pct, **bands
    )
    if erosion == "Low":
        return "BUY"
    if erosion == "High":
        return "SELL"
    if erosion == "Medium":
        return "NEUTRAL"
    return None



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
