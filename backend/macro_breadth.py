"""Breadth tab: how many stocks, sectors and markets are taking part in the
move, who is positioned which way, and what the rest of the world and the
dollar are doing.

Sources: today's S&P 500 members (Wikipedia list, Yahoo prices), SPDR sector
and country ETFs (Yahoo), CFTC Traders in Financial Futures (E-mini S&P 500),
CBOE daily put/call statistics and the FRED high-yield spread.

The report functions are pure computation on data the caller passes in. The
database helpers at the bottom keep two logs for backtesting:

* ``breadth_daily_log`` - one row of headline readings per trading day.
  ``source='live'`` rows are written as each day happens (``final=1`` once
  that session's close is in); ``source='backfill'`` rows are rebuilt from
  today's member list and carry survivorship bias (stocks that left the index
  are missing), so they read healthier than the market really was.
* ``cboe_put_call_daily`` - CBOE's published put/call ratios per day.

Describes conditions only; it does not recommend positions.
"""
from __future__ import annotations

import math
import re
from datetime import date, timedelta

import numpy as np
import pandas as pd

SECTORS = [
    ("XLK", "Technology", "Information Technology"),
    ("XLC", "Communication", "Communication Services"),
    ("XLY", "Discretionary", "Consumer Discretionary"),
    ("XLF", "Financials", "Financials"),
    ("XLI", "Industrials", "Industrials"),
    ("XLB", "Materials", "Materials"),
    ("XLE", "Energy", "Energy"),
    ("XLV", "Health care", "Health Care"),
    ("XLP", "Staples", "Consumer Staples"),
    ("XLU", "Utilities", "Utilities"),
    ("XLRE", "Real estate", "Real Estate"),
]
BENCHMARKS = [("SPY", "S&P 500"), ("RSP", "Equal-weight S&P"), ("QQQ", "Nasdaq 100"), ("IWM", "Small caps")]
DEVELOPED = [("EWJ", "Japan"), ("EWU", "UK"), ("EWG", "Germany"), ("EWQ", "France"), ("EWL", "Switzerland"),
             ("EWC", "Canada"), ("EWA", "Australia"), ("EWI", "Italy"), ("EWP", "Spain"), ("EWH", "Hong Kong")]
EMERGING = [("MCHI", "China"), ("INDA", "India"), ("EWT", "Taiwan"), ("EWY", "South Korea"), ("EWZ", "Brazil"),
            ("EWW", "Mexico"), ("EZA", "South Africa"), ("EIDO", "Indonesia")]
REGIONS = [("ACWX", "World ex-US"), ("EFA", "Developed ex-US"), ("EEM", "Emerging markets"), ("VGK", "Europe")]
DOLLAR_COMMODITIES = [("UUP", "US dollar · dollar index fund"), ("USO", "Crude oil · WTI fund"),
                      ("CPER", "Copper · copper fund"), ("GLD", "Gold")]
CROSS_ASSET = [("TLT", "Long Treasuries"), ("HYG", "High-yield credit"), ("GLD", "Gold"),
               ("UUP", "US dollar"), ("BTC-USD", "Bitcoin")]
SPX = "^GSPC"

ETF_TICKERS = list(dict.fromkeys(
    [t for t, *_ in SECTORS] + [t for t, _ in BENCHMARKS] + [t for t, _ in DEVELOPED] + [t for t, _ in EMERGING]
    + [t for t, _ in REGIONS] + [t for t, _ in DOLLAR_COMMODITIES] + [t for t, _ in CROSS_ASSET] + [SPX]))

HY_SPREAD_FRED = "BAMLH0A0HYM2"
COT_URL = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
COT_ES_CODE = "13874A"  # E-mini S&P 500, CME
CBOE_DAILY_URL = "https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options"
PUT_CALL_FIELDS = {
    "equity": "EQUITY PUT/CALL RATIO",
    "total": "TOTAL PUT/CALL RATIO",
    "index_pc": "INDEX PUT/CALL RATIO",
    "spx": "SPX + SPXW + SPXO PUT/CALL RATIO",
}


def _r(v, nd=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, nd) + 0.0


def pct_rank(history, value):
    vals = np.asarray([v for v in history if v is not None], dtype=float)
    vals = vals[~np.isnan(vals)]
    if not len(vals) or value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return float(((vals < value).sum() + 0.5 * (vals == value).sum()) / len(vals) * 100)


def _asof(series: pd.Series, when):
    s = series.dropna().loc[:when]
    return (s.index[-1], float(s.iloc[-1])) if len(s) else (None, None)


