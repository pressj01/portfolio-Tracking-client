"""4-Quadrant regime engine: FRED scoring, Markov projections, bands, backtest

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd
import time

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── 4-Quadrant Regime & Markov Chain ──────────────────────────────────────────

# FRED series configuration for regime classification
# transform: "roc_3m" = 3-month rate-of-change then Z-score; "level" = Z-score raw value
# Growth uses DIRECTION transforms (is growth accelerating or decelerating?),
# not levels. A level Z-score compares today with the 2000+ average, so a 4.1%
# unemployment rate scores as "strong growth" next to 2009/2020 even while it
# is rising. The quadrant framework asks about the rate of change, so:
#   "yoy_accel"  = YoY % change now minus YoY % change 3 months ago (pp)
#   "chg_3m"     = change in the raw value over 3 months (e.g. unemployment pp)
#   "ma4_roc_13w"= % change of the 4-week average over 13 weeks (weekly series)
#   "chg_13w"    = change in the weekly (Friday) value over 13 weeks (daily series)
#   "roc_13w"    = % change in the weekly (Friday) value over 13 weeks
# Inflation uses the same direction transforms: CPI/Core CPI YoY acceleration
# set the quadrant; the 13-week change in 10Y breakevens and the 13-week %
# change in Brent crude and retail gasoline are leading signals for the forecast.
# Direction transforms are scored from zero with a robust spread, so the Z is
# positive only while accelerating and the 2020 spike does not flatten every
# other reading toward zero (see _fred_z_basis).
# invert: True = negate Z-score (higher raw value = worse for that category)
FRED_SERIES_CONFIG = {
    # Growth indicators (direction-based)
    "Industrial Production": {"id": "INDPRO",        "category": "growth",    "transform": "yoy_accel"},
    "Housing Starts":        {"id": "HOUST",         "category": "growth",    "transform": "yoy_accel"},
    "Nonfarm Payrolls":      {"id": "PAYEMS",        "category": "growth",    "transform": "yoy_accel"},
    "Jobless Claims":        {"id": "ICSA",          "category": "growth",    "transform": "ma4_roc_13w", "invert": True},
    "Unemployment Rate":     {"id": "UNRATE",        "category": "growth",    "transform": "chg_3m", "invert": True},
    # Inflation indicators (direction-based, same idea as growth)
    "CPI":                   {"id": "CPIAUCSL",      "category": "inflation", "transform": "yoy_accel"},
    "Core CPI":              {"id": "CPILFESL",      "category": "inflation", "transform": "yoy_accel"},
    # Leading inflation signals: market prices that move BEFORE measured CPI.
    # They are shown and tilt the forecast, but do not set the current
    # quadrant — the quadrant is defined by realized growth and inflation.
    # (Gasoline is also a CPI component and breakevens track oil, so counting
    # them in the headline would triple-count energy.)
    "Breakeven Inflation":   {"id": "T10YIE",        "category": "inflation_leading", "transform": "chg_13w"},
    "Brent Crude":           {"id": "DCOILBRENTEU",  "category": "inflation_leading", "transform": "roc_13w"},
    "Retail Gasoline":       {"id": "GASREGW",       "category": "inflation_leading", "transform": "roc_13w"},
    # Financial conditions
    "HY Credit Spread":     {"id": "BAMLH0A0HYM2",  "category": "financial", "transform": "level", "invert": True},
    "Yield Curve (10Y-2Y)":  {"id": "T10Y2Y",       "category": "financial", "transform": "level"},
    # Sentiment
    "Consumer Sentiment":    {"id": "UMCSENT",       "category": "sentiment", "transform": "level"},
}

FRED_DIRECTION_TRANSFORMS = ("yoy_accel", "chg_3m", "ma4_roc_13w", "chg_13w", "roc_13w")


def _fred_z_basis(series, transform):
    """(center, spread) a FRED signal's Z-score is measured from.

    A direction signal is itself a change, so it is measured from zero: its Z
    is positive only when the series is accelerating, matching the card's
    Accelerating/Decelerating label. Measured from its historical median, a
    slowdown smaller than usual scored positive and the quadrant said growth
    was up while the card said Decelerating. The spread is a robust one
    (median absolute size, scaled like a standard deviation) so the 2020 spike
    does not flatten every other reading toward zero.
    """
    if transform in FRED_DIRECTION_TRANSFORMS:
        mad = float(series.abs().median())
        spread = 1.4826 * mad if mad > 0 else float(series.pow(2).mean()) ** 0.5
        return 0.0, spread
    return float(series.mean()), float(series.std())


def _fred_signal_series(df, transform):
    """(signal, base) for a FRED series: the scored signal, and the
    underlying value on the same dates (None when the signal is the value)."""
    base = None
    if transform == "roc_3m":
        series = (df["value"].pct_change(3) * 100).dropna()
    elif transform == "yoy_accel":
        base = df["value"].pct_change(12) * 100
        series = base.diff(3).dropna()
    elif transform == "chg_3m":
        base = df["value"]
        series = base.diff(3).dropna()
    elif transform == "ma4_roc_13w":
        base = df["value"].rolling(4).mean()
        series = (base.pct_change(13) * 100).dropna()
    elif transform in ("chg_13w", "roc_13w"):
        base = df["value"].resample("W-FRI").last().dropna()
        series = (base.diff(13) if transform == "chg_13w"
                  else base.pct_change(13) * 100).dropna()
    else:
        series = df["value"].dropna()
    return series, base


def _fred_monthly_hist_z(series, cfg, mean_val, std_val):
    """Monthly Z history of one signal, scored like the headline card."""
    hz = (series - mean_val) / std_val if std_val > 0 else series * 0.0
    if cfg["transform"] in FRED_DIRECTION_TRANSFORMS:
        hz = hz.clip(-4.0, 4.0)
    if cfg.get("invert"):
        hz = -hz
    # One value per calendar month (weekly claims: last week of the month) so
    # monthly and weekly series line up.
    return hz.groupby(hz.index.to_period("M")).last()


def _fred_classify(g, inf):
    if g > 0 and inf <= 0:
        return 1  # Goldilocks
    if g > 0 and inf > 0:
        return 2  # Reflation
    if g <= 0 and inf > 0:
        return 3  # Stagflation
    return 4      # Deflation


def _fred_composite_history(fred_hist_z):
    """Monthly growth/inflation composites and quadrants, or None.

    A month counts only when most growth inputs and all inflation inputs have
    a reading for it, so the latest partial month is left out.
    """
    if not fred_hist_z.get("growth") or not fred_hist_z.get("inflation"):
        return None, None
    g_df = pd.DataFrame(fred_hist_z["growth"])
    i_df = pd.DataFrame(fred_hist_z["inflation"])
    g_min = max(1, len(g_df.columns) - 2)
    i_min = len(i_df.columns)
    g_comp = g_df.mean(axis=1).where(g_df.count(axis=1) >= g_min)
    i_comp = i_df.mean(axis=1).where(i_df.count(axis=1) >= i_min)
    fred_hist = pd.DataFrame({"g": g_comp, "i": i_comp}).dropna().sort_index()
    if not len(fred_hist):
        return None, None
    quads = [_fred_classify(g, i) for g, i in zip(fred_hist["g"], fred_hist["i"])]
    history = {
        "months": [str(p) for p in fred_hist.index],
        "growth": [round(float(v), 3) for v in fred_hist["g"]],
        "inflation": [round(float(v), 3) for v in fred_hist["i"]],
        "quadrants": quads,
    }
    return history, fred_hist


def _fetch_fred_series_first_release(series_id, api_key, start="2000-01-01"):
    """A FRED series as each observation was FIRST published (ALFRED).

    ``output_type=4`` returns one row per observation date holding its
    initial-release value. Series that are never revised (market prices,
    for example) come back the same as the current data.
    """
    import requests as _req
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": start,
        "sort_order": "asc",
        "realtime_start": "1776-07-04",
        "realtime_end": "9999-12-31",
        "output_type": 4,
    }
    r = _req.get(url, params=params, timeout=30)
    r.raise_for_status()
    obs = r.json().get("observations", [])
    records = []
    for o in obs:
        # Initial-release rows carry the value under "value"; some ALFRED
        # responses name it after the series and vintage instead.
        val = o.get("value")
        if val is None:
            val = next((v for k, v in o.items() if k.startswith(series_id)), None)
        if val in (None, "."):
            continue
        records.append((o["date"], val))
    df = pd.DataFrame(records, columns=["date", "value"])
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = df["value"].astype(float)
    df = df[~df["date"].duplicated(keep="first")]
    return df.set_index("date")


def _fred_history_from_dfs(fred_dfs):
    """Monthly FRED composite quadrant history from fetched series, scored
    exactly as the headline does (same transforms, Z basis and composites)."""
    fred_hist_z = {"growth": {}, "inflation": {}}
    for name, df in fred_dfs.items():
        cfg = FRED_SERIES_CONFIG[name]
        if cfg["category"] not in fred_hist_z or df is None or df.empty:
            continue
        series, _ = _fred_signal_series(df, cfg["transform"])
        if series.empty:
            continue
        mean_val, std_val = _fred_z_basis(series, cfg["transform"])
        fred_hist_z[cfg["category"]][name] = _fred_monthly_hist_z(series, cfg, mean_val, std_val)
    history, _ = _fred_composite_history(fred_hist_z)
    return history


@_route("/api/macro/quadrant", methods=["POST"])
def macro_quadrant():
    """4-quadrant regime classification with Markov transition matrix.

    Uses FRED economic data (CPI, Industrial Production, Housing Starts)
    for current-state Z-score classification, and market proxies
    (SPY, XLI, TIP, IEF) for the historical weekly transition matrix.
    """
    import numpy as np
    import yfinance as yf

    now = time.time()
    fred_key = _app.fred_provider.active_key()
    fred_key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
    if (
        _app._quadrant_cache["data"]
        and _app._quadrant_cache.get("fred_key_hash") == fred_key_hash
        and (now - _app._quadrant_cache["timestamp"]) < _app._quadrant_cache["ttl"]
    ):
        return jsonify(_app._quadrant_cache["data"])

    try:
        # ── A. FRED economic data for current classification ──────────────
        from concurrent.futures import ThreadPoolExecutor, as_completed
        fred_ok = bool(fred_key)
        fred_key_required = not bool(fred_key)
        fred_indicators = {}
        # Monthly Z-score history per growth/inflation indicator, scored the
        # same way as the headline, for the FRED quadrant map.
        fred_hist_z = {"growth": {}, "inflation": {}}
        try:
            if not fred_key:
                raise ValueError("A validated FRED API key is required.")
            # Fetch all series in parallel for speed
            fred_dfs = {}
            with ThreadPoolExecutor(max_workers=6) as pool:
                futures = {
                    pool.submit(_app._fetch_fred_series, cfg["id"], fred_key): name
                    for name, cfg in FRED_SERIES_CONFIG.items()
                }
                for future in as_completed(futures):
                    name = futures[future]
                    try:
                        fred_dfs[name] = future.result()
                    except Exception:
                        pass  # Skip failed series, continue with the rest

            if len(fred_dfs) < 3:
                raise ValueError("Too few FRED series returned")

            direction_transforms = FRED_DIRECTION_TRANSFORMS
            for name, df in fred_dfs.items():
                cfg = FRED_SERIES_CONFIG[name]
                transform = cfg["transform"]
                # `series` is the scored signal; `base` holds the underlying
                # value on the same dates so current and previous readings
                # are displayed in identical units.
                series, base = _fred_signal_series(df, transform)

                def _fmt_reading(pos, _t=transform, _s=series, _b=base, _n=name):
                    sig = float(_s.iloc[pos])
                    b = float(_b.loc[_s.index[pos]]) if _b is not None else None
                    if _t == "roc_3m":
                        return f"{sig:.2f}% (3m ROC)"
                    if _t == "yoy_accel":
                        return f"{b:.2f}% YoY ({sig:+.2f}pp 3m)"
                    if _t == "chg_3m":
                        return f"{b:.2f} ({sig:+.2f} 3m)"
                    if _t == "ma4_roc_13w":
                        return f"{b:,.0f} 4wk avg ({sig:+.1f}% 13w)"
                    if _t == "chg_13w":
                        return f"{b:.2f} ({sig:+.2f} 13w)"
                    if _t == "roc_13w":
                        return f"${b:.2f} ({sig:+.1f}% 13w)"
                    if _n == "Jobless Claims":
                        return f"{sig:,.0f}"
                    if _n == "Nonfarm Payrolls":
                        return f"{sig:,.0f}K"
                    return f"{sig:.2f}"

                latest_val = float(series.iloc[-1])
                display_val = _fmt_reading(-1)

                # Direction signals are measured from zero with a robust
                # spread; levels from their mean (see _fred_z_basis).
                mean_val, std_val = _fred_z_basis(series, transform)
                z = (latest_val - mean_val) / std_val if std_val > 0 else 0.0

                # Previous value and Z-score for trend comparison
                prev_val = float(series.iloc[-2]) if len(series) >= 2 else latest_val
                prev_z = (prev_val - mean_val) / std_val if std_val > 0 else 0.0

                if transform in direction_transforms:
                    z = max(-4.0, min(4.0, z))
                    prev_z = max(-4.0, min(4.0, prev_z))

                # Invert Z-score for indicators where higher = worse
                if cfg.get("invert"):
                    z = -z
                    prev_z = -prev_z

                if cfg["category"] in fred_hist_z:
                    fred_hist_z[cfg["category"]][name] = _fred_monthly_hist_z(series, cfg, mean_val, std_val)

                extremity = ("Extreme" if abs(z) > 2 else
                             "Elevated" if abs(z) > 1 else "Normal")

                # Previous reading in exactly the same format as the current one
                prev_display = _fmt_reading(-2) if len(series) >= 2 else display_val

                # Direction logic
                raw_change = latest_val - prev_val
                if transform == "roc_3m":
                    direction = "Rising" if latest_val > 0 else "Falling"
                elif transform in direction_transforms:
                    # The signal itself is a change: its sign is the direction.
                    if cfg.get("invert"):
                        direction = "Improving" if latest_val < 0 else ("Worsening" if latest_val > 0 else "Stable")
                    else:
                        direction = "Accelerating" if latest_val > 0 else ("Decelerating" if latest_val < 0 else "Stable")
                else:
                    if cfg.get("invert"):
                        direction = "Improving" if raw_change < 0 else ("Worsening" if raw_change > 0 else "Stable")
                    else:
                        direction = "Rising" if raw_change > 0 else ("Falling" if raw_change < 0 else "Stable")

                fred_indicators[name] = {
                    "current_value": display_val,
                    "previous_value": prev_display,
                    "previous_date": series.index[-2].strftime("%Y-%m-%d") if len(series) >= 2 else None,
                    "z_score": round(z, 2),
                    "previous_z": round(prev_z, 2),
                    "z_change": round(z - prev_z, 2),
                    "extremity": extremity,
                    "direction": direction,
                    "latest_date": df.index[-1].strftime("%Y-%m-%d"),
                    "history_mean": round(mean_val, 2),
                    "history_std": round(std_val, 2),
                    "category": cfg["category"],
                }

            # Composite Z-scores — average all available indicators per category
            growth_zs = [v["z_score"] for v in fred_indicators.values() if v["category"] == "growth"]
            inflation_zs = [v["z_score"] for v in fred_indicators.values() if v["category"] == "inflation"]
            fred_growth_z = round(sum(growth_zs) / len(growth_zs), 2) if growth_zs else None
            fred_inflation_z = round(sum(inflation_zs) / len(inflation_zs), 2) if inflation_zs else None
            leading_zs = [v["z_score"] for v in fred_indicators.values() if v["category"] == "inflation_leading"]
            fred_inflation_leading_z = round(sum(leading_zs) / len(leading_zs), 2) if leading_zs else None

        except Exception:
            fred_ok = False
            fred_growth_z = None
            fred_inflation_z = None
            fred_inflation_leading_z = None

        # ── B. Market proxy data for historical transition matrix ─────────
        # 20y window: TIP launched 2003-12 and IEF 2002-07, so ~2005 is the
        # earliest all four tickers overlap. ~1,000 weekly observations vs
        # the prior 260 — gives the rare quadrants (especially stagflation
        # 2022, deflation 2008/2020) actual representation in the matrix.
        tickers = ["SPY", "XLI", "TIP", "IEF"]
        raw = _app._chunked_yf_download(tickers, period="20y", auto_adjust=True, progress=False)
        close = raw["Close"].dropna(how="all")

        # Resample to weekly (Friday close) for noise reduction
        weekly = close.resample("W-FRI").last().dropna()

        # Market-proxy axes (13-week lookback = ~1 quarter)
        spy_mom = weekly["SPY"].pct_change(13) * 100
        xli_mom = weekly["XLI"].pct_change(13) * 100
        mkt_growth_score = (spy_mom + xli_mom) / 2

        inflation_spread = weekly["TIP"] / weekly["IEF"]
        mkt_inflation_score = inflation_spread.pct_change(13) * 100

        # ── C. Classify each historical week (market proxies for history) ──
        def classify(g, inf):
            if g > 0 and inf <= 0:
                return 1  # Goldilocks
            if g > 0 and inf > 0:
                return 2  # Reflation
            if g <= 0 and inf > 0:
                return 3  # Stagflation
            return 4      # Deflation

        valid = mkt_growth_score.notna() & mkt_inflation_score.notna()
        dates = mkt_growth_score[valid].index
        g_vals = mkt_growth_score[valid].values
        i_vals = mkt_inflation_score[valid].values
        regimes = [classify(g, i) for g, i in zip(g_vals, i_vals)]

        # ── D. Current quadrant: keep FRED as the macro "now" view, but anchor
        # the Markov engine to the market-proxy state it was trained on.
        market_current_quad = regimes[-1] if regimes else 2
        market_current_growth = round(float(g_vals[-1]), 4) if len(g_vals) else 0
        market_current_inflation = round(float(i_vals[-1]), 4) if len(i_vals) else 0

        if fred_ok and fred_growth_z is not None:
            current_quad = classify(fred_growth_z, fred_inflation_z)
            current_growth = fred_growth_z
            current_inflation = fred_inflation_z
            classification_source = "FRED"
        else:
            current_quad = market_current_quad
            current_growth = market_current_growth
            current_inflation = market_current_inflation
            classification_source = "Market Proxy"

        transition_anchor_quad = market_current_quad
        states_aligned = current_quad == transition_anchor_quad

        # ── D2. FRED composite history for the economic-data quadrant map ──
        # A month counts only when most growth inputs and all inflation inputs
        # have a reading for it, so the latest partial month is left out; the
        # page plots today's headline separately as the NOW point.
        fred_history = None
        fred_market_agreement = None
        if fred_ok and fred_hist_z["growth"] and fred_hist_z["inflation"]:
            fred_history, fred_hist = _fred_composite_history(fred_hist_z)
            if fred_history:
                fred_hist_quads = fred_history["quadrants"]
                # How often the two views agreed: market quadrant in the last
                # week of each month vs that month's FRED quadrant.
                mkt_monthly = pd.Series(regimes, index=dates).groupby(dates.to_period("M")).last()
                fred_monthly = pd.Series(fred_hist_quads, index=fred_hist.index)
                both = pd.concat([fred_monthly.rename("fred"), mkt_monthly.rename("mkt")], axis=1).dropna()
                if len(both):
                    fred_market_agreement = {
                        "months": int(len(both)),
                        "agree_pct": round(float((both["fred"] == both["mkt"]).mean() * 100), 1),
                        "since": str(both.index[0]),
                    }

        if len(regimes) < 2:
            return jsonify({"error": "Insufficient data for transition matrix"}), 502

        # Step 4: Persist to regime_history (with soft-prob distribution).
        # Sigmoid scale = ~half a std of each axis — fuzzy at the boundary,
        # crisp far from zero.
        g_scale_soft = max(float(np.std(g_vals)) * 0.5, 1e-6)
        i_scale_soft = max(float(np.std(i_vals)) * 0.5, 1e-6)
        conn = _app.get_connection()
        for idx in range(len(dates)):
            d_str = dates[idx].strftime("%Y-%m-%d")
            g_dir = "up" if g_vals[idx] > 0 else "down"
            i_dir = "up" if i_vals[idx] > 0 else "down"
            soft = _app._classify_soft(float(g_vals[idx]), float(i_vals[idx]),
                                  g_scale_soft, i_scale_soft)
            conn.execute(
                """INSERT OR REPLACE INTO regime_history
                   (date, quadrant, growth_score, inflation_score,
                    growth_direction, inflation_direction,
                    prob_q1, prob_q2, prob_q3, prob_q4)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (d_str, regimes[idx],
                 round(float(g_vals[idx]), 4),
                 round(float(i_vals[idx]), 4),
                 g_dir, i_dir,
                 round(soft[0], 6), round(soft[1], 6),
                 round(soft[2], 6), round(soft[3], 6)),
            )
        conn.commit()
        conn.close()

        # Step 5: Compute 4x4 transition matrix
        transition_counts = np.zeros((4, 4), dtype=int)
        for idx in range(len(regimes) - 1):
            fr = regimes[idx] - 1
            to = regimes[idx + 1] - 1
            transition_counts[fr][to] += 1

        smoothing_alpha = 0.35
        smoothed_counts = transition_counts.astype(float) + smoothing_alpha
        row_sums = smoothed_counts.sum(axis=1, keepdims=True)
        row_sums[row_sums == 0] = 1
        transition_matrix = (smoothed_counts / row_sums).tolist()

        # Step 5b: Compute CONDITIONAL transition matrix
        # The static matrix treats all weeks in a quadrant equally.
        # We improve it by computing transitions only from weeks whose
        # momentum conditions resemble the current state.
        #
        # For the current row, we filter historical transitions to those
        # where growth and inflation momentum were trending in the same
        # direction as now (both decelerating, both near boundary, etc.)

        # Filter: historical weeks in the transition anchor state whose 4-week
        # growth or inflation momentum went the same way as now (shared with
        # the Band check replay, regime_replay.conditional_anchor_row).
        import regime_replay as _rr
        static_anchor_row = np.array(transition_matrix[transition_anchor_quad - 1], dtype=float)
        conditional_row, cond_total, conditional_weight = _rr.conditional_anchor_row(
            regimes, g_vals, i_vals, len(regimes) - 1, static_anchor_row)
        use_conditional = cond_total > 0

        # Further adjust conditional row using FRED growth MOMENTUM.
        # The growth Z is direction-based (accelerating > 0, decelerating < 0),
        # so a strong reading argues for the market-proxy state moving toward
        # the matching growth side — momentum, not mean reversion.
        adjusted_row = list(conditional_row)
        if fred_ok and fred_growth_z is not None:
            if fred_growth_z < -1.0 and transition_anchor_quad in (1, 2):
                # Macro growth decelerating while markets still price growth-UP
                # → risk of the growth-DOWN counterpart (Q1→Q4, Q2→Q3).
                momentum_strength = min((abs(fred_growth_z) - 1.0) * 0.15, 0.25)
                adjusted_row[transition_anchor_quad - 1] -= momentum_strength
                if transition_anchor_quad == 2:  # Reflation
                    adjusted_row[2] += momentum_strength * 0.75  # Q3
                    adjusted_row[3] += momentum_strength * 0.25  # Q4
                else:  # Goldilocks
                    adjusted_row[3] += momentum_strength * 0.75  # Q4
                    adjusted_row[2] += momentum_strength * 0.25  # Q3

            if fred_inflation_z is not None and fred_inflation_z < -1.0 and transition_anchor_quad in (2, 3):
                # Macro inflation decelerating while markets price inflation-UP
                # → risk of the inflation-DOWN counterpart (Q2→Q1, Q3→Q4).
                momentum_strength = min((abs(fred_inflation_z) - 1.0) * 0.15, 0.25)
                adjusted_row[transition_anchor_quad - 1] -= momentum_strength
                if transition_anchor_quad == 2:
                    adjusted_row[0] += momentum_strength  # Q1
                else:
                    adjusted_row[3] += momentum_strength  # Q4

            if fred_inflation_z is not None and fred_inflation_z > 1.0 and transition_anchor_quad in (1, 4):
                # Macro inflation accelerating while markets price inflation-DOWN
                # → risk of the inflation-UP counterpart (Q1→Q2, Q4→Q3).
                reversion_strength = min((fred_inflation_z - 1.0) * 0.15, 0.25)
                if transition_anchor_quad == 1:
                    adjusted_row[transition_anchor_quad - 1] -= reversion_strength
                    adjusted_row[1] += reversion_strength  # Q2
                elif transition_anchor_quad == 4:
                    adjusted_row[transition_anchor_quad - 1] -= reversion_strength
                    adjusted_row[2] += reversion_strength  # Q3

            if fred_growth_z > 1.0 and transition_anchor_quad in (3, 4):
                # Macro growth re-accelerating while markets price growth-DOWN
                # → chance of recovery to the growth-UP counterpart.
                momentum_strength = min((fred_growth_z - 1.0) * 0.15, 0.25)
                if transition_anchor_quad == 3:
                    adjusted_row[transition_anchor_quad - 1] -= momentum_strength
                    adjusted_row[1] += momentum_strength  # Q2
                elif transition_anchor_quad == 4:
                    adjusted_row[transition_anchor_quad - 1] -= momentum_strength
                    adjusted_row[0] += momentum_strength  # Q1

        # ── Leading inflation signals (breakevens, Brent, gasoline) ──
        # These move before measured CPI. When they point against the
        # market-proxy state's inflation side, tilt toward the counterpart.
        # The threshold is lower than for single indicators because this is
        # an average of three, which shrinks its spread.
        lead_z = fred_inflation_leading_z if fred_ok else None
        if lead_z is not None:
            if lead_z < -0.75 and transition_anchor_quad in (2, 3):
                lead_strength = min((abs(lead_z) - 0.75) * 0.15, 0.20)
                adjusted_row[transition_anchor_quad - 1] -= lead_strength
                adjusted_row[0 if transition_anchor_quad == 2 else 3] += lead_strength  # Q1 / Q4
            elif lead_z > 0.75 and transition_anchor_quad in (1, 4):
                lead_strength = min((lead_z - 0.75) * 0.15, 0.20)
                adjusted_row[transition_anchor_quad - 1] -= lead_strength
                adjusted_row[1 if transition_anchor_quad == 1 else 2] += lead_strength  # Q2 / Q3

        # ── Financial conditions adjustments ──
        # HY credit spreads widening → stress building → favor downside quadrants
        hy_z = fred_indicators.get("HY Credit Spread", {}).get("z_score")
        if hy_z is not None and hy_z < -1.0:
            # Inverted Z: negative = spreads widening = stress
            stress_strength = min((abs(hy_z) - 1.0) * 0.12, 0.20)
            if transition_anchor_quad in (1, 2):
                # Growth-UP quads → risk of moving to growth-DOWN
                if fred_inflation_z is not None and fred_inflation_z > 0.5:
                    # Inflation still accelerating → Stagflation risk
                    adjusted_row[transition_anchor_quad - 1] -= stress_strength
                    adjusted_row[2] += stress_strength * 0.7   # Q3 Stagflation
                    adjusted_row[3] += stress_strength * 0.3   # Q4 Deflation
                else:
                    # Inflation flat/decelerating → Deflation risk
                    adjusted_row[transition_anchor_quad - 1] -= stress_strength
                    adjusted_row[3] += stress_strength * 0.7   # Q4 Deflation
                    adjusted_row[2] += stress_strength * 0.3   # Q3 Stagflation

        # Yield curve inversion → recession signal → favor deflation/stagflation
        yc_z = fred_indicators.get("Yield Curve (10Y-2Y)", {}).get("z_score")
        if yc_z is not None and yc_z < -1.0:
            # Deeply inverted/flat curve
            yc_strength = min((abs(yc_z) - 1.0) * 0.10, 0.15)
            if transition_anchor_quad in (1, 2):
                adjusted_row[transition_anchor_quad - 1] -= yc_strength
                adjusted_row[3] += yc_strength * 0.6   # Q4 Deflation
                adjusted_row[2] += yc_strength * 0.4   # Q3 Stagflation

        # ── Sentiment adjustments ──
        # Consumer sentiment deeply depressed → economic weakness ahead
        sent_z = fred_indicators.get("Consumer Sentiment", {}).get("z_score")
        if sent_z is not None and sent_z < -1.0:
            # Depressed sentiment → headwind for growth-UP quadrants
            sent_strength = min((abs(sent_z) - 1.0) * 0.10, 0.20)
            if transition_anchor_quad in (1, 2):
                adjusted_row[transition_anchor_quad - 1] -= sent_strength
                if fred_inflation_z is not None and fred_inflation_z > 0.5:
                    # Weak sentiment + accelerating inflation → Stagflation
                    adjusted_row[2] += sent_strength * 0.65  # Q3 Stagflation
                    adjusted_row[3] += sent_strength * 0.35  # Q4 Deflation
                else:
                    adjusted_row[3] += sent_strength * 0.65  # Q4 Deflation
                    adjusted_row[2] += sent_strength * 0.35  # Q3 Stagflation
            elif transition_anchor_quad == 3:
                # Already in Stagflation with bad sentiment → more sticky
                adjusted_row[transition_anchor_quad - 1] += sent_strength * 0.3
                adjusted_row[0] -= sent_strength * 0.15  # Less likely to escape to Q1
                adjusted_row[1] -= sent_strength * 0.15  # Less likely to escape to Q2

        # ── Combined stress signal ──
        # When multiple stress indicators align, amplify the shift
        stress_count = sum(1 for z_val in [hy_z, yc_z, sent_z]
                           if z_val is not None and z_val < -1.0)
        if stress_count >= 2 and transition_anchor_quad in (1, 2):
            # Multiple stress signals → additional shift away from growth-UP
            combo_strength = 0.05 * stress_count
            adjusted_row[transition_anchor_quad - 1] -= combo_strength
            adjusted_row[2] += combo_strength * 0.5   # Q3
            adjusted_row[3] += combo_strength * 0.5   # Q4

        # Clamp to [0, 1] and renormalize
        adjusted_row = [max(0.0, v) for v in adjusted_row]
        adj_sum = sum(adjusted_row)
        if adj_sum > 0:
            adjusted_row = [v / adj_sum for v in adjusted_row]

        # Build the adjusted transition matrix (only current row is modified)
        adjusted_matrix = [list(r) for r in transition_matrix]
        adjusted_matrix[transition_anchor_quad - 1] = adjusted_row

        # Step 6: Forward projections via week-by-week iteration with a
        # decaying blend toward the static Markov baseline. The heuristic
        # adjustments encode FRED Z-scores, credit-spread stress and
        # sentiment — signals with an economic shelf-life of weeks, not a
        # quarter. Compounding the same tilted matrix 13 times (the old
        # matrix_power approach) over-extrapolated those signals and was
        # the main suspect behind the poor 4/8-week Brier.
        #
        # alpha(n) = exp(-(n-1)/tau):  n=1 → 1.00, n=4 → 0.55, n=13 → 0.09
        horizons = [(1, "1_week"), (2, "2_week"),
                    (4, "4_week"), (8, "8_week"),
                    (13, "13_week")]
        adjustment_decay_tau = 5.0  # weeks
        projections = _rr.point_projections(
            transition_matrix, adjusted_matrix, transition_anchor_quad, horizons, adjustment_decay_tau)

        # Step 6b: 95% credible bands around the projections. Rows of P get a
        # Dirichlet posterior on counts scaled down for the 13-week label
        # overlap (L = 2, bootstrap-calibrated in regime_uncertainty); the
        # same tilt and decaying blend run per draw. Additive:
        # `projections` above is untouched (Brier logging reads it).
        projection_bands = None
        projection_bands_meta = None
        try:
            import regime_uncertainty as _ru
            projection_bands, projection_bands_meta = _ru.projection_bands(
                transition_counts,
                anchor=transition_anchor_quad - 1,
                adjusted_row=adjusted_row,
                horizons=horizons,
                alpha=smoothing_alpha,
                decay_tau=adjustment_decay_tau,
            )
        except Exception:
            _app.app.logger.exception("Regime projection bands failed")

        # Step 6c: long-run share of each quad and typical stay, with bands,
        # from the same (untilted) posterior, plus observed spell lengths.
        long_run = None
        try:
            import regime_uncertainty as _ru
            long_run = _ru.long_run_stats(
                transition_counts,
                states=[r - 1 for r in regimes],
                alpha=smoothing_alpha,
            )
        except Exception:
            _app.app.logger.exception("Regime long-run stats failed")

        # Step 7: Confidence = adjusted self-transition probability
        confidence = round(adjusted_row[transition_anchor_quad - 1] * 100, 1)

        # Step 8: Regime duration stats
        regime_counts = {1: 0, 2: 0, 3: 0, 4: 0}
        for r in regimes:
            regime_counts[r] += 1
        total_obs = len(regimes)

        # Step 9: Momentum trend analysis & narrative interpretation
        g_now = float(g_vals[-1])
        i_now = float(i_vals[-1])
        # Short-term momentum (4-week change in the market proxy scores)
        g_4w_ago = float(g_vals[-5]) if len(g_vals) >= 5 else g_now
        i_4w_ago = float(i_vals[-5]) if len(i_vals) >= 5 else i_now
        g_delta = g_now - g_4w_ago
        i_delta = i_now - i_4w_ago
        g_accel = "accelerating" if g_delta > 0.3 else "decelerating" if g_delta < -0.3 else "stable"
        i_accel = "accelerating" if i_delta > 0.3 else "decelerating" if i_delta < -0.3 else "stable"

        # Find primary risk transition (highest prob excluding self)
        # Use the adjusted (conditional) row, not the static one
        row = adjusted_row
        risk_probs = [(q + 1, row[q]) for q in range(4) if q != transition_anchor_quad - 1]
        risk_probs.sort(key=lambda x: -x[1])
        primary_risk_quad = risk_probs[0][0]
        primary_risk_pct = round(risk_probs[0][1] * 100, 1)
        primary_risk_name = _app.QUADRANT_NAMES[primary_risk_quad]

        # Determine regime change flag — factor in FRED Z-score extremity
        self_prob = confidence
        # If FRED data shows extreme readings, downgrade the flag
        fred_extreme_count = 0
        if fred_ok:
            for fi in fred_indicators.values():
                if fi["extremity"] == "Extreme":
                    fred_extreme_count += 1

        if fred_extreme_count >= 2:
            # Multiple extreme Z-scores override market-based confidence
            regime_flag = "RED"
            regime_flag_text = (
                f"Regime Change IMMINENT. {fred_extreme_count} FRED indicators "
                f"at Extreme Z-scores — historical mean reversion is likely."
            )
        elif fred_extreme_count == 1 or self_prob < 40:
            regime_flag = "YELLOW" if self_prob >= 40 else "RED"
            extreme_name = next(
                (n for n, fi in fred_indicators.items() if fi["extremity"] == "Extreme"),
                None,
            ) if fred_ok else None
            if extreme_name and self_prob >= 40:
                regime_flag_text = (
                    f"Regime Change POSSIBLE. {extreme_name} is at Extreme "
                    f"Z-score ({fred_indicators[extreme_name]['z_score']:.2f}) "
                    f"— mean reversion pressure building."
                )
            elif self_prob < 40:
                regime_flag_text = "Regime Change IMMINENT. Current quadrant hold probability is low."
            else:
                regime_flag_text = "Regime Change POSSIBLE. Transition probabilities are elevated."
        elif self_prob < 60:
            regime_flag = "YELLOW"
            regime_flag_text = "Regime Change POSSIBLE. Transition probabilities are elevated."
        else:
            regime_flag = "GREEN"
            regime_flag_text = "Regime is STABLE. High probability of remaining in current quadrant."

        # The badge names the headline (FRED) quadrant. When market prices
        # already sit in a different quadrant, the headline is at risk even if
        # the market state itself is sticky, so never call it STABLE.
        if not states_aligned and regime_flag == "GREEN":
            regime_flag = "YELLOW"
            regime_flag_text = (
                f"Regime Change POSSIBLE. Economic data shows Q{current_quad} "
                f"({_app.QUADRANT_NAMES[current_quad]}) but market prices are in "
                f"Q{transition_anchor_quad} ({_app.QUADRANT_NAMES[transition_anchor_quad]})."
            )

        # Build narrative about likely direction
        direction_parts = []

        if classification_source == "FRED" and not states_aligned:
            direction_parts.append(
                f"Current FRED macro classification is Q{current_quad} "
                f"({_app.QUADRANT_NAMES[current_quad]}), while the transition engine is "
                f"anchored to market proxy Q{transition_anchor_quad} "
                f"({_app.QUADRANT_NAMES[transition_anchor_quad]}) for consistency with "
                f"the historical Markov training data."
            )

        # Lead with FRED Z-score analysis when available
        if fred_ok:
            # Report elevated/extreme Z-scores
            z_parts = []
            for name, info in fred_indicators.items():
                z = info["z_score"]
                ext = info["extremity"]
                if ext in ("Extreme", "Elevated"):
                    z_parts.append(f"{name} Z-score is {z:.2f} ({ext})")
            if z_parts:
                direction_parts.append(
                    "FRED economic data: " + "; ".join(z_parts) + "."
                )

            # Growth composite analysis
            n_growth = len([v for v in fred_indicators.values() if v["category"] == "growth"])
            if fred_growth_z is not None and fred_growth_z > 1.0:
                direction_parts.append(
                    f"Growth momentum Z-score ({fred_growth_z:.2f}, avg of {n_growth} indicators) shows growth "
                    f"clearly re-accelerating."
                )
            elif fred_growth_z is not None and fred_growth_z < -1.0:
                direction_parts.append(
                    f"Growth momentum Z-score ({fred_growth_z:.2f}, avg of {n_growth} indicators) shows growth "
                    f"clearly decelerating — the growth-down quadrants (Q3/Q4) are favoured."
                )

            # Inflation composite analysis
            n_inflation = len([v for v in fred_indicators.values() if v["category"] == "inflation"])
            if fred_inflation_z is not None and fred_inflation_z > 1.0:
                direction_parts.append(
                    f"Inflation momentum Z-score ({fred_inflation_z:.2f}, avg of {n_inflation} indicators) shows "
                    f"inflation clearly accelerating."
                )
            elif fred_inflation_z is not None and fred_inflation_z < -1.0:
                direction_parts.append(
                    f"Inflation momentum Z-score ({fred_inflation_z:.2f}, avg of {n_inflation} indicators) shows "
                    f"inflation clearly decelerating — the inflation-down quadrants (Q1/Q4) are favoured."
                )

            # Leading inflation signals vs measured inflation
            if fred_inflation_leading_z is not None and fred_inflation_z is not None:
                if fred_inflation_leading_z < -0.75 and fred_inflation_z > 0:
                    direction_parts.append(
                        f"Leading inflation signals (breakevens, Brent, gasoline) are falling "
                        f"(Z {fred_inflation_leading_z:.2f}) while measured CPI is still accelerating — "
                        f"inflation may be near a peak; a turn lower would move growth-up toward Q1 "
                        f"and growth-down toward Q4."
                    )
                elif fred_inflation_leading_z > 0.75 and fred_inflation_z < 0:
                    direction_parts.append(
                        f"Leading inflation signals (breakevens, Brent, gasoline) are rising "
                        f"(Z {fred_inflation_leading_z:.2f}) while measured CPI is still decelerating — "
                        f"inflation may be bottoming; a turn higher would move growth-up toward Q2 "
                        f"and growth-down toward Q3."
                    )

            # Financial conditions warning
            hy_info = fred_indicators.get("HY Credit Spread", {})
            yc_info = fred_indicators.get("Yield Curve (10Y-2Y)", {})
            if hy_info.get("extremity") in ("Extreme", "Elevated"):
                direction_parts.append(
                    f"High-yield credit spreads are {hy_info['extremity'].lower()} (Z: {hy_info['z_score']:.2f}) — "
                    f"financial stress is building."
                )
            if yc_info and yc_info.get("z_score", 0) < -1.0:
                direction_parts.append(
                    f"Yield curve (10Y-2Y) Z-score is {yc_info['z_score']:.2f} — "
                    f"flat/inverted curve signals recession risk."
                )

            # Consumer sentiment warning
            sent_info = fred_indicators.get("Consumer Sentiment", {})
            if sent_info.get("z_score", 0) < -1.5:
                direction_parts.append(
                    f"Consumer Sentiment is very depressed (Z: {sent_info['z_score']:.2f}) — "
                    f"historically precedes or accompanies economic weakness."
                )

        # Quad-specific market proxy analysis
        if transition_anchor_quad == 1:  # Goldilocks
            if g_accel == "decelerating":
                direction_parts.append(f"Market growth momentum is decelerating ({g_delta:+.2f}% over 4 weeks), which could push toward Q4 (Deflation) if it turns negative.")
            if i_accel == "accelerating":
                direction_parts.append(f"Market inflation momentum is accelerating ({i_delta:+.2f}%), risking a shift to Q2 (Reflation).")
        elif transition_anchor_quad == 2:  # Reflation
            if g_accel == "decelerating":
                direction_parts.append(f"Market growth momentum is decelerating ({g_delta:+.2f}% over 4 weeks). If growth turns negative while inflation persists, the market shifts to Q3 (Stagflation).")
            if i_accel == "decelerating":
                direction_parts.append(f"Market inflation momentum is cooling ({i_delta:+.2f}%), which could mean a favorable shift to Q1 (Goldilocks) if growth holds.")
            if (fred_ok and fred_growth_z is not None and fred_growth_z < 0
                    and fred_inflation_z is not None and fred_inflation_z > 1.0):
                direction_parts.append(
                    f"Macro growth is decelerating (Z {fred_growth_z:.2f}) while "
                    f"inflation is accelerating (Z {fred_inflation_z:.2f}) — "
                    f"high probability of a shift toward Q3 (Stagflation) if "
                    f"growth keeps slowing."
                )
        elif transition_anchor_quad == 3:  # Stagflation
            if g_accel == "accelerating":
                direction_parts.append(f"Market growth momentum is recovering ({g_delta:+.2f}% over 4 weeks), which could push toward Q2 (Reflation) if inflation stays elevated.")
            if i_accel == "decelerating":
                direction_parts.append(f"Market inflation momentum is fading ({i_delta:+.2f}%), opening a path to Q4 (Deflation) if growth remains weak.")
        else:  # Q4 Deflation
            if g_accel == "accelerating":
                direction_parts.append(f"Market growth momentum is recovering ({g_delta:+.2f}% over 4 weeks), which could push toward Q1 (Goldilocks).")
            if i_accel == "accelerating":
                direction_parts.append(f"Market inflation momentum is rising ({i_delta:+.2f}%), which could shift to Q3 (Stagflation) if growth stays negative.")

        # Always add the primary risk from the transition matrix
        direction_parts.append(
            f"From the market quadrant (Q{transition_anchor_quad} {_app.QUADRANT_NAMES[transition_anchor_quad]}), historical transition data suggests the primary risk is a shift to Q{primary_risk_quad} "
            f"({primary_risk_name}) with {primary_risk_pct}% weekly probability."
        )

        # 4-week projection summary
        p4 = projections.get("4_week", {})
        p4_sorted = sorted(p4.items(), key=lambda x: -x[1])
        top2 = p4_sorted[:2]
        direction_parts.append(
            f"At the 4-week horizon, the forecast's most likely states are "
            f"{top2[0][0]} {_app.QUADRANT_NAMES[int(top2[0][0][1])]} ({top2[0][1]*100:.1f}%) and "
            f"{top2[1][0]} {_app.QUADRANT_NAMES[int(top2[1][0][1])]} ({top2[1][1]*100:.1f}%)."
        )

        interpretation = {
            "regime_flag": regime_flag,
            "regime_flag_text": regime_flag_text,
            "growth_trend": g_accel,
            "growth_delta_4w": round(g_delta, 4),
            "inflation_trend": i_accel,
            "inflation_delta_4w": round(i_delta, 4),
            "states_aligned": states_aligned,
            "transition_anchor_quad": transition_anchor_quad,
            "transition_anchor_name": _app.QUADRANT_NAMES[transition_anchor_quad],
            "primary_risk_quad": primary_risk_quad,
            "primary_risk_name": primary_risk_name,
            "primary_risk_pct": primary_risk_pct,
            "direction_narrative": " ".join(direction_parts),
        }

        # Step 10: Log predictions & compute Brier score
        from datetime import timedelta as _td
        _today_str = dates[-1].strftime("%Y-%m-%d")
        _pred_conn = _app.get_connection()

        # Save predictions for each horizon
        for n_weeks, label in [(1, "1_week"), (4, "4_week"), (8, "8_week")]:
            target_d = (dates[-1] + _td(weeks=n_weeks)).strftime("%Y-%m-%d")
            p = projections[label]
            # The 95% band goes in alongside, for the band check below; NULL
            # when the band step failed so the row is simply left out of it.
            b = (projection_bands or {}).get(label) or {}
            band_vals = [b.get(f"Q{q}", {}).get(side)
                         for side in ("lo", "hi") for q in range(1, 5)]
            _pred_conn.execute(
                """INSERT OR REPLACE INTO regime_predictions
                   (prediction_date, horizon, target_date,
                    prob_q1, prob_q2, prob_q3, prob_q4,
                    lo_q1, lo_q2, lo_q3, lo_q4,
                    hi_q1, hi_q2, hi_q3, hi_q4)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (_today_str, label, target_d,
                 p["Q1"], p["Q2"], p["Q3"], p["Q4"], *band_vals),
            )

        _fill_regime_actuals(_pred_conn, _today_str)
        _pred_conn.commit()

        # Past weeks replayed once, in the background, so the Band check has
        # history to judge (regime_replay). Their rows go in with source =
        # 'replay' and show up in the check on a later load.
        try:
            _start_regime_replay(dates, regimes, g_vals, i_vals, smoothing_alpha,
                                 adjustment_decay_tau, _today_str)
        except Exception:
            _app.app.logger.warning("Could not start the regime replay", exc_info=True)

        # Compute Brier scores per horizon. Prefer soft actuals when present
        # (smoother labels → less noise from boundary weeks); fall back to
        # one-hot for legacy rows written before the soft-label migration.
        # Live predictions only: replayed weeks leave out the FRED tilts, so
        # they aren't the forecasts that were actually shown.
        brier_scores = {}
        for label in ["1_week", "4_week", "8_week"]:
            rows = _pred_conn.execute(
                """SELECT prob_q1, prob_q2, prob_q3, prob_q4, actual_quadrant,
                          actual_prob_q1, actual_prob_q2,
                          actual_prob_q3, actual_prob_q4
                   FROM regime_predictions
                   WHERE horizon = ? AND actual_quadrant IS NOT NULL
                     AND source = 'live'""",
                (label,),
            ).fetchall()
            if len(rows) >= 2:
                total_bs = 0.0
                for row in rows:
                    probs = [row["prob_q1"], row["prob_q2"],
                             row["prob_q3"], row["prob_q4"]]
                    if row["actual_prob_q1"] is not None:
                        actuals = [row["actual_prob_q1"], row["actual_prob_q2"],
                                   row["actual_prob_q3"], row["actual_prob_q4"]]
                    else:
                        a = row["actual_quadrant"]
                        actuals = [1.0 if (qi + 1) == a else 0.0 for qi in range(4)]
                    for qi in range(4):
                        total_bs += (probs[qi] - actuals[qi]) ** 2
                total_bs /= len(rows)
                brier_scores[label] = {
                    "score": round(total_bs, 4),
                    "n_predictions": len(rows),
                    "rating": ("Excellent" if total_bs < 0.1 else
                               "Good" if total_bs < 0.25 else
                               "Fair" if total_bs < 0.5 else "Poor"),
                }

        # Band check: across scored predictions that were logged with a band,
        # does each quad's realized share sit inside the expected range?
        band_checks = {}
        try:
            import regime_uncertainty as _ru
            for label in ["1_week", "4_week", "8_week"]:
                rows = _pred_conn.execute(
                    """SELECT prob_q1, prob_q2, prob_q3, prob_q4,
                              lo_q1, lo_q2, lo_q3, lo_q4,
                              hi_q1, hi_q2, hi_q3, hi_q4, actual_quadrant, source
                       FROM regime_predictions
                       WHERE horizon = ? AND actual_quadrant IS NOT NULL
                         AND lo_q1 IS NOT NULL AND hi_q1 IS NOT NULL""",
                    (label,),
                ).fetchall()
                check = _ru.band_check([dict(r) for r in rows])
                # How many of the scored predictions are replayed weeks.
                check["replayed"] = sum(1 for r in rows if r["source"] == "replay")
                band_checks[label] = check
        except Exception:
            _app.app.logger.exception("Regime band check failed")
            band_checks = {}
        _pred_conn.close()

        # Soft distribution over the 4 quadrants at the current state.
        # FRED Z-scores are already standardized (std≈1), so a 0.5-unit
        # sigmoid scale ≈ half-a-std fuzziness — matches the convention
        # used for market-proxy history above.
        if classification_source == "FRED" and fred_growth_z is not None and fred_inflation_z is not None:
            _soft_now = _app._classify_soft(fred_growth_z, fred_inflation_z, 0.5, 0.5)
        else:
            _soft_now = _app._classify_soft(float(g_vals[-1]), float(i_vals[-1]),
                                       g_scale_soft, i_scale_soft)
        current_soft_distribution = {
            "Q1": round(_soft_now[0], 4),
            "Q2": round(_soft_now[1], 4),
            "Q3": round(_soft_now[2], 4),
            "Q4": round(_soft_now[3], 4),
        }

        result = {
            "current_quadrant": current_quad,
            "current_quadrant_name": _app.QUADRANT_NAMES[current_quad],
            "current_quadrant_description": _app.QUADRANT_DESCRIPTIONS[current_quad],
            "current_soft_distribution": current_soft_distribution,
            "confidence_pct": confidence,
            "classification_source": classification_source,
            "growth_score": round(float(current_growth), 4),
            "inflation_score": round(float(current_inflation), 4),
            "market_growth_score": round(float(g_vals[-1]), 4),
            "market_inflation_score": round(float(i_vals[-1]), 4),
            "transition_anchor_quadrant": transition_anchor_quad,
            "transition_anchor_name": _app.QUADRANT_NAMES[transition_anchor_quad],
            "states_aligned": states_aligned,
            "fred_indicators": fred_indicators if fred_ok else None,
            "fred_key_required": fred_key_required,
            "fred_growth_z": fred_growth_z,
            "fred_inflation_z": fred_inflation_z,
            "fred_inflation_leading_z": fred_inflation_leading_z,
            "fred_history": fred_history,
            "fred_market_agreement": fred_market_agreement,
            "transition_matrix": adjusted_matrix,
            "static_transition_matrix": transition_matrix,
            "transition_counts": transition_counts.tolist(),
            "conditional_observations": int(cond_total) if use_conditional else None,
            "conditional_weight": round(float(conditional_weight), 3),
            "transition_smoothing_alpha": smoothing_alpha,
            "projections": projections,
            "projection_bands": projection_bands,
            "projection_bands_meta": projection_bands_meta,
            "brier_scores": brier_scores if brier_scores else None,
            "band_checks": band_checks or None,
            "long_run": long_run,
            "asset_tilts": _app.QUADRANT_ASSET_TILTS[current_quad],
            "all_asset_tilts": _app.QUADRANT_ASSET_TILTS,
            "interpretation": interpretation,
            "regime_distribution": {
                f"Q{k}": {"count": v, "pct": round(v / total_obs * 100, 1)}
                for k, v in regime_counts.items()
            },
            "history": {
                "dates": [d.strftime("%Y-%m-%d") for d in dates],
                "quadrants": regimes,
                "growth_scores": [round(float(v), 4) for v in g_vals],
                "inflation_scores": [round(float(v), 4) for v in i_vals],
            },
            "total_observations": total_obs,
        }

        _app._quadrant_cache["data"] = result
        _app._quadrant_cache["timestamp"] = time.time()
        _app._quadrant_cache["fred_key_hash"] = fred_key_hash
        return jsonify(result)

    except Exception as e:
        return jsonify({"error": str(e)}), 502


def _fill_regime_actuals(conn, today_str):
    """Score logged predictions whose target week has passed: the hard
    quadrant AND the soft distribution at the target date, so Brier can be
    evaluated against a smooth label. Doesn't commit."""
    unfilled = conn.execute(
        """SELECT prediction_date, horizon, target_date
           FROM regime_predictions
           WHERE actual_quadrant IS NULL AND target_date <= ?""",
        (today_str,),
    ).fetchall()
    for pr in unfilled:
        rh = conn.execute(
            """SELECT quadrant, prob_q1, prob_q2, prob_q3, prob_q4
               FROM regime_history WHERE date = ?""",
            (pr["target_date"],),
        ).fetchone()
        if rh is None:
            continue
        conn.execute(
            """UPDATE regime_predictions
               SET actual_quadrant = ?,
                   actual_prob_q1 = ?, actual_prob_q2 = ?,
                   actual_prob_q3 = ?, actual_prob_q4 = ?
               WHERE prediction_date = ? AND horizon = ?""",
            (rh["quadrant"], rh["prob_q1"], rh["prob_q2"],
             rh["prob_q3"], rh["prob_q4"],
             pr["prediction_date"], pr["horizon"]),
        )


_regime_replay_state = {"running": False}


def _start_regime_replay(dates, regimes, g_vals, i_vals, alpha, decay_tau, today_str):
    """Replay past weeks into regime_predictions once per REPLAY_VERSION.

    Runs in a background thread (about 10 seconds for 20 years of weeks) and
    then expires the quadrant cache, so the next load shows the filled Band
    check. Returns True when it started a run.
    """
    import threading
    import regime_replay as rr

    state = _regime_replay_state
    if state["running"]:
        return False
    conn = _app.get_connection()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'regime_replay_version'").fetchone()
        live = [r[0] for r in conn.execute(
            "SELECT DISTINCT prediction_date FROM regime_predictions WHERE source = 'live'")]
    finally:
        conn.close()
    if row and str(row[0]) == str(rr.REPLAY_VERSION):
        return False
    state["running"] = True
    dates, regimes = list(dates), list(regimes)
    g_vals, i_vals = list(g_vals), list(i_vals)

    def run():
        try:
            rows = rr.replay_predictions(dates, regimes, g_vals, i_vals, alpha=alpha,
                                         decay_tau=decay_tau, skip_dates=live)
            conn = _app.get_connection()
            try:
                written = rr.store_replay(conn, rows)
                _fill_regime_actuals(conn, today_str)
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES ('regime_replay_version', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(rr.REPLAY_VERSION),))
                conn.commit()
            finally:
                conn.close()
            _app._quadrant_cache["timestamp"] = 0
            _app.app.logger.info("Regime replay logged %s predictions", written)
        except Exception:
            _app.app.logger.warning("Regime replay failed", exc_info=True)
        finally:
            state["running"] = False

    threading.Thread(target=run, daemon=True, name="regime-replay").start()
    return True


