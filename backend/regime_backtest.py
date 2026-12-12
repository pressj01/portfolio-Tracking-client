"""Backtest for the Regime Quadrants tab.

Asks how well each map's quadrant lined up with what assets did next:

* Market Price Map — the weekly market-proxy quadrant (SPY + XLI momentum vs.
  the TIP / IEF ratio, 13-week changes), recomputed here from each ticker's
  full price history so the range grows as new weeks arrive.
* Economic Data Map — the monthly FRED composite quadrant. A month's reading
  is only used from the end of the following month, roughly when CPI,
  payrolls and industrial production for it have been published.

For every week in the chosen range it holds the quadrant's "Best" asset for
the following week (Q1 QQQ, Q2 DBC, Q3 GLD, Q4 TLT) and compares that with an
equal-weight mix of the four and with SPY. It also scores a hit rate: how often
the favored asset was the best of the four over the next N weeks (chance is
25%), split by signal strength so the page's Strong / Moderate / Weak labels
can be checked against history.

The date range is never fixed: its limits are the first and last weeks for
which every input has data, so it extends on its own as data is added.
"""

import numpy as np
import pandas as pd

FAVORED = {1: "QQQ", 2: "DBC", 3: "GLD", 4: "TLT"}
QUAD_NAMES = {1: "Q1 Goldilocks", 2: "Q2 Reflation", 3: "Q3 Stagflation", 4: "Q4 Deflation"}
ASSET_LABELS = {
    "QQQ": "Tech/Growth (QQQ)",
    "DBC": "Commodities (DBC)",
    "GLD": "Gold (GLD)",
    "TLT": "Long Treasuries (TLT)",
    "XLP": "Staples (XLP)",
    "SPY": "S&P 500 (SPY)",
}
SIGNAL_TICKERS = ["SPY", "XLI", "TIP", "IEF"]
ASSET_TICKERS = ["QQQ", "DBC", "GLD", "TLT", "XLP", "SPY"]
ALL_TICKERS = sorted(set(SIGNAL_TICKERS) | set(ASSET_TICKERS))
STRENGTH_BANDS = (0.5, 1.0)
ECON_LAG_MONTHS = 1
HORIZONS = (1, 4, 13)
WEEKS_PER_YEAR = 52


def classify(g, i):
    if g > 0 and i <= 0:
        return 1
    if g > 0 and i > 0:
        return 2
    if g <= 0 and i > 0:
        return 3
    return 4


def strength_level(distance):
    if distance is None or not np.isfinite(distance):
        return None
    if distance >= STRENGTH_BANDS[1]:
        return "strong"
    if distance >= STRENGTH_BANDS[0]:
        return "moderate"
    return "weak"


def robust_scale(values):
    s = pd.Series(values, dtype=float).dropna()
    if len(s) < 10:
        return None
    mad = float((s - s.median()).abs().median())
    scale = 1.4826 * mad
    return scale if scale > 0 else None


def weekly_closes(daily_close):
    """Friday closes; a week is kept only for tickers that traded that week."""
    return daily_close.sort_index().resample("W-FRI").last()


def market_signals(weekly):
    """Weekly market-proxy quadrant plus distance from the nearest border."""
    g = (weekly["SPY"].pct_change(13, fill_method=None) + weekly["XLI"].pct_change(13, fill_method=None)) / 2 * 100
    i = (weekly["TIP"] / weekly["IEF"]).pct_change(13, fill_method=None) * 100
    df = pd.DataFrame({"g": g, "i": i}).dropna()
    if df.empty:
        return pd.DataFrame(columns=["quad", "distance"])
    gs, is_ = robust_scale(df["g"]), robust_scale(df["i"])
    df["quad"] = [classify(a, b) for a, b in zip(df["g"], df["i"])]
    if gs and is_:
        df["distance"] = np.minimum(df["g"].abs() / gs, df["i"].abs() / is_)
    else:
        df["distance"] = np.nan
    return df[["quad", "distance"]]