def _hist(series: pd.Series, nd=3):
    s = series.dropna()
    return dict(dates=[d.strftime("%Y-%m-%d") for d in s.index], values=[_r(v, nd) for v in s.values])


# ── Member list (sector per stock) ──────────────────────────────────────────

def parse_sp500_sectors(html: str) -> dict:
    """Symbol -> GICS sector from Wikipedia's S&P 500 constituents table."""
    start = html.find('id="constituents"')
    if start < 0:
        return {}
    end = html.find("</table>", start)
    out = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html[start:end], re.S):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 3 and re.fullmatch(r"[A-Z][A-Z.\-]{0,6}", cells[0]):
            out[cells[0].replace(".", "-")] = cells[2]
    return out


# ── ETF statistics and ratio gauges ─────────────────────────────────────────

def etf_stats(s: pd.Series, ticker: str, name: str):
    s = s.dropna()
    if len(s) < 60:
        return None
    price = float(s.iloc[-1])

    def chg(n):
        return _r((price / float(s.iloc[-1 - n]) - 1) * 100, 1) if len(s) > n else None

    ma50 = float(s.rolling(50).mean().iloc[-1])
    ma200 = float(s.rolling(200).mean().iloc[-1]) if len(s) >= 200 else None
    return dict(
        ticker=ticker, name=name, price=_r(price), as_of=s.index[-1].strftime("%Y-%m-%d"),
        chg_1d=chg(1), chg_1w=chg(5), chg_1m=chg(21), chg_3m=chg(63), chg_6m=chg(126), chg_1y=chg(252),
        above_50=bool(price > ma50), above_200=None if ma200 is None else bool(price > ma200),
        vs_200=_r((price / ma200 - 1) * 100, 1) if ma200 else None,
    )


GAUGE_TEXT = {
    "rsp_spy": ("Broadening - the average stock is keeping up", "Narrowing - leadership is concentrated in the largest stocks"),
    "iwm_spy": ("Small caps leading", "Large caps leading"),
    "def_cyc": ("Defensives leading · risk-off", "Cyclicals leading · risk-on"),
    "acwx_spy": ("Rest of world gaining", "US leading"),
    "eem_efa": ("Emerging leading", "Developed leading"),
}


def ratio_gauge(ratio: pd.Series, key: str, title: str, note: str):
    ratio = ratio.dropna()
    if len(ratio) < 70:
        return None
    ma50 = ratio.rolling(50).mean()
    now, m = float(ratio.iloc[-1]), float(ma50.iloc[-1])
    above = now > m
    year = ratio.iloc[-252:]
    return dict(
        key=key, title=title, note=note, above_50=bool(above), headline=GAUGE_TEXT[key][0 if above else 1],
        positive=bool(above) if key != "def_cyc" else not above,
        vs_50=_r((now / m - 1) * 100, 1), chg_3m=_r((now / float(ratio.iloc[-64]) - 1) * 100, 1),
        history=_hist(year, 4), ma50=_hist(ma50.loc[year.index], 4),
    )


def _norm_basket(px: pd.DataFrame, tickers):
    cols = [t for t in tickers if t in px]
    if not cols:
        return pd.Series(dtype=float)
    sub = px[cols].dropna()
    return (sub / sub.iloc[0]).mean(axis=1) if len(sub) else pd.Series(dtype=float)


def ratio_series(px: pd.DataFrame):
    def div(a, b):
        return (px[a] / px[b]).dropna() if a in px and b in px else pd.Series(dtype=float)

    defensive = _norm_basket(px, ["XLP", "XLU"])
    cyclical = _norm_basket(px, ["XLK", "XLY"])
    return {
        "rsp_spy": div("RSP", "SPY"),
        "iwm_spy": div("IWM", "SPY"),
        "def_cyc": (defensive / cyclical).dropna(),
        "acwx_spy": div("ACWX", "SPY"),
        "eem_efa": div("EEM", "EFA"),
    }


# ── S&P 500 members, stock by stock ─────────────────────────────────────────

