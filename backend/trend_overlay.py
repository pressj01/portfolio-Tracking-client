"""Trend Overlay tab: a regime + momentum position guide for ~60 ETFs.

Two readings decide each ETF's row:

* Market regime - the growth/inflation quadrant that the market itself is
  confirming. Six growth indicators (S&P 500, discretionary vs. staples,
  industrials vs. utilities, copper vs. gold, high yield vs. Treasurys, small
  vs. large caps) and five inflation indicators (TIPS vs. Treasurys,
  commodities, energy vs. the S&P 500, Treasury prices inverted, copper) each
  get a trend state. Growth is "up" when more growth indicators trend up than
  down, likewise inflation, and the quadrant follows. A new quadrant has to
  hold for CONFIRM_DAYS sessions before it takes over.
* Trend state - a volatility-adjusted momentum score: the 1-, 3- and 6-month
  log returns, each divided by the volatility expected over that span, then
  averaged. Bullish above +ENTER, bearish below -ENTER, and a state is only
  left once the score crosses back through +/-EXIT, which keeps it from
  flickering around the line.

Each ETF belongs to a bucket with an expected direction in each regime
(BUCKETS). The row's position:

  trend agrees with the regime's direction  -> Long / Short, max position
  trend neutral, regime has a direction     -> Long / Short, half position
                                               (no half shorts for equities
                                               or crypto)
  trend opposes the regime, or no view      -> No position

The accuracy section scores this regime call against the Regime Quadrants
tab's two maps on the same weeks, and the position rules against trend-only,
regime-only and buy-and-hold versions of themselves.

Everything here is pure computation on prices (and the Quadrants tab's FRED
history) that the caller passes in. It describes conditions and history; it
does not recommend positions.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import regime_backtest as rb

LOOKBACKS = (21, 63, 126)   # 1, 3 and 6 months of sessions
VOL_WINDOW = 63
ENTER = 0.5
EXIT = 0.25
CONFIRM_DAYS = 5
FORWARD_DAYS = 21
TRADING_DAYS = 252
WEEKS_PER_YEAR = 52
HISTORY_START = "2005-01-01"
ROLLING_WEEKS = 52
CHANGE_SESSIONS = 10

QUADS = {
    1: {"name": "Goldilocks", "g": 1, "i": -1, "text": "Growth accelerating, inflation decelerating"},
    2: {"name": "Reflation", "g": 1, "i": 1, "text": "Growth and inflation both accelerating"},
    3: {"name": "Stagflation", "g": -1, "i": 1, "text": "Growth decelerating, inflation accelerating"},
    4: {"name": "Deflation", "g": -1, "i": -1, "text": "Growth and inflation both decelerating"},
}

# Expected direction in (Goldilocks, Reflation, Stagflation, Deflation):
# +1 long, -1 short, 0 no view. `equity_like` rows never take half shorts.
BUCKETS = {
    "broad_equity":     {"label": "Broad equity",        "expect": (1, 1, -1, -1), "equity_like": True},
    "growth_equity":    {"label": "Growth equity",       "expect": (1, 1, -1, -1), "equity_like": True},
    "cyclical_equity":  {"label": "Cyclical equity",     "expect": (1, 1, -1, -1), "equity_like": True},
    "commodity_equity": {"label": "Commodity equity",    "expect": (0, 1, 1, -1), "equity_like": True},
    "defensive_equity": {"label": "Defensive equity",    "expect": (0, 0, 1, 1), "equity_like": True},
    "rate_equity":      {"label": "Rate-sensitive equity", "expect": (1, 0, -1, 0), "equity_like": True},
    "long_bonds":       {"label": "Treasurys",           "expect": (1, -1, -1, 1), "equity_like": False},
    "short_bonds":      {"label": "Short Treasurys",     "expect": (0, 0, 0, 1), "equity_like": False},
    "tips":             {"label": "Inflation-linked",    "expect": (0, 1, 1, 0), "equity_like": False},
    "ig_credit":        {"label": "IG credit",           "expect": (1, 0, -1, 0), "equity_like": False},
    "hy_credit":        {"label": "Spread credit",       "expect": (1, 1, -1, -1), "equity_like": False},
    "commodities":      {"label": "Commodities",         "expect": (-1, 1, 1, -1), "equity_like": False},
    "gold":             {"label": "Gold",                "expect": (0, 1, 1, 1), "equity_like": False},
    "silver":           {"label": "Silver",              "expect": (0, 1, 1, -1), "equity_like": False},
    "us_dollar":        {"label": "US dollar",           "expect": (-1, -1, 1, 1), "equity_like": False},
    "pro_cyclical_fx":  {"label": "Pro-cyclical FX",     "expect": (1, 1, -1, -1), "equity_like": False},
    "safe_haven_fx":    {"label": "Safe-haven FX",       "expect": (-1, -1, 0, 1), "equity_like": False},
    "crypto":           {"label": "Crypto",              "expect": (1, 1, -1, -1), "equity_like": True},
}

UNIVERSE = [
    ("US Equity Sectors", [
        ("SPY", "S&P 500", "broad_equity"),
        ("XLC", "Communication Services", "growth_equity"),
        ("XLY", "Consumer Discretionary", "cyclical_equity"),
        ("XLP", "Consumer Staples", "defensive_equity"),
        ("XLE", "Energy", "commodity_equity"),
        ("XLF", "Financials", "cyclical_equity"),
        ("XLV", "Health Care", "defensive_equity"),
        ("XLI", "Industrials", "cyclical_equity"),
        ("XLB", "Materials", "commodity_equity"),
        ("XLRE", "Real Estate", "rate_equity"),
        ("XLK", "Technology", "growth_equity"),
        ("XLU", "Utilities", "defensive_equity"),
    ]),
    ("Equity Factors", [
        ("QQQ", "Nasdaq 100", "growth_equity"),
        ("IWM", "Small Caps", "cyclical_equity"),
        ("RSP", "Equal-Weight S&P 500", "cyclical_equity"),
        ("SPHB", "High Beta", "cyclical_equity"),
        ("SPLV", "Low Volatility", "defensive_equity"),
        ("MTUM", "Momentum", "broad_equity"),
        ("QUAL", "Quality", "broad_equity"),
        ("VTV", "Value", "cyclical_equity"),
        ("VUG", "Growth", "growth_equity"),
        ("SCHD", "Dividend Equity", "defensive_equity"),
    ]),
    ("Geographies", [
        ("VT", "Global Equities", "broad_equity"),
        ("EFA", "Developed ex-US", "cyclical_equity"),
        ("EZU", "Eurozone", "cyclical_equity"),
        ("EWJ", "Japan", "cyclical_equity"),
        ("EEM", "Emerging Markets", "cyclical_equity"),
        ("FXI", "China", "cyclical_equity"),
        ("INDA", "India", "cyclical_equity"),
        ("EWZ", "Brazil", "commodity_equity"),
        ("EWC", "Canada", "commodity_equity"),
    ]),
    ("Fixed Income", [
        ("SHY", "1-3yr Treasurys", "short_bonds"),
        ("IEF", "7-10yr Treasurys", "long_bonds"),
        ("TLT", "20+yr Treasurys", "long_bonds"),
        ("TIP", "TIPS", "tips"),
        ("LQD", "Investment Grade Credit", "ig_credit"),
        ("HYG", "High Yield Credit", "hy_credit"),
        ("BKLN", "Leveraged Loans", "hy_credit"),
        ("EMB", "EM USD Bonds", "hy_credit"),
    ]),
    ("Macro Exposures", [
        ("DBC", "Commodities", "commodities"),
        ("USO", "Crude Oil", "commodities"),
        ("DBB", "Base Metals", "commodities"),
        ("DBA", "Agriculture", "commodities"),
        ("GLD", "Gold", "gold"),
        ("SLV", "Silver", "silver"),
        ("UUP", "US Dollar", "us_dollar"),
        ("FXE", "Euro", "pro_cyclical_fx"),
        ("FXA", "Australian Dollar", "pro_cyclical_fx"),
        ("FXY", "Japanese Yen", "safe_haven_fx"),
        ("BTC-USD", "Bitcoin", "crypto"),
        ("ETH-USD", "Ethereum", "crypto"),
    ]),
]
ROWS = [(t, name, bucket, group) for group, rows in UNIVERSE for t, name, bucket in rows]
TICKER_INFO = {t: {"name": name, "bucket": bucket, "group": group} for t, name, bucket, group in ROWS}
UNIVERSE_TICKERS = [t for t, *_ in ROWS]

# (numerator, denominator or None, sign, label). Sign -1 reads a falling price as "up".
GROWTH_INDICATORS = [
    ("SPY", None, 1, "S&P 500"),
    ("XLY", "XLP", 1, "Discretionary vs. Staples"),
    ("XLI", "XLU", 1, "Industrials vs. Utilities"),
    ("HG=F", "GC=F", 1, "Copper vs. Gold"),
    ("HYG", "IEF", 1, "High Yield vs. Treasurys"),
    ("IWM", "SPY", 1, "Small vs. Large Caps"),
]
INFLATION_INDICATORS = [
    ("TIP", "IEF", 1, "TIPS vs. Treasurys"),
    ("DBC", None, 1, "Commodities"),
    ("XLE", "SPY", 1, "Energy vs. S&P 500"),
    ("IEF", None, -1, "Treasury yields (IEF inverted)"),
    ("HG=F", None, 1, "Copper"),
]
INDICATOR_TICKERS = sorted({t for a, b, *_ in GROWTH_INDICATORS + INFLATION_INDICATORS for t in (a, b) if t})
ALL_TICKERS = sorted(set(UNIVERSE_TICKERS) | set(INDICATOR_TICKERS) | set(rb.ALL_TICKERS))

TRADES = {
    "LONG_MAX": {"label": "Long · Max", "exposure": 1.0},
    "LONG_HALF": {"label": "Long · Half", "exposure": 0.5},
    "NONE": {"label": "No position", "exposure": 0.0},
    "SHORT_HALF": {"label": "Short · Half", "exposure": -0.5},
    "SHORT_MAX": {"label": "Short · Max", "exposure": -1.0},
}
EXPOSURE_TRADE = {v["exposure"]: k for k, v in TRADES.items()}
STATE_LABEL = {1: "Bullish", 0: "Neutral", -1: "Bearish"}
EXPECT_LABEL = {1: "Long", 0: "No view", -1: "Short"}

METHODS = {
    "overlay": "Trend Overlay (regime + trend)",
    "trend_only": "Trend only",
    "regime_only": "Regime only",
    "buy_hold": "Buy and hold",
}
REGIME_METHODS = {
    "overlay": "Trend Overlay regime",
    "market": "Market Price Map",
    "econ": "Economic Data Map",
}


# ── small helpers ────────────────────────────────────────────────────────────

def _r(v, nd=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, nd) + 0.0


def _d(ts):
    return None if ts is None or pd.isna(ts) else pd.Timestamp(ts).strftime("%Y-%m-%d")


def daily_panel(close: pd.DataFrame) -> pd.DataFrame:
    """Closes on the US trading calendar (SPY's sessions).

    Crypto and futures trade on other days; each is carried forward to the
    session it is read on, so a Monday close for bitcoin includes its weekend.
    """
    close = close.sort_index()
    close.index = pd.DatetimeIndex(close.index).tz_localize(None).normalize()
    close = close[~close.index.duplicated(keep="last")]
    if "SPY" not in close.columns:
        raise ValueError("S&P 500 prices are unavailable right now")
    sessions = close["SPY"].dropna().index
    full = close.reindex(close.index.union(sessions)).ffill(limit=5)
    return full.reindex(sessions)


# ── trend state ──────────────────────────────────────────────────────────────

def vams_score(close: pd.Series) -> pd.Series:
    """Volatility-adjusted momentum: mean of log return / expected move over 1, 3, 6 months."""
    s = close.dropna()
    s = s[s > 0]
    if len(s) < max(LOOKBACKS) + 2:
        return pd.Series(np.nan, index=close.index)
    lr = np.log(s)
    vol = lr.diff().rolling(VOL_WINDOW, min_periods=VOL_WINDOW).std()
    parts = [(lr - lr.shift(n)) / (vol * np.sqrt(n)) for n in LOOKBACKS]
    score = pd.concat(parts, axis=1).mean(axis=1, skipna=False)
    return score.replace([np.inf, -np.inf], np.nan).reindex(close.index)


def vams_states(score: pd.Series, enter=ENTER, exit_=EXIT) -> pd.Series:
    """+1 bullish, 0 neutral, -1 bearish, with a hysteresis band between exit and enter."""
    vals = score.to_numpy(dtype=float)
    out = np.full(len(vals), np.nan)
    cur = 0
    for k, v in enumerate(vals):
        if not np.isfinite(v):
            cur = 0
            continue
        if cur == 1 and v < exit_:
            cur = 0
        elif cur == -1 and v > -exit_:
            cur = 0
        if cur == 0:
            if v >= enter:
                cur = 1
            elif v <= -enter:
                cur = -1
        out[k] = cur
    return pd.Series(out, index=score.index)


def rsi(close: pd.Series, n=14) -> pd.Series:
    s = close.dropna()
    delta = s.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / down.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    out[(down == 0) & (up > 0)] = 100.0
    return out.reindex(close.index)


def state_panel(panel: pd.DataFrame, tickers) -> tuple[pd.DataFrame, pd.DataFrame]:
    scores, states = {}, {}
    for t in tickers:
        if t not in panel.columns:
            continue
        sc = vams_score(panel[t])
        scores[t] = sc
        states[t] = vams_states(sc)
    return pd.DataFrame(scores, index=panel.index), pd.DataFrame(states, index=panel.index)


# ── market regime ────────────────────────────────────────────────────────────

def _indicator_series(panel, num, den):
    if num not in panel.columns or (den and den not in panel.columns):
        return None
    return panel[num] / panel[den] if den else panel[num]


def indicator_states(panel: pd.DataFrame):
    """Per indicator: its score and state, signed so +1 means growth / inflation rising."""
    out = []
    for axis, items in (("growth", GROWTH_INDICATORS), ("inflation", INFLATION_INDICATORS)):
        for num, den, sign, label in items:
            s = _indicator_series(panel, num, den)
            if s is None:
                continue
            score = vams_score(s)
            out.append({"axis": axis, "label": label, "num": num, "den": den, "sign": sign,
                        "score": score * sign, "state": vams_states(score) * sign})
    return out


def _confirm(raw: pd.Series, days=CONFIRM_DAYS):
    confirmed = candidate = None
    streak = 0
    hist = []
    for q in raw.to_numpy():
        if not np.isfinite(q):
            hist.append(confirmed if confirmed is not None else np.nan)
            continue
        streak = streak + 1 if q == candidate else 1
        candidate = q
        if streak >= days:
            confirmed = q
        hist.append(confirmed if confirmed is not None else np.nan)
    return pd.Series(hist, index=raw.index, dtype=float), candidate, streak


def regime_history(panel: pd.DataFrame, indicators=None) -> pd.DataFrame:
    """Daily axis votes, the raw quadrant and the confirmed quadrant."""
    indicators = indicators if indicators is not None else indicator_states(panel)
    cols = {}
    for axis in ("growth", "inflation"):
        states = pd.concat([x["state"] for x in indicators if x["axis"] == axis], axis=1)
        need = math.ceil(states.shape[1] / 2)
        vote = states.mean(axis=1).where(states.notna().sum(axis=1) >= need)
        cols[f"{axis}_vote"] = vote
        direction = np.sign(vote).replace(0, np.nan).ffill()
        cols[f"{axis}_dir"] = direction.where(vote.notna())
    df = pd.DataFrame(cols, index=panel.index)
    raw = pd.Series(np.nan, index=df.index)
    ok = df["growth_dir"].notna() & df["inflation_dir"].notna()
    raw[ok] = [rb.classify(g, i) for g, i in zip(df.loc[ok, "growth_dir"], df.loc[ok, "inflation_dir"])]
    df["raw_quad"] = raw
    df["quad"], _, _ = _confirm(raw)
    return df


def confirming_shares(indicators, when) -> dict:
    """Share of indicators consistent with each quadrant on one date."""
    out = {}
    for q, spec in QUADS.items():
        hits = n = 0
        for x in indicators:
            st = x["state"].get(when)
            if st is None or not np.isfinite(st):
                continue
            n += 1
            want = spec["g"] if x["axis"] == "growth" else spec["i"]
            hits += int(st == want)
        out[q] = _r(hits / n * 100, 0) if n else None
    return out


# ── positions ────────────────────────────────────────────────────────────────

def expectation_panel(quad: pd.Series, tickers) -> pd.DataFrame:
    """Each ticker's expected direction under the confirmed regime (NaN before one exists)."""
    out = {}
    for t in tickers:
        exp = BUCKETS[TICKER_INFO[t]["bucket"]]["expect"]
        out[t] = quad.map(lambda q, e=exp: e[int(q) - 1] if np.isfinite(q) else np.nan)
    return pd.DataFrame(out, index=quad.index)


def overlay_exposure(expect: pd.DataFrame, states: pd.DataFrame) -> pd.DataFrame:
    """Position size per the rules in the module docstring: 1, 0.5, 0, -0.5 or -1."""
    states = states.reindex(columns=expect.columns)
    equity_like = np.array([BUCKETS[TICKER_INFO[t]["bucket"]]["equity_like"] for t in expect.columns], dtype=bool)
    equity_like = pd.DataFrame(np.broadcast_to(equity_like, expect.shape), index=expect.index, columns=expect.columns)
    full = (states == expect) & (expect != 0)
    half = (states == 0) & (expect != 0)
    half_short_blocked = half & (expect < 0) & equity_like
    expo = pd.DataFrame(0.0, index=expect.index, columns=expect.columns)
    expo = expo.mask(full, expect.astype(float))
    expo = expo.mask(half & ~half_short_blocked, expect.astype(float) * 0.5)
    return expo.where(expect.notna() & states.notna())


def trade_key(exposure) -> str | None:
    if exposure is None or not np.isfinite(exposure):
        return None
    return EXPOSURE_TRADE.get(float(exposure), "NONE")


def _since(series: pd.Series):
    """Date the last value of `series` began, and the value before it."""
    s = series.dropna()
    if s.empty:
        return None, None
    last = s.iloc[-1]
    changed = s.ne(last)
    if not changed.any():
        return s.index[0], None
    k = int(np.flatnonzero(changed.to_numpy())[-1])
    return s.index[k + 1], s.iloc[k]


def build_report(close: pd.DataFrame) -> dict:
    panel = daily_panel(close)
    tickers = [t for t in UNIVERSE_TICKERS if t in panel.columns and panel[t].notna().any()]
    indicators = indicator_states(panel)
    reg = regime_history(panel, indicators)
    if reg["quad"].dropna().empty:
        raise ValueError("Not enough price history to read the market regime")
    scores, states = state_panel(panel, tickers)
    expect = expectation_panel(reg["quad"], tickers)
    expo = overlay_exposure(expect, states)

    as_of = panel.index[-1]
    quad = int(reg["quad"].iloc[-1])
    since, prev = _since(reg["quad"])
    _, candidate, streak = _confirm(reg["raw_quad"])
    pending = None
    if candidate is not None and np.isfinite(candidate) and int(candidate) != quad:
        pending = {"quad": int(candidate), "name": QUADS[int(candidate)]["name"],
                   "days": int(streak), "needed": CONFIRM_DAYS}

    weekly_quad = reg["quad"].resample("W-FRI").last().dropna()
    hist = weekly_quad[weekly_quad.index >= as_of - pd.Timedelta(days=730)]
    regime = {
        "quad": quad,
        "name": QUADS[quad]["name"],
        "text": QUADS[quad]["text"],
        "since": _d(since),
        "previous": int(prev) if prev is not None and np.isfinite(prev) else None,
        "previous_name": QUADS[int(prev)]["name"] if prev is not None and np.isfinite(prev) else None,
        "growth_vote": _r(reg["growth_vote"].iloc[-1], 2),
        "inflation_vote": _r(reg["inflation_vote"].iloc[-1], 2),
        "pending": pending,
        "shares": confirming_shares(indicators, as_of),
        "changes_last_year": int((reg["quad"].diff().fillna(0) != 0)[reg.index >= as_of - pd.Timedelta(days=365)].sum()),
        "indicators": [
            {"axis": x["axis"], "label": x["label"],
             "tickers": f"{x['num']}/{x['den']}" if x["den"] else x["num"],
             "score": _r(x["score"].iloc[-1], 2),
             "state": STATE_LABEL.get(int(x["state"].iloc[-1])) if np.isfinite(x["state"].iloc[-1]) else None}
            for x in indicators
        ],
        "history": [{"date": _d(d), "quad": int(q)} for d, q in hist.items()],
    }

    groups = []
    changes = []
    counts = {k: 0 for k in TRADES}
    recent_cut = panel.index[-min(CHANGE_SESSIONS, len(panel.index))]
    for group, rows in UNIVERSE:
        out_rows = []
        for t, name, bucket in rows:
            if t not in tickers:
                continue
            px = panel[t].dropna()
            e = expo[t]
            key = trade_key(e.iloc[-1])
            since_t, prev_e = _since(e)
            state = states[t].iloc[-1]
            if key:
                counts[key] += 1
            row = {
                "ticker": t, "name": name, "bucket": BUCKETS[bucket]["label"],
                "price": _r(px.iloc[-1], 2),
                "chg_1m": _r((px.iloc[-1] / px.iloc[-22] - 1) * 100, 1) if len(px) > 22 else None,
                "chg_3m": _r((px.iloc[-1] / px.iloc[-64] - 1) * 100, 1) if len(px) > 64 else None,
                "score": _r(scores[t].iloc[-1], 2),
                "state": STATE_LABEL.get(int(state)) if np.isfinite(state) else None,
                "rsi": _r(rsi(panel[t]).iloc[-1], 0),
                "expect": EXPECT_LABEL.get(int(expect[t].iloc[-1])) if np.isfinite(expect[t].iloc[-1]) else None,
                "trade": key,
                "trade_label": TRADES[key]["label"] if key else None,
                "exposure": TRADES[key]["exposure"] if key else None,
                "since": _d(since_t),
                "previous_trade": trade_key(prev_e) if prev_e is not None else None,
            }
            out_rows.append(row)
            if since_t is not None and since_t >= recent_cut and row["previous_trade"]:
                changes.append({"date": row["since"], "ticker": t, "name": name,
                                "from": TRADES[row["previous_trade"]]["label"], "to": row["trade_label"]})
        groups.append({"name": group, "rows": out_rows})
    changes.sort(key=lambda c: c["date"], reverse=True)

    return {
        "as_of": _d(as_of),
        "regime": regime,
        "groups": groups,
        "counts": counts,
        "changes": changes,
        "buckets": [{"key": k, "label": v["label"],
                     "expect": {QUADS[q]["name"]: EXPECT_LABEL[v["expect"][q - 1]] for q in QUADS},
                     "no_half_short": v["equity_like"]}
                    for k, v in BUCKETS.items()],
        "settings": {"lookbacks": list(LOOKBACKS), "vol_window": VOL_WINDOW, "enter": ENTER, "exit": EXIT,
                     "confirm_days": CONFIRM_DAYS},
    }


# ── accuracy: regime methods ─────────────────────────────────────────────────

def _hit_series(quads: pd.Series, forward: pd.DataFrame, cols) -> pd.Series:
    best = rb._best_asset(forward, cols)
    hits = (quads.map(rb.FAVORED) == best).astype(float)
    return hits.where(best.notna())


def _hit_summary(hits: pd.Series, horizon: int, chance=0.25):
    h = hits.dropna()
    n = int(len(h))
    if not n:
        return {"weeks": 0, "hit_pct": None, "edge_pts": None, "z": None}
    p = float(h.mean())
    # Overlapping forward windows are not independent; count one per horizon.
    n_eff = max(n / max(horizon, 1), 1)
    z = (p - chance) / math.sqrt(chance * (1 - chance) / n_eff)
    return {"weeks": n, "hit_pct": _r(p * 100, 1), "edge_pts": _r((p - chance) * 100, 1), "z": _r(z, 2)}


def regime_accuracy(panel: pd.DataFrame, overlay_quad: pd.Series, fred_history: dict | None,
                    horizon_weeks=4, start=None) -> dict:
    """Score the overlay's regime against the Quadrants tab's two maps on the same weeks."""
    horizon = int(horizon_weeks) if int(horizon_weeks) in rb.HORIZONS else 4
    weekly = rb.weekly_closes(panel)
    favored = list(rb.FAVORED.values())
    assets = [a for a in rb.ASSET_TICKERS if a in weekly.columns]
    next_ret = weekly[assets].pct_change(fill_method=None).shift(-1)
    forward = weekly[assets].shift(-horizon) / weekly[assets] - 1

    quads = {"overlay": overlay_quad.resample("W-FRI").last().reindex(weekly.index)}
    market = rb.market_signals(weekly)
    quads["market"] = market["quad"].reindex(weekly.index) if not market.empty else None
    econ = rb.econ_signals(fred_history, weekly.index)
    quads["econ"] = econ["quad"].reindex(weekly.index) if econ is not None and not econ.empty else None
    quads = {k: v for k, v in quads.items() if v is not None and v.notna().any()}

    weeks = weekly.index[forward[favored].notna().all(axis=1) & next_ret[favored].notna().all(axis=1)]
    for q in quads.values():
        weeks = weeks[q.reindex(weeks).notna().to_numpy()]
    if start:
        weeks = weeks[weeks >= pd.Timestamp(start)]
    if len(weeks) < 26:
        raise ValueError("Not enough overlapping history to compare the regime methods.")

    fw = forward.loc[weeks]
    nr = next_ret.loc[weeks]
    best = rb._best_asset(fw, favored)
    winner_share = best.value_counts(normalize=True)
    baseline = {"asset": winner_share.index[0], "hit_pct": _r(winner_share.iloc[0] * 100, 1)}

    methods = {}
    rolling = {}
    yearly = {}
    curves = {}
    for key, q in quads.items():
        qq = q.loc[weeks].astype(int)
        hits = _hit_series(qq, fw, favored)
        held = pd.Series([nr.at[d, rb.FAVORED[v]] for d, v in zip(weeks, qq)], index=weeks)
        methods[key] = {
            "label": REGIME_METHODS[key],
            **_hit_summary(hits, horizon),
            "switches_per_year": _r((qq.diff().fillna(0) != 0).sum() / (len(qq) / WEEKS_PER_YEAR), 1),
            "strategy": rb._stats(held),
            "by_quadrant": rb._quadrant_table(qq, fw, assets),
        }
        rolling[key] = [_r(v * 100, 1) for v in hits.rolling(ROLLING_WEEKS, min_periods=ROLLING_WEEKS).mean()]
        by_year = hits.groupby(hits.index.year).agg(["mean", "count"])
        yearly[key] = {int(y): _r(r["mean"] * 100, 1) for y, r in by_year.iterrows() if r["count"] >= 13}
        curves[key] = [_r(v, 4) for v in (1 + held.fillna(0)).cumprod()]
    eq = nr[favored].mean(axis=1)
    curves["equal_weight"] = [_r(v, 4) for v in (1 + eq.fillna(0)).cumprod()]

    agreement = {}
    keys = list(quads)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            same = quads[a].loc[weeks] == quads[b].loc[weeks]
            agreement[f"{a}|{b}"] = _r(same.mean() * 100, 1)

    years = sorted({y for v in yearly.values() for y in v})
    best_per_year = {}
    for y in years:
        vals = {k: yearly[k].get(y) for k in keys if yearly[k].get(y) is not None}
        best_per_year[y] = max(vals, key=vals.get) if vals else None
    wins = {k: sum(1 for v in best_per_year.values() if v == k) for k in keys}

    return {
        "horizon_weeks": horizon,
        "range": {"start": _d(weeks[0]), "end": _d(weeks[-1]), "weeks": int(len(weeks))},
        "chance_pct": 25.0,
        "baseline": baseline,
        "methods": methods,
        "agreement": agreement,
        "dates": [_d(d) for d in weeks],
        "rolling_hit_pct": rolling,
        "curves": curves,
        "equal_weight_stats": rb._stats(eq),
        "yearly_hit_pct": {k: {str(y): v for y, v in yearly[k].items()} for k in keys},
        "years": [str(y) for y in years],
        "year_wins": wins,
        "favored": rb.FAVORED,
    }


# ── accuracy: position methods ───────────────────────────────────────────────

def _daily_stats(r: pd.Series) -> dict | None:
    r = r.dropna()
    if len(r) < 20:
        return None
    curve = (1 + r).cumprod()
    years = len(r) / TRADING_DAYS
    cagr = curve.iloc[-1] ** (1 / years) - 1 if curve.iloc[-1] > 0 else None
    vol = r.std() * math.sqrt(TRADING_DAYS)
    peak = curve.cummax().clip(lower=1.0)
    dd = min(float((curve / peak - 1).min()), 0.0)
    sharpe = r.mean() / r.std() * math.sqrt(TRADING_DAYS) if r.std() > 0 else None
    return {
        "total_pct": _r((curve.iloc[-1] - 1) * 100, 1),
        "cagr_pct": _r(cagr * 100, 2) if cagr is not None else None,
        "volatility_pct": _r(vol * 100, 1),
        "sharpe": _r(sharpe, 2),
        "max_drawdown_pct": _r(dd * 100, 1),
        "calmar": _r(cagr / abs(dd), 2) if cagr is not None and dd < 0 else None,
    }


def method_exposures(expect: pd.DataFrame, states: pd.DataFrame, long_only=False) -> dict:
    states = states.reindex(columns=expect.columns)
    valid = expect.notna() & states.notna()
    out = {
        "overlay": overlay_exposure(expect, states),
        "trend_only": states.astype(float).where(valid),
        "regime_only": expect.astype(float).where(valid),
        "buy_hold": pd.DataFrame(1.0, index=expect.index, columns=expect.columns).where(valid),
    }
    if long_only:
        out = {k: v.clip(lower=0) for k, v in out.items()}
    return out


def _portfolio(expo: pd.DataFrame, rets: pd.DataFrame) -> pd.Series:
    """Equal weight across every ticker with a signal; each sleeve sized by its exposure.

    Exposure is set at the close and applied to the next session's return.
    Unused capital earns nothing (no cash yield), which understates the
    methods that sit out more often.
    """
    held = expo.shift(1)
    contrib = held * rets
    n = held.notna().sum(axis=1)
    return (contrib.sum(axis=1, min_count=1) / n.replace(0, np.nan))


def position_accuracy(panel: pd.DataFrame, expect: pd.DataFrame, states: pd.DataFrame,
                      long_only=False, start=None, tickers=None) -> dict:
    tickers = [t for t in (tickers or expect.columns) if t in expect.columns]
    expect = expect[tickers]
    states = states.reindex(columns=tickers)
    rets = panel[tickers].pct_change(fill_method=None)
    fwd = panel[tickers].shift(-FORWARD_DAYS) / panel[tickers] - 1
    expos = method_exposures(expect, states, long_only)

    have = expect.notna() & states.notna()
    first = have.sum(axis=1)
    first = first[first >= min(20, len(tickers))]
    if first.empty:
        raise ValueError("Not enough history to score the position rules.")
    s = first.index[0]
    if start:
        s = max(s, pd.Timestamp(start))
    idx = panel.index[panel.index >= s]

    methods = {}
    curves = {}
    yearly = {}
    for key, ex in expos.items():
        ex = ex.loc[idx]
        port = _portfolio(ex, rets.loc[idx]).iloc[1:]
        st = _daily_stats(port)
        active = ex.where(ex != 0)
        sign_ok = (np.sign(active) == np.sign(fwd.loc[idx])).where(active.notna() & fwd.loc[idx].notna())
        changes = (ex.diff().abs() > 0).sum().sum()
        ticker_years = ex.notna().sum().sum() / TRADING_DAYS
        methods[key] = {
            "label": METHODS[key],
            "stats": st,
            "hit_pct": _r(float(np.nanmean(sign_ok.to_numpy())) * 100, 1) if sign_ok.notna().any().any() else None,
            "avg_gross_pct": _r(float(np.nanmean(ex.abs().to_numpy())) * 100, 0),
            "avg_net_pct": _r(float(np.nanmean(ex.to_numpy())) * 100, 0),
            "changes_per_ticker_year": _r(changes / ticker_years, 1) if ticker_years else None,
        }
        curve = (1 + port.fillna(0)).cumprod()
        wk = curve.resample("W-FRI").last()
        curves[key] = {"dates": [_d(d) for d in wk.index], "values": [_r(v, 4) for v in wk]}
        by_year = port.groupby(port.index.year).apply(lambda r: (1 + r.dropna()).prod() - 1)
        yearly[key] = {str(y): _r(v * 100, 1) for y, v in by_year.items()}

    # Calibration: what each overlay position went on to do over the next month.
    ov = expos["overlay"].loc[idx]
    calib = []
    for key, spec in TRADES.items():
        if long_only and spec["exposure"] < 0:
            continue
        mask = ov == spec["exposure"]
        vals = fwd.loc[idx][mask].to_numpy().ravel()
        vals = vals[np.isfinite(vals)]
        calib.append({
            "trade": key, "label": spec["label"], "observations": int(len(vals)),
            "avg_fwd_pct": _r(vals.mean() * 100, 2) if len(vals) else None,
            "pct_positive": _r((vals > 0).mean() * 100, 1) if len(vals) else None,
        })

    return {
        "long_only": bool(long_only),
        "range": {"start": _d(idx[0]), "end": _d(idx[-1])},
        "tickers": len(tickers),
        "forward_days": FORWARD_DAYS,
        "methods": methods,
        "curves": curves,
        "yearly_return_pct": yearly,
        "calibration": calib,
    }


def ticker_backtest(panel: pd.DataFrame, expect: pd.DataFrame, states: pd.DataFrame, ticker: str,
                    long_only=False, start=None) -> dict:
    if ticker not in expect.columns:
        raise ValueError(f"{ticker} is not in the overlay's universe")
    e = expect[[ticker]]
    st = states.reindex(columns=[ticker])
    expos = method_exposures(e, st, long_only)
    rets = panel[[ticker]].pct_change(fill_method=None)
    valid = (e.notna() & st.notna())[ticker]
    if not valid.any():
        raise ValueError(f"Not enough history for {ticker}")
    s = valid[valid].index[0]
    if start:
        s = max(s, pd.Timestamp(start))
    idx = panel.index[panel.index >= s]
    out = {"ticker": ticker, "name": TICKER_INFO[ticker]["name"], "long_only": bool(long_only),
           "range": {"start": _d(idx[0]), "end": _d(idx[-1])}, "methods": {}, "curves": {}}
    for key, ex in expos.items():
        port = (ex[ticker].shift(1) * rets[ticker]).loc[idx].iloc[1:]
        curve = (1 + port.fillna(0)).cumprod()
        wk = curve.resample("W-FRI").last()
        out["curves"][key] = {"dates": [_d(d) for d in wk.index], "values": [_r(v, 4) for v in wk]}
        ex_i = ex[ticker].loc[idx]
        out["methods"][key] = {
            "label": METHODS[key], "stats": _daily_stats(port),
            "time_long_pct": _r((ex_i > 0).mean() * 100, 0),
            "time_short_pct": _r((ex_i < 0).mean() * 100, 0),
            "trades": int((ex_i.diff().abs() > 0).sum()),
        }
    return out


def model(close: pd.DataFrame) -> dict:
    """Everything the accuracy endpoints need, built once from one price download."""
    panel = daily_panel(close)
    tickers = [t for t in UNIVERSE_TICKERS if t in panel.columns and panel[t].notna().any()]
    reg = regime_history(panel)
    _, states = state_panel(panel, tickers)
    expect = expectation_panel(reg["quad"], tickers)
    return {"panel": panel, "regime": reg, "states": states, "expect": expect}


def accuracy_report(m: dict, fred_history=None, horizon_weeks=4, long_only=False, start=None) -> dict:
    return {
        "regimes": regime_accuracy(m["panel"], m["regime"]["quad"], fred_history, horizon_weeks, start),
        "positions": position_accuracy(m["panel"], m["expect"], m["states"], long_only, start),
        "universe": [{"ticker": t, "name": TICKER_INFO[t]["name"]} for t in m["expect"].columns],
    }