def econ_signals(fred_history, weekly_index, lag_months=ECON_LAG_MONTHS):
    """Monthly FRED quadrants, usable from the end of the month after."""
    if not fred_history or not fred_history.get("months"):
        return None
    rows = []
    for m, g, i in zip(fred_history["months"], fred_history["growth"], fred_history["inflation"]):
        available = (pd.Period(m, freq="M") + lag_months).end_time.normalize()
        rows.append((available, classify(g, i), min(abs(g), abs(i))))
    monthly = pd.DataFrame(rows, columns=["available", "quad", "distance"]).set_index("available").sort_index()
    monthly = monthly[~monthly.index.duplicated(keep="last")]
    combined = monthly.reindex(monthly.index.union(weekly_index)).ffill()
    out = combined.reindex(weekly_index)
    out = out[out.index >= monthly.index[0]]
    return out.dropna()


def _stats(weekly_returns):
    r = weekly_returns.dropna()
    if r.empty:
        return None
    curve = (1 + r).cumprod()
    years = len(r) / WEEKS_PER_YEAR
    total = float(curve.iloc[-1] - 1)
    cagr = float(curve.iloc[-1] ** (1 / years) - 1) if years > 0 and curve.iloc[-1] > 0 else None
    # The peak starts at the starting balance (1.0), so losses in the opening
    # weeks count; curve.cummax() alone would start from the end of week one.
    peak = curve.cummax().clip(lower=1.0)
    drawdown = float(min((curve / peak - 1).min(), 0.0))
    vol = float(r.std() * np.sqrt(WEEKS_PER_YEAR)) if len(r) > 1 else None
    return {
        "total_pct": round(total * 100, 1),
        "cagr_pct": round(cagr * 100, 2) if cagr is not None else None,
        "max_drawdown_pct": round(drawdown * 100, 1),
        "volatility_pct": round(vol * 100, 1) if vol is not None else None,
    }


def _hit_table(quads, distances, forward, favored_cols):
    """How often the quadrant's favored asset was the best of the four."""
    best = _best_asset(forward, favored_cols)
    picked = quads.map(FAVORED)
    valid = forward[favored_cols].notna().all(axis=1) & quads.notna()
    hits = (picked == best)[valid]
    levels = distances[valid].map(strength_level)
    out = {"all": _hit_row(hits)}
    for level in ("weak", "moderate", "strong"):
        out[level] = _hit_row(hits[levels == level])
    return out


def _best_asset(forward, cols):
    """Best of the favored assets each week; weeks without data get None."""
    return forward[cols].fillna(-np.inf).idxmax(axis=1).where(forward[cols].notna().all(axis=1))


def _hit_row(hits):
    n = int(len(hits))
    return {"weeks": n, "hit_pct": round(float(hits.mean()) * 100, 1) if n else None}


def _quadrant_table(quads, forward, assets):
    rows = []
    for q in (1, 2, 3, 4):
        mask = quads == q
        n = int(mask.sum())
        rows.append({
            "quadrant": q,
            "name": QUAD_NAMES[q],
            "weeks": n,
            "favored": FAVORED[q],
            "avg_forward_pct": {
                a: (round(float(forward.loc[mask, a].mean()) * 100, 2) if n and forward.loc[mask, a].notna().any() else None)
                for a in assets
            },
        })
    return rows


# Rows of the Asset Class table on the page and the ETF that stands in for each.
ASSET_CLASS_PROXIES = [
    ("Tech/Growth", "QQQ"),
    ("Commodities", "DBC"),
    ("Gold", "GLD"),
    ("Long-Treasuries", "TLT"),
    ("Staples", "XLP"),
    ("S&P 500", "SPY"),
]