def member_series(closes: pd.DataFrame):
    """Daily share of members above their 50/200-day averages and 52-week
    new highs minus new lows (as % of members with a full year)."""
    px = closes.dropna(axis=1, how="all")
    ma200 = px.rolling(200, min_periods=200).mean()
    ma50 = px.rolling(50, min_periods=50).mean()
    a200 = (px > ma200).astype(float).where(ma200.notna() & px.notna())
    a50 = (px > ma50).astype(float).where(ma50.notna() & px.notna())
    n200 = a200.notna().sum(axis=1)
    n50 = a50.notna().sum(axis=1)
    pct200 = (a200.sum(axis=1) / n200.where(n200 > 0) * 100).where(n200 >= max(5, 0.5 * px.shape[1]))
    pct50 = (a50.sum(axis=1) / n50.where(n50 > 0) * 100).where(n50 >= max(5, 0.5 * px.shape[1]))
    hi = px.rolling(252, min_periods=200).max()
    lo = px.rolling(252, min_periods=200).min()
    n_hl = (hi.notna() & px.notna()).sum(axis=1)
    highs = ((px >= hi) & hi.notna()).sum(axis=1)
    lows = ((px <= lo) & lo.notna()).sum(axis=1)
    net = ((highs - lows) / n_hl.where(n_hl > 0) * 100).where(n_hl >= max(5, 0.5 * px.shape[1]))
    return pd.DataFrame(dict(pct200=pct200, pct50=pct50, net_hl=net, highs=highs, lows=lows, counted=n200)), px, ma200


def sector_medians(px: pd.DataFrame, ma200: pd.DataFrame, sectors: dict, when=None):
    """Median member's distance from its 200-day average, per GICS sector."""
    when = px.index[-1] if when is None else when
    last = px.loc[:when].iloc[-1]
    m = ma200.loc[:when].iloc[-1]
    dist = (last / m - 1) * 100
    rows = []
    for sector in sorted(set(sectors.values())):
        members = [t for t, s in sectors.items() if s == sector and t in dist.index and not pd.isna(dist[t])]
        if not members:
            continue
        d = dist[members]
        rows.append(dict(sector=sector, median_vs_200=_r(d.median(), 1), above=int((d > 0).sum()), total=len(members)))
    rows.sort(key=lambda r: r["median_vs_200"], reverse=True)
    return rows


def sectors_participating(rows):
    return _r(sum(1 for r in rows if r["median_vs_200"] > 0) / len(rows) * 100, 0) if rows else None


def members_section(closes: pd.DataFrame, sectors: dict):
    if closes is None or closes.shape[1] < 100:
        return None
    ser, px, ma200 = member_series(closes)
    valid = ser["pct200"].dropna()
    if valid.empty:
        return None
    last = valid.index[-1]
    rows = []
    for label, days in (("Now", 0), ("1 week ago", 7), ("4 weeks ago", 28), ("13 weeks ago", 91)):
        d, _ = _asof(ser["pct200"], last - timedelta(days=days))
        if d is None:
            continue
        sec = sectors_participating(sector_medians(px, ma200, sectors, d)) if sectors else None
        rows.append(dict(label=label, date=d.strftime("%Y-%m-%d"), pct200=_r(ser.at[d, "pct200"], 1),
                         pct50=_r(ser.at[d, "pct50"], 1), net_hl=_r(ser.at[d, "net_hl"], 1), sectors=sec))
    now = rows[0]
    bars = sector_medians(px, ma200, sectors, last) if sectors else []
    weekly = ser["pct200"].resample("W-FRI").last().dropna().iloc[-26:]
    return dict(
        as_of=last.strftime("%Y-%m-%d"), counted=int(ser.at[last, "counted"]), members=int(closes.shape[1]),
        pct200=now["pct200"], pct50=now["pct50"], net_hl=now["net_hl"],
        highs=int(ser.at[last, "highs"]), lows=int(ser.at[last, "lows"]),
        pct200_rank=_r(pct_rank(valid.values, valid.iloc[-1]), 0), rank_since=valid.index[0].strftime("%Y-%m-%d"),
        pct50_4w=rows[2]["pct50"] if len(rows) > 2 else None,
        sectors_pct=now["sectors"], table=rows, sector_bars=bars, weekly_pct200=_hist(weekly, 1),
    ), ser


def divergences(members, spx_ctx):
    flags = []
    if not members or not spx_ctx:
        return flags
    from_high = spx_ctx.get("from_high")
    p13 = members["table"][-1]["pct200"] if len(members["table"]) >= 4 else None
    if from_high is not None and from_high > -3 and members["pct200"] is not None and members["pct200"] < 50:
        flags.append("The S&P 500 is within 3% of its 52-week high while fewer than half of its members are above their 200-day average.")
    if spx_ctx.get("chg_13w") is not None and spx_ctx["chg_13w"] > 0 and p13 is not None and members["pct200"] is not None \
            and members["pct200"] < p13 - 10:
        flags.append("The index is up over 13 weeks while the share of members above their 200-day has fallen by more than 10 points.")
    if spx_ctx.get("hy_chg_13w_bp") is not None and spx_ctx["hy_chg_13w_bp"] > 75 and from_high is not None and from_high > -5:
        flags.append("High-yield spreads have widened by more than 75bp in 13 weeks while the index is near its high - credit is not confirming.")
    return flags


