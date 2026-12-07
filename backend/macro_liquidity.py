"""Liquidity tab: stablecoin supply (the cash that sits on crypto exchanges)
against bitcoin, and the Fed's plumbing (net liquidity, bank reserves and the
SOFR - IORB repo spread).

Sources: DefiLlama stablecoin supply (free, daily since 2017), FRED (WALCL,
WTREGEN, RRPONTSYD, WRESBAL, SOFR, IORB) and Yahoo (bitcoin). All of them keep
their own full history, so nothing needs logging for backtests. Pure
computation on data the caller passes in. Describes conditions only.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

LLAMA_URL = "https://stablecoins.llama.fi/stablecoincharts/all"
STABLECOINS = [("usdt", "Tether (USDT)", 1), ("usdc", "USD Coin (USDC)", 2), ("all", "All stablecoins", None)]
FRED_IDS = ["WALCL", "WTREGEN", "RRPONTSYD", "WRESBAL", "SOFR", "IORB"]
BTC = "BTC-USD"
WINDOW = 60          # days for the stablecoin rate of change
FORWARD = 60         # days ahead for the bitcoin study
STUDY_START = "2018-01-01"


def _r(v, nd=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, nd) + 0.0


def _hist(s: pd.Series, nd=2):
    s = s.dropna()
    return dict(dates=[d.strftime("%Y-%m-%d") for d in s.index], values=[_r(v, nd) for v in s.values])


def llama_series(records) -> pd.Series:
    """DefiLlama stablecoincharts records -> daily circulating USD supply."""
    rows = []
    for r in records or []:
        try:
            v = float((r.get("totalCirculatingUSD") or {}).get("peggedUSD"))
            rows.append((pd.Timestamp(int(r["date"]), unit="s").normalize(), v))
        except (KeyError, TypeError, ValueError):
            continue
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series(dict(rows)).sort_index()
    return s[s > 0]


def roc(s: pd.Series, days=WINDOW) -> pd.Series:
    """Percent change over ``days`` calendar days (TradingView Rate of Change)."""
    s = s.dropna()
    daily = s.asfreq("D").ffill()
    return (daily / daily.shift(days) - 1) * 100


def _change(s: pd.Series, days: int):
    daily = s.dropna().asfreq("D").ffill()
    if len(daily) <= days:
        return None, None
    now, then = float(daily.iloc[-1]), float(daily.iloc[-1 - days])
    return now - then, (now / then - 1) * 100


def supply_row(s: pd.Series, key: str, name: str):
    s = s.dropna()
    if s.empty:
        return None
    now = float(s.iloc[-1])
    out = dict(key=key, name=name, supply=_r(now / 1e9, 1), as_of=s.index[-1].strftime("%Y-%m-%d"))
    for d in (7, 30, 60):
        usd, pct = _change(s, d)
        out[f"chg_{d}"] = _r(usd / 1e9 if usd is not None else None, 1)
        out[f"pct_{d}"] = _r(pct, 1)
    hi = s.max()
    out.update(from_high=_r((now / hi - 1) * 100, 1), high=_r(hi / 1e9, 1), high_date=s.idxmax().strftime("%Y-%m-%d"))
    return out


def tether_state(usdt: pd.Series):
    """Expanding / contracting from the sign of the 60-day change, and when
    the current run began."""
    ch = roc(usdt).dropna()
    if ch.empty:
        return None
    now = float(ch.iloc[-1])
    expanding = now > 0
    flipped = ch[(ch > 0) != expanding]
    since = (flipped.index[-1] + pd.Timedelta(days=1)) if len(flipped) else ch.index[0]
    usd, pct = _change(usdt, WINDOW)
    hi_date = usdt.idxmax()
    last = usdt.dropna()
    return dict(
        state="Expanding" if expanding else "Contracting", expanding=bool(expanding),
        chg_60=_r(usd / 1e9 if usd is not None else None, 1), pct_60=_r(pct, 1),
        since=since.strftime("%Y-%m-%d"), days=int((ch.index[-1] - since).days),
        supply=_r(float(last.iloc[-1]) / 1e9, 1), high=_r(float(last.max()) / 1e9, 1),
        high_date=hi_date.strftime("%Y-%m-%d"), from_high=_r((float(last.iloc[-1]) / float(last.max()) - 1) * 100, 1),
        as_of=last.index[-1].strftime("%Y-%m-%d"),
    )


def btc_study(usdt: pd.Series, btc: pd.Series, start=STUDY_START):
    """Bitcoin's next-60-day return grouped by whether USDT supply was
    expanding or contracting (60-day change) on the start day."""
    ch = roc(usdt)
    b = btc.dropna().asfreq("D").ffill()
    fwd = (b.shift(-FORWARD) / b - 1) * 100
    df = pd.DataFrame(dict(ch=ch, fwd=fwd)).dropna().loc[start:]
    rows = []
    for name, mask in (("Expanding", df["ch"] > 0), ("Contracting", df["ch"] <= 0)):
        f = df.loc[mask, "fwd"]
        if f.empty:
            continue
        rows.append(dict(state=name, average=_r(f.mean(), 1), median=_r(f.median(), 1),
                         up=_r((f > 0).mean() * 100, 0), days=int(len(f))))
    return dict(since=start[:4], rows=rows)


def chart(usdt: pd.Series, btc: pd.Series, years=10):
    ch = roc(usdt).dropna()
    if ch.empty:
        return None
    start = ch.index[-1] - pd.DateOffset(years=years)
    ch = ch.loc[start:]
    b = btc.dropna().loc[start:]
    return dict(usdt_roc=_hist(ch, 2), btc=_hist(b, 0))


# ── Fed plumbing ────────────────────────────────────────────────────────────

def net_liquidity(fred: dict) -> pd.Series:
    """Fed balance sheet minus the Treasury's account minus reverse repo, in
    trillions, on the Wednesday H.4.1 dates. WALCL/WTREGEN are millions,
    RRPONTSYD billions."""
    walcl, tga, rrp = (fred.get(k) for k in ("WALCL", "WTREGEN", "RRPONTSYD"))
    if walcl is None or tga is None or rrp is None:
        return pd.Series(dtype=float)
    w = walcl.dropna()
    t = tga.dropna().reindex(w.index, method="ffill")
    r = rrp.dropna().reindex(w.index, method="ffill").fillna(0)
    return ((w - t - r * 1000) / 1e6).dropna()


def _weekly_change(s: pd.Series, weeks: int):
    s = s.dropna()
    if s.empty:
        return None
    then = s.loc[:s.index[-1] - pd.Timedelta(weeks=weeks)]
    return float(s.iloc[-1] - then.iloc[-1]) if len(then) else None


def fed_plumbing(fred: dict):
    nl = net_liquidity(fred)
    if nl.empty:
        return None
    rows = []
    rows.append(dict(key="net", label="Fed net liquidity", sub="assets − TGA − RRP", now=_r(nl.iloc[-1], 2), unit="T",
                     chg_4w=_r((_weekly_change(nl, 4) or 0) * 1000, 1), chg_13w=_r((_weekly_change(nl, 13) or 0) * 1000, 1),
                     chg_1y=_r((_weekly_change(nl, 52) or 0) * 1000, 1), chg_unit="B"))
    res = fred.get("WRESBAL")
    if res is not None and len(res.dropna()):
        rs = res.dropna() / 1e6  # millions -> trillions
        rows.append(dict(key="reserves", label="Bank reserves", sub="held at the Fed", now=_r(rs.iloc[-1], 2), unit="T",
                         chg_4w=_r((_weekly_change(rs, 4) or 0) * 1000, 1), chg_13w=_r((_weekly_change(rs, 13) or 0) * 1000, 1),
                         chg_1y=_r((_weekly_change(rs, 52) or 0) * 1000, 1), chg_unit="B"))
    spread = None
    sofr, iorb = fred.get("SOFR"), fred.get("IORB")
    if sofr is not None and iorb is not None:
        s = sofr.dropna()
        spread = ((s - iorb.dropna().reindex(s.index, method="ffill")) * 100).dropna()
    out = dict(rows=rows, net_as_of=nl.index[-1].strftime("%Y-%m-%d"),
               net_history=_hist(nl.loc[nl.index[-1] - pd.DateOffset(years=3):], 3))
    if spread is not None and len(spread):
        last60 = spread.iloc[-60:]
        out.update(sofr_iorb=dict(now=_r(spread.iloc[-1], 0), above=int((last60 > 0).sum()), of=int(len(last60)),
                                  as_of=spread.index[-1].strftime("%Y-%m-%d"),
                                  history=_hist(spread.loc[spread.index[-1] - pd.DateOffset(years=3):], 1)))
    return out


def build_report(stables: dict, btc: pd.Series, fred: dict | None):
    usdt = stables.get("usdt")
    if usdt is None or usdt.empty:
        raise ValueError("Stablecoin supply data is unavailable right now")
    rows = [r for key, name, _ in STABLECOINS if (s := stables.get(key)) is not None and (r := supply_row(s, key, name))]
    return dict(
        tether=tether_state(usdt), supply=rows,
        chart=chart(usdt, btc) if btc is not None and len(btc) else chart(usdt, pd.Series(dtype=float)),
        study=btc_study(usdt, btc) if btc is not None and len(btc) else None,
        fed=fed_plumbing(fred) if fred else None,
    )