def asset_stats_by_quadrant(weekly, min_weeks=20):
    """Measured next-week returns of each asset class in each market quadrant.

    For every week, the market-proxy quadrant known at that Friday's close is
    paired with each asset's return over the *following* week, so nothing
    uses information from after the signal. Per quadrant and asset:

      weeks       weeks with both a signal and a next-week return
      ann_return  mean weekly return x 52, in %
      ann_return_lo / _hi
                  95% range of that mean (1.96 standard errors x 52)
      ann_vol     weekly standard deviation x sqrt(52), in %
      hit_pct     share of weeks the asset rose
      rank        1 = highest ann_return among the classes in that quadrant
                  (S&P 500 is shown for reference and not ranked)

    Cells with fewer than ``min_weeks`` weeks are returned without stats.
    """
    weekly = weekly.sort_index()
    market = market_signals(weekly)
    tickers = [t for _, t in ASSET_CLASS_PROXIES if t in weekly.columns]
    next_ret = weekly[tickers].pct_change(fill_method=None).shift(-1)
    quads = market["quad"].astype(int)
    idx = quads.index.intersection(next_ret.index)
    quads = quads.loc[idx]
    next_ret = next_ret.loc[idx]

    out = {"quadrants": {}, "classes": []}
    for label, ticker in ASSET_CLASS_PROXIES:
        if ticker in tickers:
            out["classes"].append({"label": label, "ticker": ticker,
                                   "ranked": ticker != "SPY"})
    first = None
    last = None
    for q in (1, 2, 3, 4):
        mask = quads == q
        cells = {}
        for label, ticker in ASSET_CLASS_PROXIES:
            if ticker not in tickers:
                continue
            r = next_ret.loc[mask, ticker].dropna()
            n = int(len(r))
            if n:
                first = min(first, r.index[0]) if first is not None else r.index[0]
                last = max(last, r.index[-1]) if last is not None else r.index[-1]
            if n < min_weeks:
                cells[ticker] = {"weeks": n}
                continue
            mean = float(r.mean())
            sd = float(r.std())
            se = sd / np.sqrt(n)
            cells[ticker] = {
                "weeks": n,
                "ann_return": round(mean * WEEKS_PER_YEAR * 100, 1),
                "ann_return_lo": round((mean - 1.96 * se) * WEEKS_PER_YEAR * 100, 1),
                "ann_return_hi": round((mean + 1.96 * se) * WEEKS_PER_YEAR * 100, 1),
                "ann_vol": round(sd * np.sqrt(WEEKS_PER_YEAR) * 100, 1),
                "hit_pct": round(float((r > 0).mean()) * 100, 1),
            }
        ranked = sorted(
            (t for t, c in cells.items() if t != "SPY" and "ann_return" in c),
            key=lambda t: -cells[t]["ann_return"],
        )
        for i, t in enumerate(ranked, start=1):
            cells[t]["rank"] = i
        out["quadrants"][f"Q{q}"] = {"weeks": int(mask.sum()), "assets": cells}
    out["range"] = {
        "start": first.strftime("%Y-%m-%d") if first is not None else None,
        "end": last.strftime("%Y-%m-%d") if last is not None else None,
    }
    out["min_weeks"] = int(min_weeks)
    return out


def data_bounds(weekly, market, econ):
    """First and last signal weeks for which the backtest can run."""
    favored_cols = list(FAVORED.values())
    next_ret = weekly[favored_cols].pct_change(fill_method=None).shift(-1)
    ok = next_ret.notna().all(axis=1)
    idx = ok[ok].index.intersection(market.index)
    if econ is not None:
        idx = idx.intersection(econ.index)
    if len(idx) == 0:
        return None
    return idx.min(), idx.max()