def spx_context(spx: pd.Series, hy: pd.Series | None):
    s = spx.dropna()
    if len(s) < 260:
        return None
    last = float(s.iloc[-1])
    out = dict(from_high=_r((last / float(s.iloc[-252:].max()) - 1) * 100, 1),
               chg_13w=_r((last / float(s.iloc[-64]) - 1) * 100, 1))
    if hy is not None and len(hy.dropna()):
        h = hy.dropna()
        d, then = _asof(h, h.index[-1] - timedelta(days=91))
        out.update(hy_spread=_r(h.iloc[-1], 2), hy_chg_13w_bp=_r((float(h.iloc[-1]) - then) * 100, 0) if then is not None else None)
    return out


# ── Positioning: CFTC Traders in Financial Futures ──────────────────────────

def cot_section(rows: list[dict]):
    """rows: CFTC TFF records for the E-mini S&P 500 (any order)."""
    recs = []
    for r in rows or []:
        try:
            oi = float(r["open_interest_all"])
            recs.append(dict(
                date=pd.Timestamp(r["report_date_as_yyyy_mm_dd"][:10]),
                am=float(r["asset_mgr_positions_long"]) - float(r["asset_mgr_positions_short"]),
                lev=float(r["lev_money_positions_long"]) - float(r["lev_money_positions_short"]), oi=oi))
        except (KeyError, TypeError, ValueError):
            continue
    if len(recs) < 10:
        return None
    df = pd.DataFrame(recs).drop_duplicates("date").set_index("date").sort_index()
    df["am_pct"] = df["am"] / df["oi"] * 100
    df["lev_pct"] = df["lev"] / df["oi"] * 100
    last = df.index[-1]
    three = df.loc[last - pd.DateOffset(years=3):]

    def row(key, pct, label, sub):
        s = df[pct]
        now = float(s.iloc[-1])
        p3 = pct_rank(three[pct].values, now)
        pall = pct_rank(s.values, now)
        return dict(key=key, label=label, sub=sub, net_pct=_r(now, 1), contracts=_r(df[key].iloc[-1], 0),
                    chg_4w=_r(now - float(s.iloc[-5]), 1) if len(s) > 4 else None,
                    pct_3y=_r(p3, 0), pct_all=_r(pall, 0), stretched=bool(p3 is not None and (p3 >= 80 or p3 <= 20)))

    return dict(
        as_of=last.strftime("%Y-%m-%d"), years=round((last - df.index[0]).days / 365.25),
        rows=[row("am", "am_pct", "Asset managers", "pensions, funds - slow money"),
              row("lev", "lev_pct", "Leveraged funds", "hedge funds, CTAs - fast money")],
        history=_hist(three["am_pct"], 1),
    )


# ── Sentiment: CBOE put/call ratios ─────────────────────────────────────────

def parse_put_call(payload: dict) -> dict:
    out = {}
    names = {r.get("name"): r.get("value") for r in (payload or {}).get("ratios", [])}
    for key, name in PUT_CALL_FIELDS.items():
        try:
            out[key] = float(names.get(name))
        except (TypeError, ValueError):
            out[key] = None
    return out


def put_call_section(rows: list[tuple]):
    """rows: (observed_on, equity, total, index_pc, spx) from the log, any order."""
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["date", "equity", "total", "index_pc", "spx"])
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    last = df.index[-1]
    out = []
    for key, label, sub in (("equity", "Equity options", "single stocks - the crowd"),
                            ("total", "All CBOE options", "total"),
                            ("spx", "SPX options", "index - mostly hedging")):
        s = df[key].dropna()
        if s.empty:
            continue
        avg10 = s.rolling(10, min_periods=5).mean()
        year = avg10.loc[last - pd.DateOffset(years=1):].dropna()
        rank = pct_rank(year.values, avg10.iloc[-1]) if len(year) >= 200 else None
        out.append(dict(key=key, label=label, sub=sub, latest=_r(s.iloc[-1]), avg10=_r(avg10.iloc[-1]),
                        pct_1y=_r(rank, 0), filling=rank is None,
                        stretched=bool(rank is not None and (rank >= 80 or rank <= 20))))
    return dict(as_of=last.strftime("%Y-%m-%d"), days=int(len(df)), rows=out)


# ── Global and the dollar ───────────────────────────────────────────────────