_regime_backtest_prices = {"data": None, "timestamp": 0, "ttl": 6 * 3600}


def _regime_weekly_prices():
    """Weekly closes for the regime backtest tickers, cached for 6 hours."""
    import regime_backtest

    now = time.time()
    cached = _regime_backtest_prices
    if cached["data"] is None or now - cached["timestamp"] > cached["ttl"]:
        raw = _app._chunked_yf_download(regime_backtest.ALL_TICKERS, period="max", auto_adjust=True, progress=False)
        close = raw["Close"].dropna(how="all")
        cached["data"] = regime_backtest.weekly_closes(close)
        cached["timestamp"] = now
    return cached["data"]


@_route("/api/macro/quadrant/asset-stats", methods=["GET"])
def macro_quadrant_asset_stats():
    """Measured next-week returns per asset class in each market quadrant.

    Replaces the fixed rule-of-thumb table on the Regime Quadrants tab with
    numbers from each ETF's full weekly history (see
    regime_backtest.asset_stats_by_quadrant).
    """
    import regime_backtest

    try:
        return jsonify(regime_backtest.asset_stats_by_quadrant(_regime_weekly_prices()))
    except Exception as e:
        return jsonify({"error": str(e)}), 502


_fred_first_release_cache = {"data": None, "timestamp": 0, "ttl": 24 * 3600, "fred_key_hash": None}


