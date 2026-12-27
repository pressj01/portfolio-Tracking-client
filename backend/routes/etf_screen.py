"""ETF Screen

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

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── ETF Screen ─────────────────────────────────────────────────────────────────

# Yahoo's retired NUSI history mixes two share-price bases around the fund's
# 1-for-2 reverse split / QQQH symbol change. Its pre-split distributions are
# already restated to the new-share basis, but closes before 2025-02-18 are not;
# the result is a fake +100% return in every comparer trace spanning that date.
# Keep these provider-specific price-basis corrections close to the comparer
# calculation so broker holdings and transaction quantities remain untouched.
_ETF_COMPARER_PRICE_BASIS_ADJUSTMENTS = {
    "NUSI": (("2025-02-18", 2.0),),
}


def _normalize_etf_comparer_price_basis(ticker, close_series):
    """Return ETF closes on one consistent, latest-share price basis.

    Each adjustment is ``(first_date_on_new_basis, multiplier_for_older_rows)``.
    A constant multiplier does not alter price returns inside an older window,
    but it keeps per-share dividends and windows crossing the corporate action
    on the same basis.
    """
    adjustments = _ETF_COMPARER_PRICE_BASIS_ADJUSTMENTS.get(str(ticker or "").upper())
    if not adjustments or close_series is None or close_series.empty:
        return close_series

    normalized = close_series.astype(float).copy()
    index = pd.DatetimeIndex(normalized.index)
    for first_new_basis_date, older_multiplier in adjustments:
        cutoff = pd.Timestamp(first_new_basis_date)
        if index.tz is not None:
            cutoff = cutoff.tz_localize(index.tz)
        older_rows = index < cutoff
        if older_rows.any():
            normalized.iloc[older_rows] *= float(older_multiplier)
    return normalized


def _blend_price_drip(close_series, divs_series, frac, track_cash=True):
    """Simulate reinvestment of dividends.

    frac=0 → price + cash dividends (no reinvestment)
    frac=1 → full DRIP (all dividends reinvested)
    Returns a pandas Series normalised to 100 at start.
    """
    shares = 1.0
    cash_divs = 0.0
    start_price = float(close_series.iloc[0])
    vals = []
    for i in range(len(close_series)):
        price = float(close_series.iloc[i])
        d = float(divs_series.iloc[i]) if i < len(divs_series) else 0.0
        if d > 0 and price > 0:
            reinvest = d * shares * frac
            if track_cash:
                cash_divs += d * shares * (1 - frac)
            shares += reinvest / price
        vals.append((shares * price + cash_divs) / start_price * 100)
    return pd.Series(vals, index=close_series.index)


def _download_has_dividend_actions(df):
    """True when an actions=True download actually honored the request.

    A healthy actions frame always carries a Dividends column (all zeros for
    non-payers). A rate-limited/flaky Yahoo response can silently ignore
    auto_adjust/actions and hand back adjusted closes with no Dividends at
    all — dividend math built on that frame collapses every return trace to
    the same price line, so callers must treat it as a failed download.
    """
    if df is None or getattr(df, "empty", True):
        return False
    cols = df.columns.get_level_values(0) if hasattr(df.columns, "get_level_values") else df.columns
    return "Dividends" in set(cols)


def _series_return(values, default=None):
    if not values:
        return default
    return round(float(values[-1]) - 100, 2)


# 1D and 5D comparer windows chart intraday bars instead of one or five daily
# closes. Keyed by the preset period; the value is the bar size requested.
_ETF_SCREEN_INTRADAY_INTERVALS = {"1d": "5m", "5d": "15m"}
# Trading sessions each intraday window covers, whatever the provider returned.
_ETF_SCREEN_INTRADAY_SESSIONS = {"1d": 1, "5d": 5}
# Intraday prices move all session, so their cached responses expire sooner.
_ETF_SCREEN_INTRADAY_TTL_SEC = 2 * 60
_ETF_SCREEN_EXCHANGE_TZ = "America/New_York"


def _etf_screen_intraday_series(intraday_close, daily_close=None, daily_divs=None, sessions=None, now=None):
    """Intraday closes anchored on the prior session's close, plus dividends.

    A 1D or 5D return is measured from the close held going into the window, so
    the last daily close before the first intraday bar is prepended as the
    100-point baseline (stamped 15:59 of that session, which keeps it beside
    the next open once overnight hours are hidden). Each dividend lands on the
    first bar of its ex-date, where the price drop it explains happens, so the
    total-return traces reinvest it at the right moment. Returns
    ``(closes, dividends)`` on one shared index.

    Providers disagree on two things this has to even out:
    - Timestamps. Yahoo's intraday bars are timezone-aware (New York time);
      the Tiingo facade returns timezone-naive UTC. Naive bars are therefore
      read as UTC — left as they were, they printed UTC clock times as New
      York times and the chart's 09:30-16:00 range breaks hid most of the
      session.
    - Window. Yahoo's period="1d"/"5d" is one/five sessions; Tiingo's is ten
      or fourteen calendar days. ``sessions`` keeps only the last N trading
      dates so both cover the window the button names.
    """
    empty = pd.Series(dtype=float)
    if intraday_close is None or intraday_close.empty:
        return empty, empty
    bars = intraday_close.dropna().astype(float)
    if bars.empty:
        return empty, empty
    bars = bars[~bars.index.duplicated(keep="last")].sort_index()
    index = pd.DatetimeIndex(bars.index)
    if index.tz is None:
        index = index.tz_localize("UTC")
    index = index.tz_convert(_ETF_SCREEN_EXCHANGE_TZ)
    bars.index = index

    # Session trim. The last bar before the kept window is the fallback
    # baseline when the daily download has no close for that session.
    prior_intraday = None
    if sessions:
        days = sorted({ts.date() for ts in index})
        keep = set(days[-int(sessions):])
        kept = [ts.date() in keep for ts in index]
        dropped = bars[[not flag for flag in kept]]
        if not dropped.empty:
            prior_intraday = (dropped.index[-1].date(), float(dropped.iloc[-1]))
        bars = bars[kept]
        index = bars.index
    first_day = index[0].date()

    has_baseline = False
    prior = []
    if daily_close is not None and not daily_close.empty:
        prior = [
            (pd.Timestamp(ts).date(), float(value))
            for ts, value in daily_close.dropna().items()
            if pd.Timestamp(ts).date() < first_day and float(value) > 0
        ]
    if not prior and prior_intraday and prior_intraday[1] > 0:
        prior = [prior_intraday]
    if prior:
        prior_day, prior_close = max(prior, key=lambda item: item[0])
        stamp = pd.Timestamp(datetime.datetime.combine(prior_day, datetime.time(15, 59)))
        stamp = stamp.tz_localize(index.tz)
        bars = pd.concat([pd.Series([prior_close], index=pd.DatetimeIndex([stamp])), bars])
        has_baseline = True

    # End each finished session at its official close. The last bar is at
    # best the last trade before the closing auction (15:55 for 5m bars), and
    # a thinly traded fund's last bar can be much earlier (HCOW's 15:40 bar
    # put its 1D at +0.76% against an official +0.53%). The daily download
    # already carries the official close; once the session is over by the
    # clock (16:00, or 13:00 on an NYSE early-close day) it is added at
    # 15:59 / 12:59, the same stamp as the baseline: the chart hides
    # 16:00-09:30, so a point at the bell itself would not be drawn.
    if daily_close is not None and not daily_close.empty:
        official = {}
        for ts, value in daily_close.dropna().items():
            try:
                value = float(value)
            except (TypeError, ValueError):
                continue
            if value > 0:
                official[pd.Timestamp(ts).date()] = value
        current = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz=index.tz)
        current = current.tz_localize(index.tz) if current.tzinfo is None else current.tz_convert(index.tz)
        session_bars = bars.iloc[1:] if has_baseline else bars
        closes_to_add = []
        for day, day_bars in session_bars.groupby(session_bars.index.date):
            if day not in official or len(day_bars) == 0:
                continue
            last_ts = day_bars.index[-1]
            session_end = pd.Timestamp(datetime.datetime.combine(
                day, datetime.time(_app.nyse_session_close_hour(day), 0),
            )).tz_localize(index.tz)
            close_ts = session_end - pd.Timedelta(minutes=1)
            if current >= session_end and close_ts > last_ts:
                closes_to_add.append((close_ts, official[day]))
        if closes_to_add:
            bars = pd.concat([
                bars,
                pd.Series(
                    [value for _ts, value in closes_to_add],
                    index=pd.DatetimeIndex([ts for ts, _value in closes_to_add]),
                ),
            ]).sort_index()

    divs = pd.Series(0.0, index=bars.index)
    if daily_divs is not None and not daily_divs.empty:
        bar_days = [ts.date() for ts in bars.index]
        start_at = 1 if has_baseline else 0
        for ts, amount in daily_divs.items():
            try:
                amount = float(amount or 0)
            except (TypeError, ValueError):
                continue
            if amount <= 0:
                continue
            ex_day = pd.Timestamp(ts).date()
            for position in range(start_at, len(bar_days)):
                if bar_days[position] == ex_day:
                    divs.iloc[position] += amount
                    break
    return bars, divs


def _normalized_drawdown(values):
    if not values:
        return None
    series = pd.Series(values, dtype=float)
    running_max = series.cummax()
    drawdown = ((series - running_max) / running_max * 100).dropna()
    if drawdown.empty:
        return None
    return round(float(drawdown.min()), 2)


# Daily return observations a fund/benchmark regression needs before its beta
# or alpha means anything. Both helpers below share it so the Beta and Alpha
# columns are never available one without the other.
_REGRESSION_MIN_OBS = 15


def _aligned_returns(fund_close, bench_close, min_obs=_REGRESSION_MIN_OBS):
    """Paired daily returns for a fund and a benchmark, or None if unusable.

    Aligns the two close series on their common dates FIRST and takes returns
    afterwards, so every return pairs the fund and benchmark over the identical
    span. The joined frame is sorted explicitly before pct_change: today the
    union index comes back sorted because concat sorts it, but pandas has
    deprecated that default, and under `sort=False` a fund and benchmark whose
    histories start on different dates would be walked out of order and every
    return would be wrong.

    A non-positive close makes pct_change meaningless — one zero turns the next
    bar into an infinite return, and one negative price produces a finite but
    absurd one (a single -5.00 close measured beta -2.55 and alpha -1083% on a
    series whose honest values were 1.31 and -1.09%). A bad bar poisons a mean
    far more than a covariance, so the window is rejected rather than measured
    around: reporting nothing is honest, reporting -1083% is not.
    """
    try:
        f = pd.Series(fund_close).dropna()
        b = pd.Series(bench_close).dropna()
        if f.empty or b.empty:
            return None
        aligned = pd.concat({"f": f, "b": b}, axis=1).dropna().sort_index()
        if aligned.empty or not bool((aligned > 0).all().all()):
            return None
        rets = pd.concat(
            {"f": aligned["f"].pct_change(), "b": aligned["b"].pct_change()},
            axis=1,
        ).dropna()
        if len(rets) < min_obs:
            return None
        return rets["f"], rets["b"]
    except Exception:
        return None


def _beta_and_corr(fund_close, bench_close):
    """Beta and correlation of a fund vs a benchmark from aligned periodic returns.

    Many newer/option-income ETFs (QQQI, SPYI, JEPQ, ...) have no usable beta on
    Yahoo (it returns 0.0 or None), so we regress the fund's own price returns
    against the benchmark's over the same window. Returns (beta, correlation) with
    beta rounded to two decimals, or None when there isn't enough overlapping data.
    """
    try:
        import numpy as np
        pair = _aligned_returns(fund_close, bench_close)
        if pair is None:
            return None
        fr, br = pair
        var_b = float(np.var(br.values, ddof=1))
        if var_b <= 0:
            return None
        cov = float(np.cov(fr.values, br.values, ddof=1)[0][1])
        sd_f = float(np.std(fr.values, ddof=1))
        sd_b = float(np.std(br.values, ddof=1))
        beta = cov / var_b
        # grading._beta already refuses to return a NaN/inf beta; this one did
        # not, and NaN is not None — so it slipped past the caller's
        # `beta is None` check and blocked that ticker from falling back to its
        # last good cached beta.
        if not np.isfinite(beta):
            return None
        corr = cov / (sd_f * sd_b) if sd_f > 0 and sd_b > 0 else 0.0
        if not np.isfinite(corr):
            corr = 0.0
        return round(beta, 2), corr
    except Exception:
        return None


def _best_fit_beta(fund_close, benchmarks, primary="SPY", min_corr=0.3):
    """Pick the benchmark the fund tracks most closely and return its beta.

    `benchmarks` is a list of (name, close_series). We pick whichever has the
    highest *signed* correlation (a negative correlation is never a good fit),
    but only when it clears `min_corr` — otherwise we fall back to the primary
    benchmark (SPY), the standard equity proxy. SPY and QQQ are themselves ~90%
    correlated, so correlation barely separates them; without the floor, tiny
    noise routes weakly-correlated names (JNJ, KO) to whichever index they
    happen to anti-correlate with, yielding a misleading negative beta. This
    keeps clearly Nasdaq-driven instruments (QQQI, JEPQ, NVDA...) on QQQ while
    routing broad/defensive names to SPY. Returns (beta, benchmark_name), or
    (None, None) when no regression is possible.
    """
    results = {}
    for name, bench_close in benchmarks:
        res = _beta_and_corr(fund_close, bench_close)
        if res is not None:
            results[name] = res  # (beta, corr)
    if not results:
        return None, None
    best_name = max(results, key=lambda n: results[n][1])  # highest signed corr
    if results[best_name][1] < min_corr and primary in results:
        best_name = primary
    return results[best_name][0], best_name


def _capture_deltas(fund_close, bench_close, min_days=10):
    """Approximate effective delta vs the underlying, split by market direction.

    Regress the fund's daily returns on the benchmark's separately for up-days
    and down-days. The two slopes are the fund's sensitivity (≈ delta) when the
    underlying rises vs falls — exposing the covered-call asymmetry (negative
    gamma) that a single symmetric beta hides: option-income funds tend to show
    a lower up-delta (capped upside) than down-delta (fuller downside). This is
    an empirical proxy from prices, NOT the fund's true option-greek delta.
    Returns (delta_up, delta_down), each rounded or None when too few days.
    """
    try:
        import numpy as np
        f = pd.Series(fund_close).dropna()
        b = pd.Series(bench_close).dropna()
        aligned = pd.concat({"f": f, "b": b}, axis=1).dropna()
        rets = pd.concat({"f": aligned["f"].pct_change(), "b": aligned["b"].pct_change()}, axis=1).dropna()

        def _slope(sub):
            if len(sub) < min_days:
                return None
            var_b = float(np.var(sub["b"].values, ddof=1))
            if var_b <= 0:
                return None
            cov = float(np.cov(sub["f"].values, sub["b"].values, ddof=1)[0][1])
            return round(cov / var_b, 2)

        return _slope(rets[rets["b"] > 0]), _slope(rets[rets["b"] < 0])
    except Exception:
        return None, None


def _capm_alpha(fund_close, bench_close, risk_free_annual=0.05,
                min_obs=_REGRESSION_MIN_OBS):
    """Annualized CAPM (Jensen's) alpha of a fund versus one benchmark.

    alpha = (mean(fund) - rf_daily - beta * (mean(bench) - rf_daily)) * 252,
    matching the definition the Portfolio Tester already reports so the two
    screens cannot disagree about what "alpha" means.

    Beta is re-regressed here on the same aligned daily returns rather than
    reusing the value _best_fit_beta returned: that one is rounded to two
    decimals, and on a volatile benchmark two decimals of beta move annualized
    alpha by tens of basis points. Pass the benchmark _best_fit_beta selected
    so the alpha and beta columns describe the same regression, and keep the
    15-observation floor it uses so alpha is never blank beside a live beta.
    Returns None when the window is too short to regress.
    """
    try:
        import numpy as np
        pair = _aligned_returns(fund_close, bench_close, min_obs=min_obs)
        if pair is None:
            return None
        fr, br = pair
        var_b = float(np.var(br.values, ddof=1))
        if var_b <= 0:
            return None
        beta = float(np.cov(fr.values, br.values, ddof=1)[0][1]) / var_b
        rf_daily = risk_free_annual / 252
        alpha = (
            float(fr.mean()) - rf_daily - beta * (float(br.mean()) - rf_daily)
        ) * 252
        if not np.isfinite(alpha):
            return None
        # Six decimals, not four: the column renders alpha as a percent with two
        # decimals, so rounding at four would quantize the last digit shown.
        return round(alpha, 6)
    except Exception:
        return None


_ACCOUNT_ALPHA_BENCHMARKS = ("SPY", "QQQ")
_ACCOUNT_ALPHA_CACHE = {}
_ACCOUNT_ALPHA_TTL_SEC = 1800


def _account_alpha_unavailable(reason, message, **extra):
    return {"available": False, "reason": reason, "message": message, **extra}


def _account_alpha_nav_points(conn, profile_ids, is_aggregate):
    """Recorded account values for the scope, authoritative rows only.

    Legacy and backfill rows are holdings-only (no cash), and a replayed row
    turns every purchase into a gain because the cash that paid for it is not
    modelled. Only 'snapshot' and 'close' rows are whole-account values.
    """
    placeholders = ",".join("?" * len(profile_ids))
    query = (
        "SELECT nav_date, SUM(total_value) AS total_value FROM portfolio_nav "
        f"WHERE profile_id IN ({placeholders}) AND source IN ('snapshot', 'close') "
        "GROUP BY nav_date"
    )
    params = list(profile_ids)
    if is_aggregate:
        # Sum a date only when every member recorded it; a missing member
        # would read as that account's entire value being withdrawn.
        query += " HAVING COUNT(DISTINCT profile_id) = ?"
        params.append(len(profile_ids))
    rows = conn.execute(query + " ORDER BY nav_date", params).fetchall()
    points = []
    for row in rows:
        day = datetime.date.fromisoformat(str(row["nav_date"])[:10])
        if _app.is_nyse_trading_day(day):
            points.append((day, float(row["total_value"] or 0)))
    return points


def _account_alpha_price_lookup(rows, start, end):
    """``price_on(ticker, date)`` for security transfers that carry no price."""
    tickers = sorted({
        str(row["ticker"]).upper() for row in rows
        if row.get("base_amount") is None and row.get("ticker")
        and not (row.get("price_per_share") or 0) > 0
    })
    closes = {}
    if tickers:
        raw = _app._chunked_yf_download(
            tickers,
            start=(start - datetime.timedelta(days=10)).isoformat(),
            end=(end + datetime.timedelta(days=1)).isoformat(),
            # The recorded account values use traded prices, so transfers
            # are valued at traded prices too, not dividend-adjusted ones.
            auto_adjust=False,
            progress=False,
            threads=False,
        )
        for ticker in tickers:
            series = _app._yf_close_series(raw, ticker)
            if series is not None:
                series.index = pd.to_datetime(series.index).tz_localize(None)
                closes[ticker] = series

    def price_on(ticker, day):
        series = closes.get(str(ticker).upper())
        if series is None:
            return None
        known = series[series.index <= pd.Timestamp(day)]
        return float(known.iloc[-1]) if len(known) else None

    return price_on


def _account_window(conn, profile_ids, is_aggregate, period, custom_start, custom_end, min_points):
    """Shared recorded account values and verified external cash flows."""
    import account_performance as ap

    if period == "lifetime":
        return _account_alpha_unavailable(
            "lifetime",
            "Lifetime is cost-basis gain/loss, not a daily series; pick a market window.",
        )

    nav_points = _account_alpha_nav_points(conn, profile_ids, is_aggregate)
    if len(nav_points) < 2:
        return _account_alpha_unavailable(
            "no_account_values",
            "Not enough recorded daily account values yet.",
        )
    period_range = _app._resolve_total_return_period(
        period,
        start_date=custom_start or None,
        end_date=custom_end or None,
        inception_date=nav_points[0][0],
    )
    period_start = ap.as_date(period_range["start_date"] or nav_points[0][0])
    period_end = ap.as_date(period_range["end_date"])
    base = {
        "period_key": period_range["key"],
        "period_label": period_range["label"],
        # The range asked for; the window can start later when recorded values
        # or imported history begin later.
        "requested_start": period_start.isoformat(),
    }

    # Owner is a rollup: its deposits and withdrawals live on the member
    # accounts. A transfer between two members nets to zero once both are read.
    flow_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
    placeholders = ",".join("?" * len(flow_profile_ids))
    coverage_rows = conn.execute(
        f"""SELECT profile_id, start_date, end_date FROM account_activity_coverage
            WHERE profile_id IN ({placeholders})""",
        flow_profile_ids,
    ).fetchall()
    spans_by_profile = {pid: [] for pid in flow_profile_ids}
    for row in coverage_rows:
        spans_by_profile[int(row["profile_id"])].append((row["start_date"], row["end_date"]))
    runs = [
        ap.coverage_for_window(spans, period_start, period_end)
        for spans in spans_by_profile.values()
    ]
    if any(run is None for run in runs):
        return _account_alpha_unavailable(
            "no_activity_history",
            "Import this account's full broker transaction history (including deposits "
            "and withdrawals) covering this period.",
            **base,
        )
    covered = ap.intersect_runs(runs)
    if covered is None:
        return _account_alpha_unavailable(
            "no_activity_history",
            "The imported transaction histories of these accounts do not overlap in this period.",
            **base,
        )

    window_start = max(period_start, covered[0])
    window_end = min(period_end, covered[1])
    points = [(day, value) for day, value in nav_points if window_start <= day <= window_end]
    if len(points) < min_points:
        return _account_alpha_unavailable(
            "short_history",
            f"Only {len(points)} recorded daily account values fall inside the imported "
            f"transaction history ({window_start.isoformat()} to {window_end.isoformat()}); "
            f"at least {min_points} are needed.",
            observations=max(0, len(points) - 1),
            **base,
        )
    first_day, last_day = points[0][0], points[-1][0]

    flow_rows = [
        dict(row) for row in conn.execute(
            f"""SELECT activity_date, direction, base_amount, ticker, quantity, price_per_share
                FROM account_activity
                WHERE profile_id IN ({placeholders})
                  AND performance_treatment = 'EXTERNAL_FLOW'
                  AND activity_date > ? AND activity_date <= ?
                ORDER BY activity_date""",
            [*flow_profile_ids, first_day.isoformat(), last_day.isoformat()],
        ).fetchall()
    ]
    review = [dict(row) for row in conn.execute(
        f"""SELECT a.id, a.profile_id, p.name AS profile_name, a.activity_date,
                   a.raw_type, a.description, a.base_amount, a.amount, a.currency,
                   a.ticker, a.quantity, a.price_per_share, a.source_format
            FROM account_activity a JOIN profiles p ON p.id = a.profile_id
            WHERE a.profile_id IN ({placeholders})
              AND a.performance_treatment = 'REVIEW'
              AND a.activity_date > ? AND a.activity_date <= ?
            ORDER BY a.activity_date, a.id""",
        [*flow_profile_ids, first_day.isoformat(), last_day.isoformat()],
    )]

    price_on = _account_alpha_price_lookup(flow_rows, first_day, last_day)
    flows = []
    for row in flow_rows:
        value = ap.flow_value(row, price_on)
        if value is None:
            what = row.get("ticker") or "a transfer"
            return _account_alpha_unavailable(
                "unvalued_flow",
                f"Could not value the {what} transfer on {row['activity_date']}.",
                **base,
            )
        flows.append((row["activity_date"], value))

    index, problem = ap.time_weighted_index(points, flows)
    if index is None:
        kind, day = problem[0], problem[1]
        if kind == "unexplained_jump":
            message = (
                f"The account value moved {problem[2] * 100:+.1f}% on {day.isoformat()} with no "
                "recorded deposit or withdrawal to explain it."
            )
        else:
            message = f"A recorded account value on {day} is zero or negative."
        return _account_alpha_unavailable(kind, message, **base)

    return dict(available=True, points=points, flows=flows, index=index,
                review=review, base=base, members=flow_profile_ids)


def _compute_account_alpha(conn, profile_ids, is_aggregate, period, custom_start, custom_end):
    """Alpha and beta of the whole account's time-weighted return.

    Returns a payload whose ``available`` flag says whether the data can
    honestly support the number; when it cannot, ``reason``/``message`` say
    what is missing so the Dashboard can explain the absence.
    """
    window = _account_window(conn, profile_ids, is_aggregate, period, custom_start,
                             custom_end, _REGRESSION_MIN_OBS + 1)
    if not window["available"]:
        return window
    points, flows, index = window["points"], window["flows"], window["index"]
    review, base = window["review"], window["base"]
    first_day, last_day = points[0][0], points[-1][0]
    cache_key = (
        tuple(profile_ids), is_aggregate, first_day, last_day,
        round(float(index.iloc[-1]), 10), len(index), len(review), len(flows),
    )
    cached = _app._cache_get(_ACCOUNT_ALPHA_CACHE, cache_key, _ACCOUNT_ALPHA_TTL_SEC)
    if cached is not None:
        return cached

    raw = _app._chunked_yf_download(
        list(_ACCOUNT_ALPHA_BENCHMARKS),
        start=(first_day - datetime.timedelta(days=10)).isoformat(),
        end=(last_day + datetime.timedelta(days=1)).isoformat(),
        # Total return on both sides: the account's recorded value keeps the
        # distributions it was paid, so the benchmark must keep its own.
        auto_adjust=True,
        progress=False,
        threads=False,
    )
    benchmarks = []
    for symbol in _ACCOUNT_ALPHA_BENCHMARKS:
        series = _app._yf_close_series(raw, symbol)
        if series is not None:
            series.index = pd.to_datetime(series.index).tz_localize(None)
            benchmarks.append((symbol, series))
    if len(benchmarks) < len(_ACCOUNT_ALPHA_BENCHMARKS):
        return _account_alpha_unavailable(
            "benchmark_unavailable",
            "Benchmark prices could not be loaded; try again shortly.",
            **base,
        )

    risk = _app._risk_profile(index, benchmarks)
    if risk.get("alpha") is None:
        return _account_alpha_unavailable(
            "short_history",
            "Too few recorded account values line up with market days to regress.",
            **base,
        )
    bench_close = dict(benchmarks)[risk["beta_benchmark"]]
    pair = _aligned_returns(index, bench_close)
    payload = {
        **base,
        "available": True,
        "alpha": risk["alpha"],
        "beta": risk["beta"],
        "benchmark": risk["beta_benchmark"],
        "start_date": first_day.isoformat(),
        "end_date": last_day.isoformat(),
        "observations": len(pair[0]) if pair else None,
        "account_return": round(float(index.iloc[-1]) - 1.0, 6),
        "benchmark_return": (
            round(float((1 + pair[1]).prod()) - 1.0, 6) if pair else None
        ),
        "external_flow_count": len(flows),
        "net_external_flow": round(sum(value for _, value in flows), 2),
        "review_count": len(review),
    }
    _app._cache_set(_ACCOUNT_ALPHA_CACHE, cache_key, payload)
    return payload


@_route("/api/account-alpha", methods=["GET"])
def api_account_alpha():
    """Whole-account alpha for the Dashboard, when the data supports it."""
    is_aggregate, profile_ids = _app.get_profile_filter()
    period = request.args.get("period", "1y").strip().lower()
    conn = _app.get_connection()
    try:
        payload = _compute_account_alpha(
            conn,
            profile_ids,
            is_aggregate,
            period,
            request.args.get("start_date", "").strip(),
            request.args.get("end_date", "").strip(),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    finally:
        conn.close()
    return jsonify(payload)


@_route("/api/etf-screen/data")
def etf_screen_data():
    """Return OHLCV + return data for one or more tickers."""
    import yfinance as yf
    from grading import _sharpe, _sortino

    ticker = request.args.get("ticker", "").strip().upper()
    extra = request.args.get("extra", "").strip()
    period = request.args.get("period", "1y")
    mode = request.args.get("mode", "ohlcv")  # ohlcv | total | price | pricediv | both | all3 | all4 | bundle
    try:
        reinvest_pct = min(100, max(0, int(round(float(request.args.get("reinvest", 100))))))
    except (TypeError, ValueError):
        reinvest_pct = 100
    interval = request.args.get("interval", "")
    # Optional explicit date window. When both are present they override `period`
    # so the chart/returns are computed over exactly the requested span.
    start = request.args.get("start", "").strip()
    end = request.args.get("end", "").strip()
    use_range = bool(start and end)
    # Comparers can prioritize the visible chart/table, then enrich full
    # distribution histories and issuer data through Security Research.
    defer_details = request.args.get("defer_details", "0").lower() in {"1", "true", "yes"}
    # 1D/5D return windows chart intraday bars (the technical chart's OHLCV
    # mode picks its own interval and is unaffected).
    intraday_interval = (
        None if use_range or mode == "ohlcv"
        else _ETF_SCREEN_INTRADAY_INTERVALS.get(str(period or "").strip().lower())
    )
    intraday = bool(intraday_interval)

    if not ticker:
        return jsonify(error="ticker is required"), 400

    # Serve a recent identical request straight from cache. The query string
    # (including the Refresh button's nonce) is the key, so a manual refresh
    # naturally misses and re-fetches.
    _resp_cache_key = request.full_path
    _cached_resp = _app._cache_get(
        _app._ETF_SCREEN_DATA_CACHE,
        _resp_cache_key,
        _ETF_SCREEN_INTRADAY_TTL_SEC if intraday else _app._ETF_SCREEN_DATA_TTL_SEC,
    )
    if _cached_resp is not None:
        return jsonify(_cached_resp)

    def _end_exclusive(end_str):
        """yfinance `end` is exclusive — bump by one day to include the end date."""
        try:
            d = datetime.datetime.strptime(end_str, "%Y-%m-%d") + datetime.timedelta(days=1)
            return d.strftime("%Y-%m-%d")
        except Exception:
            return end_str

    def _range_kwargs():
        """Download kwargs for the requested window (explicit dates or period)."""
        if use_range:
            return {"start": start, "end": _end_exclusive(end)}
        return _app._etf_screen_period_download_kwargs(period)

    # Collect all symbols
    symbols = [ticker]
    if extra:
        for s in extra.split(","):
            s = s.strip().upper()
            if s and s not in symbols:
                symbols.append(s)
    yahoo_by_symbol = {sym: _app._yahoo_symbol_for_ticker(sym) for sym in symbols}
    yahoo_symbols = list(dict.fromkeys(yahoo_by_symbol.values()))

    # Auto-select interval
    if not interval:
        if use_range:
            try:
                span_days = (datetime.datetime.strptime(end, "%Y-%m-%d")
                             - datetime.datetime.strptime(start, "%Y-%m-%d")).days
            except Exception:
                span_days = 365
            if span_days <= 365 * 3:
                interval = "1d"
            elif span_days <= 365 * 6:
                interval = "1wk"
            else:
                interval = "1mo"
        else:
            period_intervals = {
                "1mo": "1d", "3mo": "1d", "6mo": "1d",
                "ytd": "1d", "1y": "1d", "2y": "1wk",
                "3y": "1d", "4y": "1wk", "5y": "1wk",
                "10y": "1mo", "max": "1mo",
            }
            interval = period_intervals.get(period, "1d")

    # ---------- OHLCV mode (for candlestick / technical chart) ----------
    if mode == "ohlcv":
        dl_ticker = yahoo_by_symbol.get(ticker, ticker)
        try:
            tk = _app._yf_ticker(dl_ticker)
            history_kwargs = _range_kwargs()
            history_anchor = history_kwargs.pop("anchor_on_or_before", None)
            df = tk.history(interval=interval, auto_adjust=False, **history_kwargs)
            if history_anchor:
                df = _app._anchor_from_prior_close(df, history_anchor)
            if df.empty:
                return jsonify(error=f"No data found for {ticker}"), 404

            df = df.dropna(subset=["Open", "High", "Low", "Close"])
            records = []
            for dt, row in df.iterrows():
                records.append({
                    "date": dt.strftime("%Y-%m-%d %H:%M") if interval in ("1m","2m","5m","15m","30m","60m","90m","1h") else dt.strftime("%Y-%m-%d"),
                    "open": round(float(row["Open"]), 4),
                    "high": round(float(row["High"]), 4),
                    "low": round(float(row["Low"]), 4),
                    "close": round(float(row["Close"]), 4),
                    "volume": int(row["Volume"]),
                })

            info = _app._cached_yf_info(tk, dl_ticker)

            # Fetch ATM implied volatility from nearest options expiration.
            # iv=0 skips it (the chart's longer support/resistance history
            # fetch only needs the bars).
            iv_data = None
            want_iv = request.args.get("iv", "1").lower() not in {"0", "false", "no"}
            try:
                expirations = tk.options if want_iv else None
                if expirations:
                    chain = tk.option_chain(expirations[0])
                    last_close = float(df["Close"].iloc[-1])
                    # Find ATM call (closest strike to last close)
                    calls = chain.calls
                    if not calls.empty and "strike" in calls.columns and "impliedVolatility" in calls.columns:
                        calls = calls.dropna(subset=["impliedVolatility"])
                        if not calls.empty:
                            atm_idx = (calls["strike"] - last_close).abs().idxmin()
                            atm_call_iv = float(calls.loc[atm_idx, "impliedVolatility"]) * 100
                            # Also get ATM put
                            puts = chain.puts
                            atm_put_iv = None
                            if not puts.empty and "impliedVolatility" in puts.columns:
                                puts = puts.dropna(subset=["impliedVolatility"])
                                if not puts.empty:
                                    atm_put_idx = (puts["strike"] - last_close).abs().idxmin()
                                    atm_put_iv = float(puts.loc[atm_put_idx, "impliedVolatility"]) * 100
                            # Average call and put IV for ATM IV
                            if atm_put_iv is not None:
                                iv_data = {"atm_iv": round((atm_call_iv + atm_put_iv) / 2, 2),
                                           "call_iv": round(atm_call_iv, 2),
                                           "put_iv": round(atm_put_iv, 2),
                                           "expiration": expirations[0]}
                            else:
                                iv_data = {"atm_iv": round(atm_call_iv, 2),
                                           "call_iv": round(atm_call_iv, 2),
                                           "put_iv": None,
                                           "expiration": expirations[0]}
            except Exception:
                pass  # Options data not available for all tickers

            _ohlcv_payload = {
                "ticker": dl_ticker,
                "requested_ticker": ticker,
                "name": info.get("longName") or info.get("shortName") or ticker,
                "interval": interval,
                "records": records,
                "iv": iv_data,
            }
            _app._cache_set(_app._ETF_SCREEN_DATA_CACHE, _resp_cache_key, _ohlcv_payload)
            return jsonify(_ohlcv_payload)
        except Exception as e:
            return jsonify(error=str(e)), 500

    # ---------- Return modes ----------
    frac = reinvest_pct / 100.0
    if intraday:
        interval = intraday_interval
    try:
        # Return-mode and reinvestment changes use the same market history.
        # Cache that raw download independently of the rendered response so
        # toggles only recompute traces instead of going back to Yahoo.
        _market_key = (
            tuple(sorted(yahoo_symbols)),
            interval,
            tuple(sorted(_range_kwargs().items())),
            request.args.get("refresh", "0"),
        )
        market_frames = _app._cache_get(
            _app._ETF_SCREEN_MARKET_CACHE,
            _market_key,
            _ETF_SCREEN_INTRADAY_TTL_SEC if intraday else _app._ETF_SCREEN_MARKET_TTL_SEC,
        )
        if market_frames is None and intraday:
            # Intraday bars for the chart; a month of daily bars supplies the
            # prior-session baseline close and any dividend that went ex
            # inside the window.
            price_df = _app._chunked_yf_download(
                yahoo_symbols, interval=interval, period=period,
                auto_adjust=False, prepost=False, progress=False,
            )
            div_df = _app._chunked_yf_download(
                yahoo_symbols, interval="1d", period="1mo",
                auto_adjust=False, actions=True, progress=False,
            )
            if not price_df.empty and _download_has_dividend_actions(div_df):
                _app._cache_set(_app._ETF_SCREEN_MARKET_CACHE, _market_key, (div_df, price_df))
        elif market_frames is None:
            # Download daily data with dividends for return calcs.
            div_df = _app._chunked_yf_download(yahoo_symbols, interval="1d", auto_adjust=False, actions=True, progress=False, **_range_kwargs())

            # Unadjusted price frame. For daily intervals it's the same download
            # as div_df, so reuse it instead of fetching identical data twice.
            if interval == "1d":
                price_df = div_df
            else:
                price_df = _app._chunked_yf_download(yahoo_symbols, interval=interval, auto_adjust=False, progress=False, **_range_kwargs())
            # Never cache a frame that ignored actions=True — it would pin
            # dividend-less (price-only) return traces for the whole TTL.
            if _download_has_dividend_actions(div_df):
                _app._cache_set(_app._ETF_SCREEN_MARKET_CACHE, _market_key, (div_df, price_df))
        else:
            div_df, price_df = market_frames
        if price_df.empty:
            return jsonify(error="No price data found"), 404

        # Benchmark daily closes for computing beta when Yahoo lacks it. We pull
        # both SPY and QQQ and let each fund regress against whichever it tracks
        # most closely (Nasdaq-like funds -> QQQ, broad funds -> SPY). The
        # benchmark frame is identical across all requests for a given window,
        # so cache it rather than re-downloading per ticker/request.
        BETA_BENCHMARKS = ["SPY", "QQQ"]
        _bench_key = tuple(sorted(_range_kwargs().items()))
        bench_df = _app._cache_get(_app._ETF_SCREEN_BENCH_CACHE, _bench_key, _app._ETF_SCREEN_BENCH_TTL_SEC)
        if bench_df is None:
            try:
                bench_df = _app._chunked_yf_download(BETA_BENCHMARKS, interval="1d", auto_adjust=False, progress=False, **_range_kwargs())
            except Exception:
                bench_df = pd.DataFrame()
            _app._cache_set(_app._ETF_SCREEN_BENCH_CACHE, _bench_key, bench_df)
        # Alpha needs a TOTAL-RETURN benchmark. The frame above is deliberately
        # unadjusted (the charts rebuild distributions themselves), and beta
        # barely notices the difference — but alpha is a mean, so comparing a
        # fund's reinvested return against a benchmark stripped of its dividends
        # would hand every fund roughly the benchmark's yield as free alpha.
        # Back-adjusted closes for the funds AND the benchmarks, in one call.
        # Security Research regresses yfinance's back-adjusted series; the
        # comparer's own DRIP blend is a different reinvestment convention
        # (forward share accumulation vs retroactive factors), and on a
        # high-payout fund the two disagree by enough to show: TDAQ read
        # +1.57% from the blend against +1.49% back-adjusted. Both are
        # defensible total-return models, but only one can be "Alpha", so the
        # regression uses the back-adjusted series on every screen. The charts
        # and the reinvestment slider keep the blend untouched.
        _risk_adj_key = (tuple(sorted(yahoo_symbols)), _bench_key)
        risk_adj_df = _app._cache_get(_app._ETF_SCREEN_BENCH_ADJ_CACHE, _risk_adj_key, _app._ETF_SCREEN_BENCH_TTL_SEC)
        if risk_adj_df is None:
            try:
                risk_adj_df = _app._chunked_yf_download(
                    " ".join(dict.fromkeys(list(yahoo_symbols) + BETA_BENCHMARKS)),
                    interval="1d", auto_adjust=True, progress=False, **_range_kwargs(),
                )
            except Exception:
                risk_adj_df = pd.DataFrame()
            _app._cache_set(_app._ETF_SCREEN_BENCH_ADJ_CACHE, _risk_adj_key, risk_adj_df)

        result = {
            "mode": mode,
            "reinvest_pct": reinvest_pct,
            "series": {},
            "stats": {},
            "profiles": {},
            "warnings": [],
            "symbol_map": yahoo_by_symbol,
            # Flask's jsonify() alphabetically sorts dict keys by default, so
            # "series"/"profiles" keys can't be trusted to preserve request
            # order (e.g. primary=SPY, extra=QQQ comes back QQQ-then-SPY).
            # This array isn't reordered by that sort, so callers that need
            # to know which symbol is the primary ticker should use it.
            "requested_symbols": list(symbols),
            # Intraday (1D/5D) dates carry a time of day: "YYYY-MM-DD HH:MM".
            "intraday": intraday,
            "interval": interval,
        }
        saved_fund_data = {}
        try:
            lookup_symbols = list(dict.fromkeys(symbols + yahoo_symbols))
            placeholders = ",".join("?" for _ in lookup_symbols)
            conn = _app.get_connection()
            conn.row_factory = __import__("sqlite3").Row
            for row in conn.execute(
                f"""SELECT f.symbol, f.fund_name, f.assets, f.div_yield, f.exp_ratio, f.change_1y,
                          f.annual_div, f.frequency,
                          p.provider
                   FROM etf_provider_funds f
                   JOIN etf_providers p ON p.id = f.provider_id
                   WHERE UPPER(f.symbol) IN ({placeholders})""",
                lookup_symbols,
            ).fetchall():
                saved_fund_data[str(row["symbol"]).upper()] = dict(row)
            for row in conn.execute(
                f"""SELECT ticker, name, price, change_pct, volume, dollar_volume, market_cap,
                          pe_ratio, dividend_yield, expense_ratio, aum, etf_category, etf_strategy,
                          country, updated_at
                   FROM general_scanner_cache
                   WHERE UPPER(ticker) IN ({placeholders})""",
                lookup_symbols,
            ).fetchall():
                current = saved_fund_data.setdefault(str(row["ticker"]).upper(), {})
                updated_at = row["updated_at"]
                is_fresh = False
                try:
                    if updated_at:
                        updated_dt = datetime.datetime.fromisoformat(
                            str(updated_at).replace("Z", "+00:00")
                        )
                        if updated_dt.tzinfo is None:
                            updated_dt = updated_dt.replace(tzinfo=datetime.timezone.utc)
                        age = (
                            datetime.datetime.now(datetime.timezone.utc)
                            - updated_dt.astimezone(datetime.timezone.utc)
                        )
                        is_fresh = age.days <= 7
                except Exception:
                    is_fresh = False
                if is_fresh:
                    current.update({k: row[k] for k in row.keys()})
            conn.close()
        except Exception:
            saved_fund_data = {}

        def _extract_col(df, col, sym):
            """Safely extract a Series from yfinance download (handles multi-level columns)."""
            if col not in df.columns and hasattr(df.columns, 'get_level_values'):
                # Multi-level columns
                if col in df.columns.get_level_values(0):
                    sub = df[col]
                    if isinstance(sub, pd.DataFrame):
                        if sym in sub.columns:
                            return sub[sym].dropna()
                        elif len(sub.columns) == 1:
                            return sub.iloc[:, 0].dropna()
                    return sub.dropna() if isinstance(sub, pd.Series) else pd.Series(dtype=float)
                return pd.Series(dtype=float)
            if col in df.columns:
                s = df[col]
                if isinstance(s, pd.DataFrame):
                    if sym in s.columns:
                        return s[sym].dropna()
                    elif len(s.columns) == 1:
                        return s.iloc[:, 0].dropna()
                    return pd.Series(dtype=float)
                return s.dropna()
            return pd.Series(dtype=float)

        def _fmt_yf_date(value):
            if not value:
                return None
            try:
                if isinstance(value, (int, float)):
                    return datetime.datetime.fromtimestamp(value).strftime("%Y-%m-%d")
                if hasattr(value, "strftime"):
                    return value.strftime("%Y-%m-%d")
                return str(value)[:10]
            except Exception:
                return None

        bench_closes = []
        if not bench_df.empty:
            for bm in BETA_BENCHMARKS:
                bc = _extract_col(bench_df, "Close", bm)
                if not bc.empty:
                    bench_closes.append((bm, bc))
        bench_adj_closes = []
        if risk_adj_df is not None and not risk_adj_df.empty:
            for bm in BETA_BENCHMARKS:
                bc = _extract_col(risk_adj_df, "Close", bm)
                if not bc.empty:
                    bench_adj_closes.append((bm, bc))
        # Without an adjusted benchmark there is nothing honest to regress a
        # total-return series against, so fall back to the unadjusted pair —
        # both sides price-only is at least internally consistent.
        risk_benchmarks = bench_adj_closes or bench_closes
        # NEOS publishes its own Net Assets; prefer it to Yahoo's totalAssets.
        neos_facts = _app._neos_fund_facts_batch(symbols)

        for sym in symbols:
            dl_sym = yahoo_by_symbol.get(sym, sym)
            close = _extract_col(price_df, "Close", dl_sym)
            div_close = _extract_col(div_df, "Close", dl_sym)
            if div_close.empty:
                div_close = close
            divs_raw = _extract_col(div_df, "Dividends", dl_sym)
            divs = divs_raw.reindex(div_close.index, fill_value=0.0) if not divs_raw.empty else pd.Series(0.0, index=div_close.index)

            if intraday:
                # price_df holds the intraday bars; div_df is the month of
                # daily bars that anchors them and carries the dividends.
                close, divs = _etf_screen_intraday_series(
                    close, div_close, divs_raw,
                    sessions=_ETF_SCREEN_INTRADAY_SESSIONS.get(str(period).strip().lower()),
                )
                if close.empty:
                    result["warnings"].append(f"{sym}: no intraday data available")
                    continue
                div_close = close
                divs_raw = divs_raw[divs_raw > 0] if not divs_raw.empty else pd.Series(dtype=float)

            # Also re-fetch per ticker when the batch download ignored
            # actions=True (otherwise every return trace degrades to
            # price-only) or collapsed this symbol to a single row — Yahoo
            # transiently returns just the live-quote date for one ticker in
            # a batch, which would pin a broken one-point series in the
            # caches and rebase MAX comparisons to a zero-width window.
            # Intraday windows never fall back: the daily history would
            # replace the bars the 1D/5D chart is for.
            if not intraday and (len(div_close) <= 1 or not _download_has_dividend_actions(div_df)):
                try:
                    fallback_kwargs = _range_kwargs()
                    fallback_anchor = fallback_kwargs.pop("anchor_on_or_before", None)
                    fallback = _app._yf_ticker(dl_sym).history(
                        interval="1d", auto_adjust=False, actions=True,
                        **fallback_kwargs,
                    )
                    if fallback_anchor:
                        fallback = _app._anchor_from_prior_close(fallback, fallback_anchor)
                except Exception:
                    fallback = pd.DataFrame()
                fallback_close = (
                    fallback["Close"].dropna()
                    if fallback is not None and not fallback.empty and "Close" in fallback.columns
                    else pd.Series(dtype=float)
                )
                if len(fallback_close) >= max(len(div_close), 1):
                    close = fallback_close
                    div_close = close
                    divs_raw = fallback["Dividends"].dropna() if "Dividends" in fallback.columns else pd.Series(dtype=float)
                    divs = divs_raw.reindex(div_close.index, fill_value=0.0) if not divs_raw.empty else pd.Series(0.0, index=div_close.index)
                elif div_close.empty:
                    result["warnings"].append(f"{sym}: no data available")
                    continue
                # A shorter or failed re-fetch keeps the batch series rather
                # than replacing or dropping real history.

            # Put every close on the same per-share basis before normalizing or
            # combining it with Yahoo's already split-adjusted distributions.
            # This removes NUSI's false +100% jump at its QQQH transition.
            close = _normalize_etf_comparer_price_basis(sym, close)
            div_close = _normalize_etf_comparer_price_basis(sym, div_close)

            # Use div_close (daily) for dates and price normalization so all
            # traces share the same x-axis.  close (from price_df) may use a
            # coarser interval (weekly/monthly) whose length differs from the
            # daily return traces, causing misaligned chart data.
            base = div_close if not div_close.empty else close
            date_format = "%Y-%m-%d %H:%M" if intraday else "%Y-%m-%d"
            dates = [d.strftime(date_format) for d in base.index]
            # Retain the prior close as the 100-point baseline, but present it
            # at the requested boundary just like StockAnalysis. The source
            # close can be Friday while the displayed 6M boundary is Saturday.
            preset_bounds = (
                _app._etf_screen_period_bounds(period)
                if not use_range
                else None
            )
            if preset_bounds and dates:
                display_start = preset_bounds[0].isoformat()
                if dates[0] < display_start:
                    dates[0] = display_start
            # Indexed traces (start = 100) keep 8 decimals: at 4 the index can
            # land exactly on a rounding midpoint (103.975 for a +3.97500524%
            # move) and the chart labels then round the wrong way (+3.97%).
            _TRACE_DP = 8
            norm_price = [round(float(v), _TRACE_DP) for v in (base / float(base.iloc[0]) * 100)]

            # Per-point dividend/price ratio so the client can rebuild the
            # blended reinvestment line for any slider % locally — moving the
            # Reinvest slider then needs no refetch (no chart blink/shake).
            # Mirrors _blend_price_drip's per-step math exactly.
            div_on_base = divs.reindex(base.index, fill_value=0.0)
            div_ratio = []
            for _i in range(len(base)):
                _px = float(base.iloc[_i])
                _dv = float(div_on_base.iloc[_i])
                div_ratio.append(round(_dv / _px, 8) if _px > 0 and _dv > 0 else 0.0)

            # Compute return series based on mode
            traces = {}
            if mode == "price":
                traces["price"] = norm_price
            elif mode == "pricediv":
                pd_series = _blend_price_drip(div_close, divs, 0.0, track_cash=True)
                traces["pricediv"] = [round(v, _TRACE_DP) for v in pd_series.tolist()]
            elif mode == "total":
                tot = _blend_price_drip(div_close, divs, 1.0, track_cash=True)
                traces["total"] = [round(v, _TRACE_DP) for v in tot.tolist()]
            elif mode == "both":
                tot = _blend_price_drip(div_close, divs, 1.0, track_cash=True)
                traces["total"] = [round(v, _TRACE_DP) for v in tot.tolist()]
                traces["price"] = norm_price
            elif mode == "all3":
                traces["price"] = norm_price
                blend = _blend_price_drip(div_close, divs, frac, track_cash=True)
                traces["blend"] = [round(v, _TRACE_DP) for v in blend.tolist()]
                drip = _blend_price_drip(div_close, divs, 1.0, track_cash=True)
                traces["drip"] = [round(v, _TRACE_DP) for v in drip.tolist()]
            elif mode in ("all4", "bundle"):
                traces["price"] = norm_price
                pdiv = _blend_price_drip(div_close, divs, 0.0, track_cash=True)
                traces["pricediv"] = [round(v, _TRACE_DP) for v in pdiv.tolist()]
                blend = _blend_price_drip(div_close, divs, frac, track_cash=True)
                traces["blend"] = [round(v, _TRACE_DP) for v in blend.tolist()]
                drip = _blend_price_drip(div_close, divs, 1.0, track_cash=True)
                traces["drip"] = [round(v, _TRACE_DP) for v in drip.tolist()]

            # Statistics — use base (daily) consistently with traces
            price_ret = round((float(base.iloc[-1]) / float(base.iloc[0]) - 1) * 100, 2)
            # Match stats to the selected/custom total-return path.
            if "total" in traces:
                total_ret = _series_return(traces["total"], price_ret)
                drawdown_basis = traces["total"]
            elif mode == "bundle" and "drip" in traces:
                # A bundle is shared by every display mode, so its comparison
                # statistics consistently represent canonical total return.
                total_ret = _series_return(traces["drip"], price_ret)
                drawdown_basis = traces["drip"]
            elif "blend" in traces:
                total_ret = _series_return(traces["blend"], price_ret)
                drawdown_basis = traces["blend"]
            elif "pricediv" in traces:
                total_ret = _series_return(traces["pricediv"], price_ret)
                drawdown_basis = traces["pricediv"]
            elif "drip" in traces:
                total_ret = _series_return(traces["drip"], price_ret)
                drawdown_basis = traces["drip"]
            else:
                total_ret = price_ret
                drawdown_basis = traces.get("price", norm_price)
            div_contrib = round(total_ret - price_ret, 2)

            # Annualized return
            n_days = (base.index[-1] - base.index[0]).days
            if n_days > 30:
                years = n_days / 365.25
                final_norm = 100 + total_ret
                ann = round(((final_norm / 100) ** (1 / years) - 1) * 100, 2)
            else:
                ann = None

            # Max drawdown for the selected return path, not price-only.
            mdd = _normalized_drawdown(drawdown_basis)
            risk_basis = pd.Series(drawdown_basis, index=base.index[:len(drawdown_basis)]).dropna()
            # Both ratios annualize daily returns; intraday bars would inflate
            # them by the number of bars in a session.
            sharpe = None if intraday else _sharpe(risk_basis)
            sortino = None if intraday else _sortino(risk_basis)
            # Regress the fund's price returns against the best-fitting benchmark
            # for a real beta (Yahoo returns 0.0/None for many option-income
            # ETFs), plus the alpha over that same benchmark and the approximate
            # effective delta (up-/down-day capture) that surfaces the
            # covered-call asymmetry beta can't show.
            # Back-adjusted on both sides, identical to Security Research, so
            # the same fund over the same window reports the same alpha on both
            # screens rather than merely a close one. Falls back to the DRIP
            # blend only when the adjusted download is missing this symbol —
            # still total-return, just not bit-identical to the other screen.
            risk_series = _extract_col(risk_adj_df, "Close", dl_sym) if risk_adj_df is not None else pd.Series(dtype=float)
            if risk_series.empty:
                risk_series = _blend_price_drip(div_close, divs, 1.0, track_cash=True)                     if not div_close.empty else base
            risk = _app._risk_profile(risk_series, risk_benchmarks)
            computed_beta = risk["beta"]
            beta_benchmark = risk["beta_benchmark"]
            delta_up, delta_down = risk["delta_up"], risk["delta_down"]

            # Un-normalized closes so the comparer can chart actual share
            # price instead of a 100-at-start relative return.
            closes = [round(float(v), 4) for v in base]
            result["series"][sym] = {
                "dates": dates,
                "traces": traces,
                "div_ratio": div_ratio,
                "closes": closes,
            }
            result["stats"][sym] = {
                "total_ret": total_ret,
                "price_ret": price_ret,
                "div_contrib": div_contrib,
                "annualized": ann,
                "max_drawdown": mdd,
            }

            try:
                tk_obj = _app._yf_ticker(dl_sym)
                info = _app._cached_yf_info(tk_obj, dl_sym)
            except Exception:
                tk_obj = None
                info = {}

            last_price = float(base.iloc[-1]) if not base.empty else None
            prev_close = info.get("previousClose")
            open_price = info.get("open") or info.get("regularMarketOpen")
            day_change_pct = None
            if prev_close and last_price:
                try:
                    day_change_pct = round((last_price / float(prev_close) - 1) * 100, 2)
                except Exception:
                    day_change_pct = None

            assets = (
                (neos_facts.get(str(sym).upper()) or {}).get("assets")
                or info.get("totalAssets") or info.get("totalNetAssets")
            )
            volume = info.get("volume") or info.get("regularMarketVolume")
            dollar_volume = None
            if volume and last_price:
                try:
                    dollar_volume = float(volume) * float(last_price)
                except Exception:
                    dollar_volume = None

            dividend_yield = info.get("yield")
            if dividend_yield is None:
                dividend_yield = info.get("dividendYield")
            saved = saved_fund_data.get(sym) or saved_fund_data.get(dl_sym, {})
            expected_dividend_yield = None
            expected_annual_dividend = None
            expected_yield_source = None
            distribution_history = []
            distribution_source = None
            distribution_frequency = None

            def _set_expected_yield(yield_value=None, annual_dividend=None, source=None):
                nonlocal expected_dividend_yield, expected_annual_dividend, expected_yield_source
                if expected_dividend_yield is not None:
                    return
                try:
                    if yield_value is not None:
                        y = float(yield_value)
                        expected_dividend_yield = round(y if abs(y) <= 1 else y / 100.0, 6)
                    elif annual_dividend is not None and last_price:
                        annual = float(annual_dividend)
                        if annual <= 0:
                            return
                        expected_annual_dividend = round(annual, 6)
                        expected_dividend_yield = round(annual / float(last_price), 6)
                    if expected_dividend_yield is not None:
                        expected_yield_source = source
                except Exception:
                    pass

            description_text = " ".join(str(v or "") for v in (
                saved.get("fund_name"), saved.get("name"), info.get("longName"),
                info.get("shortName"), info.get("fundFamily"), sym,
            ))
            official_snapshot = None
            if not defer_details:
                try:
                    official_snapshot = _app._fetch_official_distribution_snapshot(dl_sym, description_text)
                except Exception:
                    official_snapshot = None
            if official_snapshot and official_snapshot.get("freq"):
                distribution_frequency = official_snapshot.get("freq")
            if official_snapshot and official_snapshot.get("has_dividend"):
                official_source = official_snapshot.get("source") or "Fund Site"
                official_history = official_snapshot.get("history")
                if hasattr(official_history, "empty") and not official_history.empty:
                    for dt, amt in official_history.items():
                        try:
                            distribution_history.append({
                                "date": dt.strftime("%Y-%m-%d"),
                                "amount": round(float(amt), 4),
                            })
                        except Exception:
                            continue
                    if distribution_history:
                        distribution_source = official_source
                        distribution_frequency = official_snapshot.get("freq")
                _set_expected_yield(official_snapshot.get("distribution_rate_pct"), source=official_source)
                if expected_dividend_yield is None and official_history is not None:
                    try:
                        if hasattr(official_history, "empty") and not official_history.empty:
                            annual_div, _ttm_div, _yield_source = _app._div_calc_annual_dividend(
                                official_history,
                                official_snapshot.get("freq") or _app._div_calc_infer_frequency(official_history),
                            )
                            _set_expected_yield(annual_dividend=annual_div, source=official_source)
                    except Exception:
                        pass

            if expected_dividend_yield is None and not defer_details:
                try:
                    provider_profile = _app._fetch_provider_etf_profile(dl_sym, {
                        "name": saved.get("fund_name") or saved.get("name") or info.get("longName") or info.get("shortName") or sym,
                        "issuer": saved.get("provider") or info.get("fundFamily"),
                        "data_source": saved.get("provider") or "Yahoo Finance",
                    })
                    if provider_profile:
                        _set_expected_yield(
                            provider_profile.get("distribution_rate_pct") or provider_profile.get("estimated_yield_pct"),
                            source=provider_profile.get("data_source") or "Fund Site",
                        )
                except Exception:
                    pass

            _set_expected_yield(annual_dividend=saved.get("annual_div"), source=saved.get("provider"))
            _set_expected_yield(saved.get("div_yield"), source=saved.get("provider"))

            history_divs = (
                divs_raw
                if defer_details
                else (_app._cached_yf_dividends(tk_obj, dl_sym) if tk_obj is not None else pd.Series(dtype=float))
            )
            if history_divs is None or history_divs.empty:
                history_divs = divs_raw
            freq_code = None
            try:
                freq_code = _app._div_calc_infer_frequency(history_divs)
                annual_div, _ttm_div, yield_source = _app._div_calc_annual_dividend(history_divs, freq_code)
                _set_expected_yield(annual_dividend=annual_div, source=f"Yahoo Finance ({yield_source})")
            except Exception:
                pass
            if not distribution_history:
                try:
                    yahoo_history = _app._div_calc_positive_dividends(history_divs)
                    if not yahoo_history.empty:
                        for dt, amt in yahoo_history.items():
                            try:
                                distribution_history.append({
                                    "date": dt.strftime("%Y-%m-%d"),
                                    "amount": round(float(amt), 4),
                                })
                            except Exception:
                                continue
                        if distribution_history:
                            distribution_source = "Yahoo Finance"
                            distribution_frequency = (
                                distribution_frequency
                                or freq_code
                                or _app._div_calc_infer_frequency(yahoo_history)
                            )
                except Exception:
                    pass
            try:
                _set_expected_yield(annual_dividend=info.get("dividendRate"), source="Yahoo Finance (dividendRate)")
            except Exception:
                pass
            _set_expected_yield(dividend_yield, source="Yahoo Finance (yield)")
            expense_ratio = info.get("annualReportExpenseRatio") or info.get("netExpenseRatio")
            pe_ratio = info.get("trailingPE") or info.get("forwardPE")

            result["profiles"][sym] = {
                "symbol": dl_sym,
                "requested_symbol": sym,
                "name": saved.get("fund_name") or saved.get("name") or info.get("longName") or info.get("shortName") or sym,
                "price": round(last_price, 2) if last_price is not None else saved.get("price"),
                "change_pct": day_change_pct if day_change_pct is not None else saved.get("change_pct"),
                "assets": assets or saved.get("assets") or saved.get("aum") or saved.get("market_cap"),
                "expense_ratio": expense_ratio if expense_ratio is not None else (saved.get("expense_ratio") if saved.get("expense_ratio") is not None else saved.get("exp_ratio")),
                "pe_ratio": pe_ratio or saved.get("pe_ratio"),
                "dividend_yield": dividend_yield if dividend_yield is not None else (saved.get("dividend_yield") if saved.get("dividend_yield") is not None else saved.get("div_yield")),
                "expected_dividend_yield": expected_dividend_yield,
                "expected_annual_dividend": expected_annual_dividend,
                "expected_yield_source": expected_yield_source,
                "distribution_history": distribution_history,
                "distribution_source": distribution_source,
                "distribution_frequency": distribution_frequency,
                "volume": volume or saved.get("volume"),
                "dollar_volume": dollar_volume or saved.get("dollar_volume"),
                "open": open_price,
                "previous_close": prev_close,
                "low_price": info.get("dayLow") or info.get("regularMarketDayLow"),
                "high_price": info.get("dayHigh") or info.get("regularMarketDayHigh"),
                "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
                "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
                "beta": computed_beta if computed_beta is not None else (info.get("beta") or info.get("beta3Year")),
                "beta_benchmark": beta_benchmark if computed_beta is not None else None,
                # No Yahoo fallback for alpha: Yahoo does not publish one, and a
                # figure derived from a different benchmark than the beta beside
                # it would not be comparable.
                "alpha": risk["alpha"],
                "delta_up": delta_up,
                "delta_down": delta_down,
                "category": saved.get("etf_category") or saved.get("etf_strategy") or info.get("category"),
                "issuer": saved.get("provider") or info.get("fundFamily"),
                "inception_date": _fmt_yf_date(info.get("fundInceptionDate")),
                # A 1D/5D move is not a one-year return, so intraday windows
                # leave the column to the saved figure alone.
                "return_1y": saved.get("change_1y") if saved.get("change_1y") is not None or intraday else total_ret,
                "return_annualized": ann,
                "max_drawdown": mdd,
                "sharpe": sharpe,
                "sortino": sortino,
            }

        _app._cache_set(_app._ETF_SCREEN_DATA_CACHE, _resp_cache_key, result)
        return jsonify(result)
    except Exception as e:
        return jsonify(error=str(e)), 500


@_route("/api/etf-screen/tickers")
def etf_screen_tickers():
    """Return list of portfolio tickers for the quick-pick dropdown."""
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    conn.row_factory = __import__("sqlite3").Row
    rows = conn.execute(
        """SELECT ticker, description
           FROM all_account_info WHERE profile_id = ? ORDER BY ticker""",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify(tickers=[dict(r) for r in rows])


_COMPARER_SYMBOL_RE = re.compile(r"^[A-Z0-9.^=\-/]{1,20}$")


@_route("/api/etf-screen/dividends")
def etf_screen_dividends():
    """Full per-share dividend history for the comparer's dividend charts.

    Dividends (TTM) and the two dividend-growth views need the payments from
    before the charted window (a TTM value on its first day sums the prior
    year), which the window's own price download does not contain. Amounts are
    Yahoo's split-adjusted figures, the same basis the return traces use.
    """
    symbols = _app._comparer_symbols(request.args.get("tickers", ""))
    if not symbols:
        return jsonify(error="tickers is required"), 400
    series = {}
    for sym in symbols:
        dl_sym = _app._yahoo_symbol_for_ticker(sym)
        try:
            divs = _app._cached_yf_dividends(_app._yf_ticker(dl_sym), dl_sym)
        except Exception:
            divs = pd.Series(dtype=float)
        dates, amounts = [], []
        if divs is not None and len(divs):
            positive = divs[divs > 0].dropna().sort_index()
            for ts, amount in positive.items():
                try:
                    dates.append(pd.Timestamp(ts).strftime("%Y-%m-%d"))
                    amounts.append(round(float(amount), 6))
                except Exception:
                    continue
        series[sym] = {"dates": dates, "amounts": amounts}
    return jsonify(series=series, requested_symbols=symbols)


def _opportunity_allocations(args):
    """Repeated fund=TICKER:basis_points pairs avoid rounding fractional percentages."""
    pairs = args.getlist("fund")
    if not pairs:
        # Older clients send just the SPY percentage.
        spy = args.get("spy", "50")
        if not re.fullmatch(r"[0-9]{1,3}", spy) or int(spy) > 100:
            raise ValueError("SPY weight must be between 0 and 100.")
        return {"SPY": int(spy) * 100, "SCHD": 10000 - int(spy) * 100}
    if len(pairs) > 20:
        raise ValueError("Choose up to 20 funds.")
    allocations = {}
    for pair in pairs:
        ticker, _, amount = pair.partition(":")
        ticker = ticker.strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", ticker):
            raise ValueError("Enter a valid US ticker for each fund.")
        if ticker in allocations:
            raise ValueError(f"{ticker} appears more than once.")
        if not re.fullmatch(r"[0-9]{1,5}", amount) or int(amount) > 10000:
            raise ValueError("Each allocation must be between 0% and 100%.")
        allocations[ticker] = int(amount)
    if sum(allocations.values()) != 10000:
        raise ValueError("Allocations must total 100%.")
    return allocations


def _opportunity_quotes(raw, symbols):
    """Never substitute another fund's close when a requested symbol is absent."""
    quotes = {}
    for symbol in symbols:
        if isinstance(raw.columns, pd.MultiIndex):
            if symbol not in raw.columns.get_level_values(1):
                continue
            frame = raw.xs(symbol, axis=1, level=1)
        elif len(symbols) == 1:
            frame = raw
        else:
            continue
        if "Close" not in frame or "Dividends" not in frame:
            continue
        payouts = frame["Dividends"]
        if "Capital Gains" in frame:
            payouts = payouts + frame["Capital Gains"].fillna(0)
        quotes[symbol] = {
            day.date(): (float(price), float(dividend))
            for day, price, dividend in zip(frame.index, frame["Close"], payouts)
            if pd.notna(price) and pd.notna(dividend)
        }
    return quotes


@_route("/api/total-return/opportunity", methods=["GET"])
def opportunity_cost():
    import account_performance as ap
    from distribution_analysis import ESTIMATE_SOURCES

    try:
        allocations = _opportunity_allocations(request.args)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    aggregate, ids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        window = _account_window(
            conn, ids, aggregate, request.args.get("period", "1y").lower(),
            request.args.get("start_date"), request.args.get("end_date"), 2)
        if not window["available"]:
            return jsonify(window)
        points, flows = window["points"], window["flows"]
        first, last = points[0][0], points[-1][0]
        members = window["members"]
        income = conn.execute(
            f"""SELECT SUM(amount) FROM dividend_payments
                WHERE profile_id IN ({','.join('?' * len(members))})
                AND payment_date > ? AND payment_date <= ?
                AND LOWER(TRIM(COALESCE(source,''))) NOT IN ({','.join('?' * len(ESTIMATE_SOURCES))})""",
            [*members, first.isoformat(), last.isoformat(), *ESTIMATE_SOURCES],
        ).fetchone()[0]
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    finally:
        conn.close()

    sessions = [day.date() for day in pd.date_range(first, last)
                if _app.is_nyse_trading_day(day.date())]
    try:
        raw = _app._chunked_yf_download(
            list(allocations), start=first.isoformat(),
            end=(last + datetime.timedelta(days=1)).isoformat(),
            auto_adjust=False, actions=True, threads=False, group_by="column")
        quotes = _opportunity_quotes(raw, allocations)
    except Exception:
        return jsonify(available=False, message="Benchmark history could not load. Try again.")
    alternatives = {}
    portfolios = {symbol: {symbol: 1.0} for symbol in allocations}
    portfolios["Blend"] = {s: bp / 10000 for s, bp in allocations.items() if bp}
    for label, weights in portfolios.items():
        try:
            alternatives[label] = ap.replay_benchmark(
                points, flows, sessions, quotes, weights, request.args.get("reinvest") != "0")
        except ValueError as exc:
            alternatives[label] = dict(error=str(exc))
    return jsonify(available=True, start=first.isoformat(), end=last.isoformat(),
                   opening=points[0][1], observations=len(points), flows=len(flows),
                   net=sum(amount for _, amount in flows), review=len(window["review"]),
                   review_items=window["review"],
                   account=ap.opportunity_metrics(window["index"], points[-1][1], income),
                   allocations=allocations, alternatives=alternatives)



def _attribution_sums(conn, members, first, last):
    """Recorded amounts strictly inside the window, for the member accounts."""
    from distribution_analysis import ESTIMATE_SOURCES
    import option_trade_tracker

    marks = ",".join("?" * len(members))
    window = [first.isoformat(), last.isoformat()]

    def total(sql, args):
        value = conn.execute(sql, args).fetchone()[0]
        return float(value or 0.0)

    activity = f"""SELECT SUM(base_amount) FROM account_activity
                   WHERE profile_id IN ({marks}) AND activity_date > ? AND activity_date <= ?"""
    withholding = "LOWER(COALESCE(raw_type, '')) LIKE '%withhold%'"
    # Withholding is recorded either as an external flow (then it is already
    # among the window's flows) or as an expense; both are taxes withheld.
    taxes_flow = total(f"{activity} AND performance_treatment = 'EXTERNAL_FLOW' AND {withholding}",
                       [*members, *window])
    taxes_expense = total(f"{activity} AND performance_treatment = 'EXPENSE' AND {withholding}",
                          [*members, *window])
    fees = total(f"{activity} AND performance_treatment = 'EXPENSE' AND NOT {withholding}", [*members, *window])
    # Dividends come from the dividend ledger below; an activity row that is
    # also a dividend would count it twice.
    interest = total(f"{activity} AND performance_treatment = 'INCOME' "
                     "AND LOWER(COALESCE(raw_type, '')) NOT LIKE '%dividend%'", [*members, *window])
    sources = ",".join("?" * len(ESTIMATE_SOURCES))
    distributions = total(
        f"""SELECT SUM(amount) FROM dividend_payments
            WHERE profile_id IN ({marks}) AND payment_date > ? AND payment_date <= ?
              AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({sources})
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'""",
        [*members, *window, *ESTIMATE_SOURCES])
    try:
        trades = option_trade_tracker.load_trades(conn, members)
    except sqlite3.OperationalError:
        trades = []
    options = sum(
        float(event.get("amount") or 0)
        for trade in trades
        for event in trade.get("realized_events") or []
        if window[0] < str(event.get("date") or "")[:10] <= window[1]
    )
    return dict(taxes=taxes_flow + taxes_expense, taxes_flow=taxes_flow, fees=fees, interest=interest,
                distributions=distributions, options=options)


@_route("/api/total-return/attribution", methods=["GET"])
def performance_attribution():
    """Why the whole account's value changed over the selected range."""
    import account_performance as ap

    aggregate, ids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        window = _account_window(
            conn, ids, aggregate, request.args.get("period", "1y").lower(),
            request.args.get("start_date"), request.args.get("end_date"), 2)
        if not window["available"]:
            return jsonify(window)
        points, flows = window["points"], window["flows"]
        first, last = points[0][0], points[-1][0]
        sums = _attribution_sums(conn, window["members"], first, last)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    finally:
        conn.close()

    # Withheld taxes are recorded as external flows too; keep them on their
    # own line rather than among the withdrawals.
    deposits = sum(value for _, value in flows if value > 0)
    withdrawals = sum(value for _, value in flows if value < 0) - sums.pop("taxes_flow")
    result = ap.attribution_lines(points[0][1], points[-1][1], {
        "deposits": deposits,
        "withdrawals": withdrawals,
        **sums,
    })
    return jsonify(
        available=True,
        start=first.isoformat(),
        end=last.isoformat(),
        period_label=window["base"].get("period_label"),
        requested_start=window["base"].get("requested_start"),
        observations=len(points),
        flows=len(flows),
        review=len(window["review"]),
        review_items=window["review"],
        **result,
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