def global_section(px: pd.DataFrame, ratios: dict):
    def tiles(group, kind):
        out = []
        for t, name in group:
            st = etf_stats(px[t], t, name) if t in px else None
            if st:
                out.append({**st, "group": kind})
        return out

    dev, em = tiles(DEVELOPED, "developed"), tiles(EMERGING, "emerging")
    allc = dev + em
    count = lambda xs, k: sum(1 for x in xs if x.get(k))
    regions = [s for t, n in REGIONS if t in px and (s := etf_stats(px[t], t, n))]
    dollar = [s for t, n in DOLLAR_COMMODITIES if t in px and (s := etf_stats(px[t], t, n))]
    gauges = [g for g in (ratio_gauge(ratios["acwx_spy"], "acwx_spy", "Rest of world vs US · ACWX / SPY", "ratio vs its 50-day"),
                          ratio_gauge(ratios["eem_efa"], "eem_efa", "Emerging vs developed · EEM / EFA", "ratio vs its 50-day")) if g]
    a200 = count(allc, "above_200")
    parts = [f"{a200} of {len(allc)} non-US stock markets are above their 200-day average"]
    share = a200 / len(allc) if allc else 0
    parts[0] += " - broad global strength" if share >= 0.6 else " - broad global weakness" if share <= 0.35 else " - a mixed picture"
    for g in gauges:
        if g["key"] == "acwx_spy":
            parts.append("the rest of the world is gaining on the US" if g["above_50"] else "the US is outpacing the rest of the world")
        if g["key"] == "eem_efa":
            parts.append("emerging markets are leading developed ones" if g["above_50"] else "emerging markets are trailing developed ones")
    uup = next((d for d in dollar if d["ticker"] == "UUP"), None)
    if uup:
        parts.append(f"the dollar is {'above' if uup['above_50'] else 'below'} its 50-day average")
    return dict(
        summary="; ".join(parts) + ".",
        counts=dict(above200=a200, above50=count(allc, "above_50"), total=len(allc),
                    dev200=count(dev, "above_200"), dev_total=len(dev), em200=count(em, "above_200"), em_total=len(em)),
        countries=allc, regions=regions, dollar=dollar, gauges=gauges,
    )


# ── Headline ────────────────────────────────────────────────────────────────

def breadth_state(pct200):
    if pct200 is None:
        return None
    return "Broad" if pct200 >= 60 else "Mixed" if pct200 >= 40 else "Narrow"


def yahoo_symbol(sym: str, known: dict | None = None) -> str:
    """Fund files store tickers without punctuation (BRKB); Yahoo wants BRK-B.

    ``known`` maps the punctuation-free form to the Yahoo form (built from the
    S&P member list). Anything not in it is passed through unchanged.
    """
    s = (sym or "").strip().upper()
    if known and s in known:
        return known[s]
    return s.replace(".", "-").replace("/", "-")


VALUATION_FIELDS = "marketCap,trailingPE,dividendYield,trailingAnnualDividendYield"


def parse_valuations(payload) -> dict:
    """Yahoo batch-quote rows -> {symbol: {market_cap, pe, div_yield}}.

    ``dividendYield`` is the forward yield already in percent; when it is
    missing the trailing yield (a fraction) stands in. A company with losses
    has no trailing P/E, and a negative one is not shown either.
    """
    out = {}
    for row in ((payload or {}).get("quoteResponse") or {}).get("result") or []:
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym:
            continue
        pe = _r(row.get("trailingPE"), 1)
        dy = _r(row.get("dividendYield"), 2)
        if dy is None:
            trailing = _r(row.get("trailingAnnualDividendYield"), 6)
            dy = _r(trailing * 100, 2) if trailing is not None else None
        out[sym] = dict(market_cap=_r(row.get("marketCap"), 0), pe=pe if pe is not None and pe > 0 else None, div_yield=dy)
    return out