def run_backtest(weekly, fred_history=None, start=None, end=None, horizon_weeks=4):
    """Backtest over [start, end]; missing or out-of-range dates snap to the data."""
    weekly = weekly.sort_index()
    market = market_signals(weekly)
    econ = econ_signals(fred_history, weekly.index)
    if econ is not None and econ.empty:
        econ = None
    bounds = data_bounds(weekly, market, econ)
    if bounds is None:
        raise ValueError("Not enough overlapping price and signal history to run a backtest.")
    lo, hi = bounds
    s = max(pd.Timestamp(start), lo) if start else lo
    e = min(pd.Timestamp(end), hi) if end else hi
    if s > e:
        s, e = lo, hi
    horizon_weeks = int(horizon_weeks) if int(horizon_weeks) in HORIZONS else 4

    favored_cols = list(FAVORED.values())
    assets = [a for a in ASSET_TICKERS if a in weekly.columns]
    next_ret = weekly[assets].pct_change(fill_method=None).shift(-1)
    forward = weekly[assets].shift(-horizon_weeks) / weekly[assets] - 1

    weeks = next_ret.index[(next_ret.index >= s) & (next_ret.index <= e)]
    weeks = weeks[next_ret.loc[weeks, favored_cols].notna().all(axis=1)]
    weeks = weeks.intersection(market.index)
    if econ is not None:
        weeks = weeks.intersection(econ.index)

    nr = next_ret.loc[weeks]
    fw = forward.loc[weeks]
    equal_weight = nr[favored_cols].mean(axis=1)

    def hold(quads):
        picks = quads.map(FAVORED)
        return pd.Series([nr.at[d, t] for d, t in zip(weeks, picks.loc[weeks])], index=weeks)

    mq = market.loc[weeks, "quad"].astype(int)
    md = market.loc[weeks, "distance"]
    strategies = {"market": hold(mq), "equal_weight": equal_weight, "spy": nr["SPY"] if "SPY" in nr else None}
    hit = {"market": _hit_table(mq, md, fw, favored_cols)}
    by_quadrant = {"market": _quadrant_table(mq, fw, assets)}
    agreement = None
    if econ is not None:
        eq = econ.loc[weeks, "quad"].astype(int)
        ed = econ.loc[weeks, "distance"]
        strategies["econ"] = hold(eq)
        agree = eq == mq
        both = hold(mq).where(agree, equal_weight)
        strategies["both_agree"] = both
        hit["econ"] = _hit_table(eq, ed, fw, favored_cols)
        valid = fw[favored_cols].notna().all(axis=1)
        best = _best_asset(fw, favored_cols)
        market_hits = mq.map(FAVORED) == best
        econ_hits = eq.map(FAVORED) == best
        hit["agree"] = _hit_row(market_hits[agree & valid])
        hit["disagree"] = {
            "market": _hit_row(market_hits[~agree & valid]),
            "econ": _hit_row(econ_hits[~agree & valid]),
        }
        by_quadrant["econ"] = _quadrant_table(eq, fw, assets)
        agreement = {"weeks": int(len(agree)), "agree_pct": round(float(agree.mean()) * 100, 1) if len(agree) else None}

    curves = {}
    stats = {}
    for key, series in strategies.items():
        if series is None:
            continue
        stats[key] = _stats(series)
        curve = (1 + series.fillna(0)).cumprod()
        curves[key] = [round(float(v), 4) for v in curve]

    return {
        "bounds": {"start": lo.strftime("%Y-%m-%d"), "end": hi.strftime("%Y-%m-%d")},
        "range": {"start": weeks[0].strftime("%Y-%m-%d") if len(weeks) else None,
                  "end": weeks[-1].strftime("%Y-%m-%d") if len(weeks) else None,
                  "weeks": int(len(weeks))},
        "horizon_weeks": horizon_weeks,
        "econ_available": econ is not None,
        "econ_lag_months": ECON_LAG_MONTHS,
        "favored": {f"Q{q}": t for q, t in FAVORED.items()},
        "asset_labels": {a: ASSET_LABELS[a] for a in assets},
        "stats": stats,
        "hit_rates": hit,
        "agreement": agreement,
        "by_quadrant": by_quadrant,
        "curve_dates": [d.strftime("%Y-%m-%d") for d in weeks],
        "curves": curves,
    }
