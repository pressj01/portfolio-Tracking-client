"""VIX tab: the volatility term structure, its ratios, the volatility premium,
and skew / tail pricing.

Built from public Yahoo Finance index data (VIX9D, VIX, VIX3M, VIX6M, SKEW,
VVIX and the S&P 500) plus one S&P 500 option chain for the 25-delta skew.
The report functions are pure computation on data the caller passes in; the
small database helpers at the bottom keep the once-a-day SPX skew log.
Describes conditions only; it does not recommend positions.
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

TERMS = [
    ("VIX9D", "^VIX9D", "9 days"),
    ("VIX", "^VIX", "30 days"),
    ("VIX3M", "^VIX3M", "3 months"),
    ("VIX6M", "^VIX6M", "6 months"),
]
SPX = "^GSPC"
SKEW_INDEX = "^SKEW"
VVIX = "^VVIX"
PRICE_TICKERS = [t for _, t, _ in TERMS] + [SKEW_INDEX, VVIX, SPX]
HISTORY_START = "2011-01-01"  # VIX9D begins in 2011; ten years of percentiles plus room

YEAR = 252
REALIZED_WINDOW = 21
TARGET_DTE = 30
SKEW_TICKER = "^SPX"
SKEW_SOURCE = "vix_tab"
RISK_FREE = 0.0375
SPX_DIVIDEND_YIELD = 0.013
MIN_SKEW_LOG_DAYS = 20


def _r(v, nd=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, nd) + 0.0


def pct_rank(history, value):
    """Empirical 0-100 percentile of value within history (ties count half)."""
    vals = np.asarray([v for v in history if v is not None], dtype=float)
    vals = vals[~np.isnan(vals)]
    if not len(vals) or value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return float(((vals < value).sum() + 0.5 * (vals == value).sum()) / len(vals) * 100)


def _window(series: pd.Series, years: int) -> pd.Series:
    s = series.dropna()
    if s.empty:
        return s
    return s.loc[s.index[-1] - pd.DateOffset(years=years):]


def _pcts(series: pd.Series, value):
    return (_r(pct_rank(_window(series, 1).values, value), 0),
            _r(pct_rank(_window(series, 10).values, value), 0))


def _asof(series: pd.Series, when):
    s = series.dropna().loc[:when]
    return float(s.iloc[-1]) if len(s) else None


# ── Classification ──────────────────────────────────────────────────────────

def curve_state(ratio):
    """State of the curve from VIX / VIX3M."""
    if ratio is None:
        return None
    if ratio < 0.85:
        return "Calm"
    if ratio < 0.95:
        return "Normal"
    if ratio < 1.0:
        return "Flattening"
    return "Inverted"


CURVE_TEXT = {
    "Calm": "steep contango - near-term fear priced well below 3-month fear",
    "Normal": "ordinary upward slope",
    "Flattening": "near-term fear catching up with 3-month fear",
    "Inverted": "near-term fear priced above 3-month fear, typical of selloffs",
}


def vix_level(vix):
    if vix is None:
        return None
    if vix < 15:
        return "low"
    if vix < 20:
        return "normal"
    if vix < 30:
        return "elevated"
    return "high"


# ── Pieces of the report ────────────────────────────────────────────────────

def _series(closes: pd.DataFrame, ticker: str) -> pd.Series:
    if ticker not in closes.columns:
        return pd.Series(dtype=float)
    return closes[ticker].dropna().astype(float)


def term_structure(closes: pd.DataFrame):
    rows, curve = [], {"labels": [], "now": [], "prior": [], "week": [], "month": []}
    last_day = None
    for key, ticker, horizon in TERMS:
        s = _series(closes, ticker)
        if s.empty:
            continue
        last_day = max(last_day, s.index[-1]) if last_day is not None else s.index[-1]
    if last_day is None:
        return rows, curve, None
    for key, ticker, horizon in TERMS:
        s = _series(closes, ticker)
        now = float(s.iloc[-1]) if len(s) else None
        prior = float(s.iloc[-2]) if len(s) > 1 else None
        p1, p10 = _pcts(s, now) if now is not None else (None, None)
        rows.append(dict(key=key, horizon=horizon, now=_r(now), chg=_r(now - prior) if now is not None and prior is not None else None,
                         pct_1y=p1, pct_10y=p10, as_of=s.index[-1].strftime("%Y-%m-%d") if len(s) else None, source="Yahoo"))
        curve["labels"].append(f"{key} · {horizon}")
        curve["now"].append(_r(now))
        curve["prior"].append(_r(prior))
        curve["week"].append(_r(_asof(s, last_day - pd.Timedelta(days=7))))
        curve["month"].append(_r(_asof(s, last_day - pd.DateOffset(months=1))))
    return rows, curve, last_day


def _ratio_history(series: pd.Series, years=10):
    s = _window(series, years)
    return dict(dates=[d.strftime("%Y-%m-%d") for d in s.index], values=[_r(v, 3) for v in s.values])


def ratios(closes: pd.DataFrame):
    vix, vix9d, vix3m, vix6m = (_series(closes, t) for t in ("^VIX", "^VIX9D", "^VIX3M", "^VIX6M"))
    out = {}
    vix_3m = (vix / vix3m).dropna()
    near = (vix9d / vix).dropna()
    for key, label, note, s in (("vix_vix3m", "VIX / VIX3M", "≥1 = inverted", vix_3m),
                                ("vix9d_vix", "VIX9D / VIX", ">1 = near-term stress", near)):
        if s.empty:
            out[key] = None
            continue
        now = float(s.iloc[-1])
        p1, p10 = _pcts(s, now)
        out[key] = dict(label=label, note=note, now=_r(now, 2), pct_1y=p1, pct_10y=p10, history=_ratio_history(s))
    slope = (vix6m - vix).dropna()
    out["slope"] = dict(label="VIX6M − VIX", note="curve slope", now=_r(slope.iloc[-1]) if len(slope) else None)
    last_year = vix_3m.iloc[-YEAR:] if len(vix_3m) else vix_3m
    out["days_inverted"] = int((last_year >= 1.0).sum())
    out["days_counted"] = int(len(last_year))
    return out


def realized_vol(spx: pd.Series, window=REALIZED_WINDOW) -> pd.Series:
    rets = np.log(spx.dropna()).diff()
    return rets.rolling(window).std() * math.sqrt(YEAR) * 100


def volatility_premium(closes: pd.DataFrame):
    vix = _series(closes, "^VIX")
    spx = _series(closes, SPX)
    if vix.empty or len(spx) < REALIZED_WINDOW + 2:
        return None
    rv = realized_vol(spx)
    prem = (vix - rv).dropna()
    if prem.empty:
        return None
    now = float(prem.iloc[-1])
    p1, p10 = _pcts(prem, now)
    ten = _window(prem, 10)
    hist = _window(prem, 10)
    return dict(
        vix=_r(vix.iloc[-1]), realized=_r(rv.dropna().iloc[-1]), premium=_r(now, 1),
        pct_1y=p1, pct_10y=p10, avg_10y=_r(ten.mean(), 1),
        days_below_zero=int((prem.iloc[-YEAR:] < 0).sum()),
        as_of=prem.index[-1].strftime("%Y-%m-%d"),
        history=dict(dates=[d.strftime("%Y-%m-%d") for d in hist.index], values=[_r(v, 2) for v in hist.values]),
    )


def tail_indexes(closes: pd.DataFrame):
    out = {}
    for key, ticker in (("skew_index", SKEW_INDEX), ("vvix", VVIX)):
        s = _series(closes, ticker)
        if s.empty:
            out[key] = None
            continue
        now = float(s.iloc[-1])
        p1, p10 = _pcts(s, now)
        out[key] = dict(now=_r(now), pct_1y=p1, pct_10y=p10, as_of=s.index[-1].strftime("%Y-%m-%d"))
    vix = _series(closes, "^VIX")
    if out.get("vvix") and len(vix):
        out["vvix_vix"] = _r(out["vvix"]["now"] / float(vix.iloc[-1]), 2)
    else:
        out["vvix_vix"] = None
    return out


# ── SPX 25-delta skew from one option chain ─────────────────────────────────

def pick_expiration(expirations, today: date, target=TARGET_DTE, lo=14, hi=60):
    best = None
    for e in expirations or []:
        try:
            dte = (date.fromisoformat(str(e)[:10]) - today).days
        except ValueError:
            continue
        if lo <= dte <= hi and (best is None or abs(dte - target) < abs(best[1] - target)):
            best = (str(e)[:10], dte)
    return best


def chain_legs(frame, option_type: str, spot: float, dte: int, live: bool):
    """Turn a yfinance chain frame into legs with IV solved from the quote and a
    Black-Scholes delta. Uses the bid/ask mid when both sides are quoted,
    otherwise (outside market hours) the last trade."""
    from options_pricing import black_scholes, implied_vol

    legs = []
    if frame is None or getattr(frame, "empty", True) or not spot or dte <= 0:
        return legs
    T = dte / 365.0
    for r in frame.to_dict("records"):
        k = r.get("strike")
        try:
            k = float(k)
        except (TypeError, ValueError):
            continue
        if not 0.75 * spot <= k <= 1.15 * spot:
            continue
        bid, ask, last = (float(r.get(c) or 0) for c in ("bid", "ask", "lastPrice"))
        price = (bid + ask) / 2 if bid > 0 and ask > 0 else (0 if live else last)
        if not price or price <= 0 or math.isnan(price):
            continue
        iv = implied_vol(price, spot, k, T, RISK_FREE, SPX_DIVIDEND_YIELD, option_type)
        if iv is None or not 0.02 <= iv <= 3.0:
            continue
        delta = black_scholes(spot, k, T, RISK_FREE, SPX_DIVIDEND_YIELD, iv, option_type).get("delta")
        legs.append(dict(strike=k, iv=iv, delta=delta))
    return legs


def _strike_near_delta(legs, target):
    usable = [l for l in legs if l.get("delta") is not None]
    if not usable:
        return None
    return min(usable, key=lambda l: abs(abs(l["delta"]) - target))["strike"]


def spx_skew(puts, calls, expiration, dte, live: bool, source_label="Yahoo"):
    from option_skew_history import calculate_skew_metrics

    m = calculate_skew_metrics(puts, calls)
    if m.get("skew") is None:
        return None
    atm = [v for v in (m.get("put_atm_iv"), m.get("call_atm_iv")) if v is not None]
    atm_iv = sum(atm) / len(atm) if atm else None
    p25, c25 = m.get("put_25_delta_iv"), m.get("call_25_delta_iv")
    return dict(
        skew=_r(m["skew"], 1),
        put_25_iv=_r(p25 * 100 if p25 else None),
        atm_iv=_r(atm_iv * 100 if atm_iv else None),
        call_25_iv=_r(c25 * 100 if c25 else None),
        put_atm_ratio=_r(p25 / atm_iv, 2) if p25 and atm_iv else None,
        put_strike=_strike_near_delta(puts, 0.25), call_strike=_strike_near_delta(calls, 0.25),
        expiration=expiration, dte=dte, source=source_label, live=live,
    )


# ── Assembled report ────────────────────────────────────────────────────────

def summary(levels, rat, prem, tail, skew):
    vix_row = next((r for r in levels if r["key"] == "VIX"), None)
    vix = vix_row["now"] if vix_row else None
    v3 = (rat.get("vix_vix3m") or {})
    near = (rat.get("vix9d_vix") or {})
    state = curve_state(v3.get("now"))
    level = vix_level(vix)
    title = "VIX curve: " + " · ".join(x for x in (state, level) if x) if state else "VIX curve: data unavailable"
    bits = []
    if v3.get("now") is not None:
        bits.append(f"VIX / VIX3M {v3['now']:.2f}" + (f" ({_ord(v3['pct_1y'])} percentile of the last year)" if v3.get('pct_1y') is not None else ""))
    if near.get("now") is not None:
        bits.append(f"VIX9D / VIX {near['now']:.2f}")
    if rat.get("days_counted"):
        bits.append(f"inverted on {rat['days_inverted']} of the last ~{rat['days_counted']} trading days")
    line2 = []
    if prem:
        line2.append(f"Volatility premium {prem['premium']:+.1f} points" + (f" ({_ord(prem['pct_1y'])} percentile of the last year)" if prem.get("pct_1y") is not None else ""))
    if skew:
        line2.append(f"SPX put skew {skew['skew']:+.1f}")
    if tail.get("skew_index"):
        line2.append(f"SKEW {tail['skew_index']['now']:.0f}")
    if tail.get("vvix"):
        line2.append(f"VVIX {tail['vvix']['now']:.0f}")
    flags = []
    if near.get("now") is not None and near["now"] >= 1.05:
        flags.append("VIX9D is 5%+ above VIX - stress building in the next week or two")
    if prem and prem["premium"] is not None and prem["premium"] < 0:
        flags.append("Realized volatility is running above implied - the index is moving more than options price")
    return dict(title=title, state=state, level=level, state_text=CURVE_TEXT.get(state),
                line1=" · ".join(bits), line2=" · ".join(line2), flags=flags)


def _ord(v):
    if v is None:
        return "--"
    k = int(round(v))
    suf = "th" if 10 <= k % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(k % 10, "th")
    return f"{k}{suf}"


def build_report(closes: pd.DataFrame, skew: dict | None = None, skew_log: dict | None = None) -> dict:
    closes = closes.sort_index()
    levels, curve, last_day = term_structure(closes)
    if not levels:
        raise ValueError("VIX index data is unavailable right now")
    rat = ratios(closes)
    prem = volatility_premium(closes)
    tail = tail_indexes(closes)
    return dict(
        as_of=last_day.strftime("%Y-%m-%d") if last_day is not None else None,
        summary=summary(levels, rat, prem, tail, skew),
        levels=levels, curve=curve, ratios=rat, premium=prem, tail=tail,
        spx_skew=skew, skew_log=skew_log or {"observations": 0, "rank": None, "needed": MIN_SKEW_LOG_DAYS},
    )


# ── SPX skew log (one reading per trading day, market hours only) ───────────

def skew_log(value, *, record: bool, expiration=None, dte=None, today: date | None = None):
    """Save today's reading when ``record`` (market hours) and return the
    log's percentile metadata. Outside market hours nothing is written and the
    current reading is ranked against the saved days only."""
    from option_skew_history import _ensure_table, record_skew_snapshot
    from option_iv_history import calculate_percentile_rank
    from config import get_connection

    day = today or date.today()
    if record and value is not None:
        meta = record_skew_snapshot(SKEW_TICKER, {"skew": value}, expiration, observed_on=day,
                                    source=SKEW_SOURCE, min_observations=MIN_SKEW_LOG_DAYS, dte=dte)["skew"]
        return {"observations": meta["observations"], "rank": _r(meta["rank"], 0), "needed": MIN_SKEW_LOG_DAYS}
    conn = get_connection()
    try:
        _ensure_table(conn)
        rows = conn.execute(
            "SELECT skew FROM option_skew_history WHERE ticker = ? AND source = ? AND observed_on >= date(?, '-365 days')",
            (SKEW_TICKER, SKEW_SOURCE, day.isoformat())).fetchall()
    finally:
        conn.close()
    hist = [r[0] for r in rows if r[0] is not None]
    rank = calculate_percentile_rank(hist, value) if value is not None and len(hist) >= MIN_SKEW_LOG_DAYS else None
    return {"observations": len(hist), "rank": _r(rank, 0), "needed": MIN_SKEW_LOG_DAYS}