def holdings_table(holdings, high: pd.DataFrame, low: pd.DataFrame, close: pd.DataFrame, valuations: dict | None = None):
    """One row per fund holding with price, 52-week range and trend.

    ``holdings`` is [{symbol, yahoo, name, weight}] in display order; ``high``,
    ``low`` and ``close`` are unadjusted daily bars (one column per Yahoo
    symbol, about 13 months). The 52-week range uses intraday highs and lows
    over the last 252 sessions, like a quote page. A holding with no prices
    keeps its row with the price fields empty. ``valuations`` (from
    parse_valuations) adds market cap, P/E and dividend yield where known.
    """
    rows = []
    for h in holdings:
        sym = h["yahoo"]
        row = dict(ticker=sym, name=h.get("name") or sym, weight=_r(h.get("weight"), 2),
                   price=None, chg_1d=None, chg_1w=None, chg_1m=None, chg_3m=None, chg_6m=None, chg_1y=None,
                   high_52w=None, low_52w=None, off_high=None, range_pos=None, above_50=None, above_200=None,
                   market_cap=None, pe=None, div_yield=None)
        row.update((valuations or {}).get(sym) or {})
        s = close[sym].dropna() if sym in close else pd.Series(dtype=float)
        if len(s):
            price = float(s.iloc[-1])

            def chg(n, s=s, price=price):
                return _r((price / float(s.iloc[-1 - n]) - 1) * 100, 2) if len(s) > n else None

            hi = high[sym].dropna().iloc[-252:] if sym in high else s.iloc[-252:]
            lo = low[sym].dropna().iloc[-252:] if sym in low else s.iloc[-252:]
            hi52 = max(float(hi.max()), price) if len(hi) else price
            lo52 = min(float(lo.min()), price) if len(lo) else price
            ma50 = float(s.iloc[-50:].mean()) if len(s) >= 50 else None
            ma200 = float(s.iloc[-200:].mean()) if len(s) >= 200 else None
            row.update(
                price=_r(price), chg_1d=chg(1), chg_1w=chg(5), chg_1m=chg(21), chg_3m=chg(63),
                chg_6m=chg(126), chg_1y=chg(252), high_52w=_r(hi52), low_52w=_r(lo52),
                off_high=_r((price / hi52 - 1) * 100, 1) if hi52 else None,
                range_pos=_r((price - lo52) / (hi52 - lo52), 3) if hi52 > lo52 else None,
                above_50=None if ma50 is None else bool(price > ma50),
                above_200=None if ma200 is None else bool(price > ma200),
            )
        rows.append(row)
    return rows


def headline(members, sectors, gauges):
    n = len(sectors)
    a50 = sum(1 for s in sectors if s["above_50"])
    a200 = sum(1 for s in sectors if s.get("above_200"))
    part = ("most sectors participating" if a50 >= 8 else "about half the sectors participating" if a50 >= 4
            else "few sectors participating")
    state = breadth_state(members["pct200"] if members else None) or ("Broad" if a50 >= 8 else "Mixed" if a50 >= 4 else "Narrow")
    bits = [f"{a50} of {n} sectors above their 50-day average, {a200} above their 200-day"]
    rsp = next((g for g in gauges if g["key"] == "rsp_spy"), None)
    if rsp:
        bits.append(f"equal-weight vs cap-weight {'rising' if rsp['above_50'] else 'falling'}")
    today = [s for s in sectors if s.get("chg_1d") is not None]
    if today:
        best = max(today, key=lambda s: s["chg_1d"])
        worst = min(today, key=lambda s: s["chg_1d"])
        bits.append(f"best today {best['ticker']} {best['chg_1d']:+.1f}%, worst {worst['ticker']} {worst['chg_1d']:+.1f}%")
    return dict(title=f"Breadth: {state} · {part}", state=state, line=" · ".join(bits))


def build_report(etf_closes: pd.DataFrame, member_closes: pd.DataFrame | None, sectors_map: dict,
                 cot_rows=None, put_call_rows=None, hy: pd.Series | None = None, log_info=None):
    px = etf_closes.sort_index()
    if "SPY" not in px or px["SPY"].dropna().empty:
        raise ValueError("Sector and index prices are unavailable right now")
    ratios = ratio_series(px)
    sectors = [s for t, short, _ in SECTORS if t in px and (s := etf_stats(px[t], t, short))]
    bench = [s for t, n in BENCHMARKS if t in px and (s := etf_stats(px[t], t, n))]
    gauges = [g for g in (ratio_gauge(ratios["rsp_spy"], "rsp_spy", "Equal-weight vs cap-weight · RSP / SPY", "Ratio vs its 50-day average"),
                          ratio_gauge(ratios["iwm_spy"], "iwm_spy", "Small vs large caps · IWM / SPY", "Ratio vs its 50-day average"),
                          ratio_gauge(ratios["def_cyc"], "def_cyc", "Defensives vs cyclicals · (XLP, XLU) vs (XLK, XLY)",
                                      "Staples + utilities vs tech + discretionary, vs its 50-day (rising = defensives gaining)")) if g]
    mem = members_section(member_closes, sectors_map) if member_closes is not None else None
    members = mem[0] if mem else None
    spx_ctx = spx_context(px[SPX], hy) if SPX in px else None
    cross = [s for t, n in CROSS_ASSET if t in px and (s := etf_stats(px[t], t, n))]
    return dict(
        as_of=px["SPY"].dropna().index[-1].strftime("%Y-%m-%d"),
        headline=headline(members, sectors, gauges),
        members=members, spx=spx_ctx, divergences=divergences(members, spx_ctx),
        positioning=cot_section(cot_rows), put_call=put_call_section(put_call_rows),
        global_=global_section(px, ratios), sectors=sectors, benchmarks=bench, gauges=gauges,
        cross_asset=cross, log=log_info,
    )


