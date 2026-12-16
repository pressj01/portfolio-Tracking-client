"""Macro Pulse tab: growth/inflation regime, asset trends, a weekly
market-priced cross-check and the Treasury curve.

Built from public FRED and Yahoo data in the style of a growth/inflation
"All Weather" dashboard: the monthly regime comes from the Regime Quadrants
tab's economic data, and the weekly cross-check reads the same two axes from
what markets price each week. Everything here is pure computation on data the
caller passes in. Describes conditions; it does not recommend positions.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

PRICE_TICKERS = ["SPY", "GLD", "BTC-USD", "HG=F", "GC=F", "XLY", "XLP", "DBC", "^MOVE"]
FRED_IDS = ["ICSA", "T10YIE", "T5YIFR", "DGS3MO", "DGS2", "DGS5", "DGS10", "DGS30",
            "DFII10", "THREEFYTP10", "GDPNOW"]

QUAD_NAMES = {1: "Goldilocks", 2: "Reflation", 3: "Stagflation", 4: "Deflation"}
QUAD_TEXT = {
    1: "Growth accelerating, inflation decelerating",
    2: "Growth and inflation both accelerating",
    3: "Growth decelerating, inflation accelerating",
    4: "Growth and inflation both decelerating",
}


def _r(v, nd=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, nd) + 0.0  # + 0.0 turns -0.0 into 0.0


def classify(growth, inflation):
    if growth > 0 and inflation <= 0:
        return 1
    if growth > 0 and inflation > 0:
        return 2
    if growth <= 0 and inflation > 0:
        return 3
    return 4


def _pct_rank(values: np.ndarray, value: float):
    values = values[~np.isnan(values)]
    if not len(values) or value is None or np.isnan(value):
        return None
    return float(((values < value).sum() + 0.5 * (values == value).sum()) / len(values) * 100)


def _asof(series: pd.Series, when: pd.Timestamp):
    s = series.loc[:when]
    return float(s.iloc[-1]) if len(s) else None


# ── Monthly regime (from the Regime Quadrants tab's economic data) ──────────

def monthly_regime(quadrant: dict | None, months=24):
    if not quadrant or not quadrant.get("fred_indicators"):
        return None
    ind = quadrant["fred_indicators"]
    growth = [v for v in ind.values() if v.get("category") == "growth"]
    infl = [v for v in ind.values() if v.get("category") == "inflation"]
    up = lambda vs: sum(1 for v in vs if (v.get("z_score") or 0) > 0)
    g, i = quadrant.get("fred_growth_z"), quadrant.get("fred_inflation_z")
    if g is None or i is None:
        return None
    q = classify(g, i)
    hist = quadrant.get("fred_history") or {}
    hm = list(zip(hist.get("months", []), hist.get("quadrants", [])))
    # The headline can run ahead of the history (a month whose inputs are not
    # all in yet). The month before is the last full month if it differs from
    # the headline's, otherwise the one before that.
    prev = None
    if hm:
        prev = hm[-1][1] if hm[-1][1] != q else (hm[-2][1] if len(hm) > 1 else None)
    data_month = None
    dates = [v.get("latest_date") for v in infl if v.get("latest_date")]
    if dates:
        data_month = min(dates)[:7]
    return dict(
        quadrant=q, name=QUAD_NAMES[q], text=QUAD_TEXT[q], growth_score=_r(g, 2), inflation_score=_r(i, 2),
        growth_up=up(growth), growth_n=len(growth), inflation_up=up(infl), inflation_n=len(infl),
        previous=prev, previous_name=QUAD_NAMES.get(prev), changed=bool(prev is not None and prev != q),
        data_month=data_month,
        history=[dict(month=m, quadrant=x) for m, x in hm[-months:]],
    )


# ── Asset trend cards ───────────────────────────────────────────────────────

def asset_card(close: pd.Series, name: str, ticker: str, periods_per_year=252):
    """Trend from price vs its 50-day average and the 50-day vs the 200-day:
    bullish when price is above a rising-order 50 > 200, bearish when below
    a 50 < 200, neutral otherwise."""
    s = close.dropna()
    if len(s) < 210:
        return None
    last_d = s.index[-1]
    price = float(s.iloc[-1])
    ma50 = float(s.rolling(50).mean().iloc[-1])
    ma200 = float(s.rolling(200).mean().iloc[-1])
    rets = np.log(s).diff()
    vol = rets.rolling(21).std() * math.sqrt(periods_per_year) * 100
    vol_now = float(vol.iloc[-1])
    vol_year = vol.loc[last_d - pd.DateOffset(years=1):].values
    above50 = price > ma50
    golden = ma50 > ma200
    if above50 and golden:
        trend = "Bullish"
    elif not above50 and not golden:
        trend = "Bearish"
    else:
        trend = "Neutral"

    def chg(months):
        base = _asof(s, last_d - pd.DateOffset(months=months))
        return _r((price / base - 1) * 100, 1) if base else None

    return dict(
        name=name, ticker=ticker, as_of=last_d.strftime("%Y-%m-%d"), trend=trend, price=_r(price, 2),
        chg_1m=chg(1), chg_3m=chg(3), ma50=_r(ma50, 2), above_50=bool(above50), ma200=_r(ma200, 2),
        ma50_above_200=bool(golden), vol21=_r(vol_now, 0), vol_pct_1y=_r(_pct_rank(vol_year, vol_now), 0),
    )


# ── Weekly market-priced cross-check ────────────────────────────────────────

# (key, label, axis, source, kind, sign) — kind "pct" = % change, "bp" = level
# change in basis points; sign -1 inverts (higher claims = weaker growth).
CROSS_INPUTS = [
    ("claims", "Jobless claims, 4-wk avg", "growth", "fred:ICSA", "pct", -1),
    ("copper_gold", "Copper / gold", "growth", "ratio:HG=F/GC=F", "pct", 1),
    ("disc_staples", "Discretionary / staples", "growth", "ratio:XLY/XLP", "pct", 1),
    ("breakeven10", "10y breakeven inflation", "inflation", "fred:T10YIE", "bp", 1),
    ("fwd5y5y", "5y5y forward inflation", "inflation", "fred:T5YIFR", "bp", 1),
    ("dbc", "Commodities (DBC)", "inflation", "px:DBC", "pct", 1),
]
LOOKBACK_WEEKS = 13
Z_WINDOW = 520  # 10 years of weeks


def _cross_source(src: str, prices: pd.DataFrame, fred: dict):
    kind, ref = src.split(":", 1)
    if kind == "fred":
        s = fred.get(ref)
        if s is None:
            return None, None
        s = s.dropna()
        if ref == "ICSA":
            s = s.rolling(4).mean().dropna()
        return s, s.index[-1] if len(s) else None
    if kind == "px":
        s = prices[ref].dropna() if ref in prices else None
        return s, (s.index[-1] if s is not None and len(s) else None)
    a, b = ref.split("/")
    if a not in prices or b not in prices:
        return None, None
    s = (prices[a] / prices[b]).dropna()
    return s, s.index[-1] if len(s) else None


def market_cross_check(prices: pd.DataFrame, fred: dict, trail_weeks=26):
    rows, g_parts, i_parts = [], [], []
    for key, label, axis, src, kind, sign in CROSS_INPUTS:
        s, last = _cross_source(src, prices, fred)
        if s is None or len(s) < 200:
            continue
        w = s.resample("W-FRI").last().ffill(limit=2)
        chg = (w.diff(LOOKBACK_WEEKS) * 100) if kind == "bp" else (w.pct_change(LOOKBACK_WEEKS, fill_method=None) * 100)
        mu = chg.rolling(Z_WINDOW, min_periods=156).mean()
        sd = chg.rolling(Z_WINDOW, min_periods=156).std()
        z = (chg - mu) / sd * sign
        (g_parts if axis == "growth" else i_parts).append(z.rename(key))
        rows.append(dict(key=key, label=label, axis=axis, inverted=sign < 0, kind=kind,
                         change=_r(chg.dropna().iloc[-1], 1) if chg.notna().any() else None,
                         z=_r(z.dropna().iloc[-1], 2) if z.notna().any() else None,
                         as_of=last.strftime("%Y-%m-%d") if last is not None else None))
    if not g_parts or not i_parts:
        return None
    g = pd.concat(g_parts, axis=1).mean(axis=1, skipna=True)
    i = pd.concat(i_parts, axis=1).mean(axis=1, skipna=True)
    df = pd.DataFrame({"g": g, "i": i}).dropna()
    if df.empty:
        return None
    df["q"] = [classify(a, b) for a, b in zip(df["g"], df["i"])]
    q_now = int(df["q"].iloc[-1])
    held = 1
    for prev in reversed(df["q"].values[:-1]):
        if prev != q_now:
            break
        held += 1

    def point(back):
        if len(df) <= back:
            return None
        row = df.iloc[-1 - back]
        return dict(week=df.index[-1 - back].strftime("%Y-%m-%d"), growth=_r(row["g"], 2),
                    inflation=_r(row["i"], 2), quadrant=int(row["q"]), name=QUAD_NAMES[int(row["q"])])

    trail = df.iloc[-trail_weeks:]
    g_now, i_now = float(df["g"].iloc[-1]), float(df["i"].iloc[-1])
    weak = [ax for ax, v in (("growth", g_now), ("inflation", i_now)) if abs(v) < 0.25]
    return dict(
        quadrant=q_now, name=QUAD_NAMES[q_now], text=QUAD_TEXT[q_now], weeks_in_quadrant=held,
        week=df.index[-1].strftime("%Y-%m-%d"), growth=_r(g_now, 2), inflation=_r(i_now, 2),
        weak_axes=weak,
        table=[p for p in (dict(label="Now", **point(0)), dict(label="1 week ago", **(point(1) or {})),
                           dict(label="4 weeks ago", **(point(4) or {})), dict(label="13 weeks ago", **(point(13) or {})))
               if p.get("week")],
        trail=[dict(week=d.strftime("%Y-%m-%d"), growth=_r(a, 3), inflation=_r(b, 3))
               for d, a, b in zip(trail.index, trail["g"], trail["i"])],
        inputs=rows,
    )


# ── Rates and the yield curve ───────────────────────────────────────────────

TENORS = [("3-month", "DGS3MO"), ("2-year", "DGS2"), ("5-year", "DGS5"), ("10-year", "DGS10"), ("30-year", "DGS30")]


def slope_state(bp):
    if bp is None:
        return None
    if bp < 0:
        return "Inverted"
    if bp < 50:
        return "Flat"
    if bp < 200:
        return "Normal"
    return "Steep"


def curve_move(d_short_bp, d_long_bp, min_bp=5):
    """Name a curve move from the change in a short and a long yield."""
    if d_short_bp is None or d_long_bp is None:
        return None, None
    slope = d_long_bp - d_short_bp
    if abs(slope) < min_bp:
        return "little change in slope", "the curve shifted roughly in parallel"
    level = (d_short_bp + d_long_bp) / 2
    if slope < 0:
        if level >= 0:
            return "bear flattener", "short yields rose more than long ones"
        return "bull flattener", "long yields fell more than short ones"
    if level >= 0:
        return "bear steepener", "long yields rose more than short ones"
    return "bull steepener", "short yields fell more than long ones"


def rates(fred: dict, prices: pd.DataFrame, history_years=20):
    def s(fid):
        x = fred.get(fid)
        return x.dropna() if x is not None and len(x.dropna()) else None

    rows, now_curve, ago13, ago52 = [], [], [], []
    curve_dates = {}
    d13 = {}
    for label, fid in TENORS:
        x = s(fid)
        if x is None:
            continue
        last_d = x.index[-1]
        now = float(x.iloc[-1])
        w1 = _asof(x, last_d - pd.Timedelta(days=7))
        w13 = _asof(x, last_d - pd.Timedelta(weeks=13))
        y1 = _asof(x, last_d - pd.DateOffset(years=1))
        ten = x.loc[last_d - pd.DateOffset(years=10):].values
        d13[fid] = (now - w13) * 100 if w13 is not None else None
        rows.append(dict(label=label, now=_r(now, 2), chg_1w_bp=_r((now - w1) * 100, 0) if w1 is not None else None,
                         chg_13w_bp=_r(d13[fid], 0), pct_10y=_r(_pct_rank(ten, now), 0), as_of=last_d.strftime("%Y-%m-%d")))
        now_curve.append(_r(now, 2))
        ago13.append(_r(w13, 2))
        ago52.append(_r(y1, 2))
        if fid == "DGS10":
            # The exact days each curve line shows, for the chart's labels.
            on_or_before = lambda when: x.loc[:when].index[-1].strftime("%Y-%m-%d") if len(x.loc[:when]) else None
            curve_dates = dict(now=last_d.strftime("%Y-%m-%d"),
                               weeks13=on_or_before(last_d - pd.Timedelta(weeks=13)),
                               year1=on_or_before(last_d - pd.DateOffset(years=1)))

    slopes, slope_hist = [], {}
    # Slopes from the same-day yields in the table above, so the two agree.
    for key, label, short in (("2s10s", "10-year - 2-year", "DGS2"), ("3m10y", "10-year - 3-month", "DGS3MO")):
        lo, hi = s(short), s("DGS10")
        if lo is None or hi is None:
            continue
        bp = ((hi - lo) * 100).dropna()
        if bp.empty:
            continue
        last_d = bp.index[-1]
        now = float(bp.iloc[-1])
        w13 = _asof(bp, last_d - pd.Timedelta(weeks=13))
        since06 = bp.loc["2006-01-01":].values
        inverted = bp[bp < 0]
        slopes.append(dict(key=key, label=label, now_bp=_r(now, 0), state=slope_state(now),
                           chg_13w_bp=_r(now - w13, 0) if w13 is not None else None,
                           pct_since_2006=_r(_pct_rank(since06, now), 0),
                           last_inverted=inverted.index[-1].strftime("%Y-%m-%d") if len(inverted) else None,
                           inverted_now=now < 0))
        wk = bp.loc[last_d - pd.DateOffset(years=history_years):].resample("W-FRI").last().dropna()
        slope_hist[key] = dict(weeks=[d.strftime("%Y-%m-%d") for d in wk.index], bp=[_r(v, 0) for v in wk.values])

    move_name, move_text = curve_move(d13.get("DGS2"), d13.get("DGS10"))

    under = []
    for key, label, sub, fid, unit in (("real10", "10-year real yield", "TIPS - yield after inflation", "DFII10", "%"),
                                       ("term_premium", "10-year term premium", "extra yield for holding long bonds (Kim-Wright)", "THREEFYTP10", "%")):
        x = s(fid)
        if x is None:
            continue
        last_d = x.index[-1]
        now = float(x.iloc[-1])
        w13 = _asof(x, last_d - pd.Timedelta(weeks=13))
        ten = x.loc[last_d - pd.DateOffset(years=10):].values
        under.append(dict(key=key, label=label, sub=sub, now=_r(now, 2), unit=unit,
                          chg_13w=_r((now - w13) * 100, 0) if w13 is not None else None, chg_unit="bp",
                          pct_10y=_r(_pct_rank(ten, now), 0), as_of=last_d.strftime("%Y-%m-%d")))
    move = prices["^MOVE"].dropna() if "^MOVE" in prices else None
    move_pct_1y = None
    if move is not None and len(move) > 260:
        last_d = move.index[-1]
        now = float(move.iloc[-1])
        w13 = _asof(move, last_d - pd.Timedelta(weeks=13))
        ten = move.loc[last_d - pd.DateOffset(years=10):].values
        move_pct_1y = _pct_rank(move.loc[last_d - pd.DateOffset(years=1):].values, now)
        under.append(dict(key="move", label="MOVE index", sub="Treasury-market volatility", now=_r(now, 0), unit="",
                          chg_13w=_r(now - w13, 0) if w13 is not None else None, chg_unit="",
                          pct_10y=_r(_pct_rank(ten, now), 0), as_of=last_d.strftime("%Y-%m-%d")))

    two_ten = next((x for x in slopes if x["key"] == "2s10s"), None)
    real = next((x for x in under if x["key"] == "real10"), None)
    mv = next((x for x in under if x["key"] == "move"), None)
    parts = []
    if two_ten:
        sentence = f"The 2s10s curve is {two_ten['state'].lower()} at {two_ten['now_bp']:+.0f} bp"
        if move_name and move_name != "little change in slope":
            sentence += f", a {move_name} over 13 weeks ({move_text})"
        parts.append(sentence)
    if real:
        parts.append(f"the 10-year real yield is {real['now']:.2f}% ({_ordinal(real['pct_10y'])} percentile of 10 years)")
    if mv:
        parts.append(f"Treasury volatility (MOVE) is {mv['now']:.0f} ({_ordinal(_r(move_pct_1y, 0))} percentile of the last year)")
    summary = "; ".join(parts) + "." if parts else None
    if summary:
        summary = summary[0].upper() + summary[1:]

    move_line = None
    if move_name:
        move_line = (f"{move_name[0].upper() + move_name[1:]} over 13 weeks - {move_text}."
                     if move_name != "little change in slope" else "Little change in the curve's slope over 13 weeks.")
        if two_ten and two_ten["last_inverted"] and not two_ten["inverted_now"]:
            move_line += f" 2s10s was last inverted on {_nice_date(two_ten['last_inverted'])}."
    return dict(
        summary=summary, yields=rows, slopes=slopes, move=dict(name=move_name, text=move_text, line=move_line),
        under=under,
        curve=dict(tenors=[label for label, fid in TENORS if s(fid) is not None], now=now_curve, weeks13=ago13, year1=ago52,
                   dates=curve_dates),
        slope_history=slope_hist,
    )


def _nice_date(iso):
    d = pd.Timestamp(iso)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def _ordinal(v):
    if v is None:
        return "--"
    n = int(round(v))
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def build_report(prices: pd.DataFrame, fred: dict, quadrant: dict | None):
    prices = prices.sort_index()
    cards = []
    for t, name, ppy in (("SPY", "S&P 500 (SPY)", 252), ("GLD", "Gold (GLD)", 252), ("BTC-USD", "Bitcoin", 365)):
        if t in prices:
            c = asset_card(prices[t], name, t, ppy)
            if c:
                cards.append(c)
    regime = monthly_regime(quadrant)
    cross = market_cross_check(prices, fred)
    if cross and regime:
        cross["agrees_with_monthly"] = cross["quadrant"] == regime["quadrant"]
        cross["monthly_name"] = regime["name"]
    def latest(series):
        if series is None or series.empty:
            return None
        return dict(value=_r(series.iloc[-1], 2), as_of=series.index[-1].date().isoformat())

    claims, _ = _cross_source("fred:ICSA", prices, fred)
    return dict(regime=regime, assets=cards, cross_check=cross, rates=rates(fred, prices) if fred else None,
                gdp_now=latest(fred.get("GDPNOW")), jobless_claims=latest(claims))