def _fred_first_release_history(fred_key, fred_key_hash):
    """FRED composite history rebuilt from first-release (ALFRED) values of
    the growth and inflation series, cached for a day per key."""
    from concurrent.futures import ThreadPoolExecutor

    cache = _fred_first_release_cache
    now = time.time()
    if (cache["data"] is not None and cache["fred_key_hash"] == fred_key_hash
            and now - cache["timestamp"] < cache["ttl"]):
        return cache["data"]
    names = [n for n, c in FRED_SERIES_CONFIG.items() if c["category"] in ("growth", "inflation")]
    fred_dfs = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {n: pool.submit(_fetch_fred_series_first_release, FRED_SERIES_CONFIG[n]["id"], fred_key)
                   for n in names}
        for n, f in futures.items():
            try:
                fred_dfs[n] = f.result()
            except Exception:
                _app.app.logger.warning("First-release FRED fetch failed for %s", n, exc_info=True)
    history = _fred_history_from_dfs(fred_dfs)
    result = {"history": history, "series": sorted(fred_dfs), "missing": sorted(set(names) - set(fred_dfs))}
    cache.update(data=result, timestamp=now, fred_key_hash=fred_key_hash)
    return result


@_route("/api/macro/quadrant/backtest", methods=["POST"])
def macro_quadrant_backtest():
    """Backtest each quadrant map against later asset returns.

    Body: {start?: "YYYY-MM-DD", end?: "YYYY-MM-DD", horizon_weeks?: 1|4|13}.
    Prices use each ticker's full history (period="max") and the FRED map
    uses its full monthly history, so the available range is whatever the
    data covers today and grows as new data arrives. Missing or out-of-range
    dates snap to those limits, which are returned as `bounds`.
    """
    import regime_backtest

    body = request.get_json(silent=True) or {}
    try:
        quadrant = _app._quadrant_cache.get("data")
        fred_key = _app.fred_provider.active_key()
        fred_key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
        if not quadrant or _app._quadrant_cache.get("fred_key_hash") != fred_key_hash:
            resp = macro_quadrant()
            if isinstance(resp, tuple):
                return resp
            quadrant = resp.get_json()
        fred_history = quadrant.get("fred_history") if quadrant else None

        # Economic map from revised data (today's values, the default) or
        # from each month's first-published values (ALFRED), which is what
        # was actually known at the time.
        econ_vintage = "first_release" if body.get("econ_vintage") == "first_release" else "revised"
        vintage_info = None
        if econ_vintage == "first_release":
            if not fred_key:
                return jsonify({"error": "A FRED API key is required for first-release data."}), 422
            fr = _fred_first_release_history(fred_key, fred_key_hash)
            if not fr["history"]:
                return jsonify({"error": "First-release FRED data could not be loaded."}), 502
            fred_history = fr["history"]
            vintage_info = {"series": fr["series"], "missing": fr["missing"]}

        result = regime_backtest.run_backtest(
            _regime_weekly_prices(),
            fred_history,
            start=body.get("start") or None,
            end=body.get("end") or None,
            horizon_weeks=body.get("horizon_weeks") or 4,
        )
        result["econ_vintage"] = econ_vintage
        result["econ_vintage_info"] = vintage_info
        return jsonify(result)
    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e)}), 502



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