# ── Daily rows for the backtest log ─────────────────────────────────────────

LOG_COLUMNS = [
    "pct_above_200", "pct_above_50", "net_highs_lows_pct", "new_highs", "new_lows", "members_counted",
    "sectors_median_above_200_pct", "sector_etfs_above_50", "sector_etfs_above_200",
    "rsp_spy", "iwm_spy", "def_cyc", "acwx_spy", "eem_efa",
    "countries_above_200", "countries_above_50", "spx_close", "spx_from_52w_high_pct",
    "hy_spread", "am_net_pct_oi", "lev_net_pct_oi", "equity_put_call", "total_put_call", "spx_put_call",
]


def daily_rows(etf_closes: pd.DataFrame, member_closes: pd.DataFrame | None, sectors_map: dict,
               hy: pd.Series | None = None, start=None):
    """One row per trading day of the loggable readings (no positioning or
    put/call; those come from their own sources). Used for the backfill and,
    for its last row, for the live log."""
    px = etf_closes.sort_index()
    idx = px["SPY"].dropna().index
    # Bitcoin trades on weekends; keep stock-market days only so rolling
    # averages are not broken by those rows, and bridge a one-off missing print.
    px = px.loc[idx].ffill(limit=3)
    out = pd.DataFrame(index=idx)
    if member_closes is not None and member_closes.shape[1] >= 100:
        ser, mpx, ma200 = member_series(member_closes)
        out["pct_above_200"] = ser["pct200"]
        out["pct_above_50"] = ser["pct50"]
        out["net_highs_lows_pct"] = ser["net_hl"]
        out["new_highs"] = ser["highs"]
        out["new_lows"] = ser["lows"]
        out["members_counted"] = ser["counted"]
        if sectors_map:
            dist = (mpx / ma200 - 1)
            sec_cols = {}
            for sector in set(sectors_map.values()):
                cols = [t for t, s in sectors_map.items() if s == sector and t in dist]
                if cols:
                    sec_cols[sector] = dist[cols].median(axis=1)
            med = pd.DataFrame(sec_cols)
            out["sectors_median_above_200_pct"] = ((med > 0).sum(axis=1) / med.notna().sum(axis=1).replace(0, np.nan) * 100).where(med.notna().sum(axis=1) >= 8)
    sec = [t for t, *_ in SECTORS if t in px]
    ma50 = px.rolling(50).mean()
    ma200 = px.rolling(200).mean()
    out["sector_etfs_above_50"] = (px[sec] > ma50[sec]).sum(axis=1).where(ma50[sec].notna().all(axis=1))
    out["sector_etfs_above_200"] = (px[sec] > ma200[sec]).sum(axis=1).where(ma200[sec].notna().sum(axis=1) >= 10)
    countries = [t for t, _ in DEVELOPED + EMERGING if t in px]
    out["countries_above_200"] = (px[countries] > ma200[countries]).sum(axis=1).where(ma200[countries].notna().sum(axis=1) >= 14)
    out["countries_above_50"] = (px[countries] > ma50[countries]).sum(axis=1).where(ma50[countries].notna().sum(axis=1) >= 14)
    for k, s in ratio_series(px).items():
        out[k] = s
    if SPX in px:
        spx = px[SPX]
        out["spx_close"] = spx
        out["spx_from_52w_high_pct"] = (spx / spx.rolling(252, min_periods=200).max() - 1) * 100
    if hy is not None and len(hy.dropna()):
        out["hy_spread"] = hy.reindex(idx, method="ffill")
    if start is not None:
        out = out.loc[pd.Timestamp(start):]
    return out.reindex(columns=[c for c in LOG_COLUMNS if c in out.columns] or out.columns)


# ── Database: daily log and put/call ────────────────────────────────────────

def ensure_tables(conn):
    cols = ",\n".join(f"{c} REAL" for c in LOG_COLUMNS)
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS breadth_daily_log (
            observed_on DATE NOT NULL,
            source      TEXT NOT NULL,
            final       INTEGER NOT NULL DEFAULT 0,
            {cols},
            logged_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (observed_on, source)
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cboe_put_call_daily (
            observed_on DATE PRIMARY KEY,
            equity REAL, total REAL, index_pc REAL, spx REAL,
            fetched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")


def _clean(v):
    return None if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else float(v)


def write_log_rows(conn, frame: pd.DataFrame, source: str, final: bool):
    """Upsert rows. A live row already marked final is never overwritten by a
    non-final one, and backfill never touches live rows (separate key)."""
    ensure_tables(conn)
    cols = [c for c in LOG_COLUMNS if c in frame.columns]
    sql = (f"INSERT INTO breadth_daily_log (observed_on, source, final, {', '.join(cols)}) "
           f"VALUES (?, ?, ?, {', '.join('?' for _ in cols)}) "
           f"ON CONFLICT(observed_on, source) DO UPDATE SET final = excluded.final, "
           + ", ".join(f"{c} = excluded.{c}" for c in cols)
           + ", logged_at = CURRENT_TIMESTAMP WHERE breadth_daily_log.final = 0 OR excluded.final = 1")
    n = 0
    for d, row in frame.iterrows():
        conn.execute(sql, [d.strftime("%Y-%m-%d"), source, int(final)] + [_clean(row.get(c)) for c in cols])
        n += 1
    return n


def log_info(conn):
    ensure_tables(conn)
    live = conn.execute("SELECT COUNT(*), MIN(observed_on), MAX(observed_on), SUM(final) FROM breadth_daily_log WHERE source='live'").fetchone()
    back = conn.execute("SELECT COUNT(*), MIN(observed_on), MAX(observed_on) FROM breadth_daily_log WHERE source='backfill'").fetchone()
    pc = conn.execute("SELECT COUNT(*), MIN(observed_on), MAX(observed_on) FROM cboe_put_call_daily").fetchone()
    return dict(live_days=live[0], live_since=live[1], live_last=live[2], live_final=int(live[3] or 0),
                backfill_days=back[0], backfill_since=back[1], backfill_last=back[2],
                put_call_days=pc[0], put_call_since=pc[1], put_call_last=pc[2])


def put_call_rows(conn):
    ensure_tables(conn)
    return conn.execute("SELECT observed_on, equity, total, index_pc, spx FROM cboe_put_call_daily ORDER BY observed_on").fetchall()


def missing_put_call_days(conn, trading_days: list[date]):
    ensure_tables(conn)
    have = {r[0] for r in conn.execute("SELECT observed_on FROM cboe_put_call_daily").fetchall()}
    return [d for d in trading_days if d.isoformat() not in have]


def save_put_call(conn, day: date, values: dict):
    ensure_tables(conn)
    conn.execute("""INSERT INTO cboe_put_call_daily (observed_on, equity, total, index_pc, spx) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(observed_on) DO UPDATE SET equity=excluded.equity, total=excluded.total,
                    index_pc=excluded.index_pc, spx=excluded.spx, fetched_at=CURRENT_TIMESTAMP""",
                 (day.isoformat(), values.get("equity"), values.get("total"), values.get("index_pc"), values.get("spx")))


def merge_daily_extras(frame: pd.DataFrame, cot: dict | None, pc_rows) -> pd.DataFrame:
    """Add positioning (latest report as of each day) and put/call to daily rows."""
    out = frame.copy()
    if cot and cot.get("_frame") is not None:
        f = cot["_frame"]
        out["am_net_pct_oi"] = f["am_pct"].reindex(out.index, method="ffill")
        out["lev_net_pct_oi"] = f["lev_pct"].reindex(out.index, method="ffill")
    if pc_rows:
        pc = pd.DataFrame(pc_rows, columns=["date", "equity", "total", "index_pc", "spx"])
        pc["date"] = pd.to_datetime(pc["date"])
        pc = pc.set_index("date")
        out["equity_put_call"] = pc["equity"].reindex(out.index)
        out["total_put_call"] = pc["total"].reindex(out.index)
        out["spx_put_call"] = pc["spx"].reindex(out.index)
    return out


def cot_frame(rows):
    recs = []
    for r in rows or []:
        try:
            oi = float(r["open_interest_all"])
            recs.append(dict(date=pd.Timestamp(r["report_date_as_yyyy_mm_dd"][:10]),
                             am_pct=(float(r["asset_mgr_positions_long"]) - float(r["asset_mgr_positions_short"])) / oi * 100,
                             lev_pct=(float(r["lev_money_positions_long"]) - float(r["lev_money_positions_short"])) / oi * 100))
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
    if not recs:
        return None
    # A Tuesday position is public the Friday after; shift so a backtest never sees it early.
    df = pd.DataFrame(recs).drop_duplicates("date").set_index("date").sort_index()
    df.index = df.index + pd.Timedelta(days=3)
    return {"_frame": df}
