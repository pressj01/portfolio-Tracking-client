"""Market Snapshot: today's market at a glance.

One payload for the page opened from the Dashboard: the major indexes, the
S&P 500, Nasdaq 100 and Russell 2000 futures, five overseas indexes,
volatility, four Treasury yields, the dollar, bond and credit funds, metals,
oil, natural gas, Bitcoin, Ethereum and the 11 S&P sector funds, each with its live price, today's change against the previous close,
the day's range and a 5-minute intraday line.

Quotes come from the batched Yahoo live-quote call (``live_quote``); the
intraday lines from one Yahoo 5-minute download. Everything here is pure
assembly so it can be tested without the network.
"""
from __future__ import annotations

import math

# Each item: (symbol, short name, kind). ``kind`` decides how the page formats
# it: "yield" is a percentage rate whose change is shown in basis points.
GROUPS = [
    ("indexes", "Major indexes", [
        ("^GSPC", "S&P 500", "index"),
        ("QQQ", "Nasdaq 100 (QQQ)", "etf"),
        ("^DJI", "Dow Jones", "index"),
        ("^RUT", "Russell 2000", "index"),
        ("RSP", "Equal-weight S&P 500", "etf"),
    ]),
    # E-mini front-month futures trade nearly around the clock, so they show
    # where the indexes are heading before the open and after the close.
    ("index_futures", "Index futures", [
        ("ES=F", "S&P 500 futures", "future"),
        ("NQ=F", "Nasdaq 100 futures", "future"),
        ("RTY=F", "Russell 2000 futures", "future"),
    ]),
    # Overseas markets trade while New York sleeps: Asia closes before the US
    # open, Europe overlaps the US morning.
    ("global", "Global markets", [
        ("^N225", "Japan (Nikkei 225)", "index"),
        ("^HSI", "Hong Kong (Hang Seng)", "index"),
        ("^STOXX50E", "Europe (Euro Stoxx 50)", "index"),
        ("^GDAXI", "Germany (DAX)", "index"),
        ("^FTSE", "UK (FTSE 100)", "index"),
    ]),
    # Four points on the Treasury curve, short to long.
    ("volatility_rates", "Volatility, rates & dollar", [
        ("^VIX", "VIX (volatility)", "index"),
        ("^IRX", "13-week Treasury yield", "yield"),
        ("^FVX", "5-year Treasury yield", "yield"),
        ("^TNX", "10-year Treasury yield", "yield"),
        ("^TYX", "30-year Treasury yield", "yield"),
        ("DX-Y.NYB", "US dollar index", "index"),
    ]),
    # Same-day read on risk appetite: long Treasuries, then investment-grade
    # and high-yield corporate bonds.
    ("bonds_credit", "Bonds & credit", [
        ("TLT", "Long Treasuries (TLT)", "etf"),
        ("LQD", "Investment-grade bonds (LQD)", "etf"),
        ("HYG", "High-yield bonds (HYG)", "etf"),
    ]),
    ("commodities", "Metals, energy & crypto", [
        ("GC=F", "Gold (futures)", "future"),
        ("SI=F", "Silver (futures)", "future"),
        ("HG=F", "Copper (futures)", "future"),
        ("CL=F", "Crude oil, WTI (futures)", "future"),
        ("BZ=F", "Crude oil, Brent (futures)", "future"),
        ("NG=F", "Natural gas (futures)", "future"),
        ("BTC-USD", "Bitcoin", "crypto"),
        ("ETH-USD", "Ethereum", "crypto"),
    ]),
    ("sectors", "S&P 500 sectors", [
        ("XLK", "Technology", "etf"),
        ("XLC", "Communication", "etf"),
        ("XLY", "Discretionary", "etf"),
        ("XLF", "Financials", "etf"),
        ("XLI", "Industrials", "etf"),
        ("XLB", "Materials", "etf"),
        ("XLE", "Energy", "etf"),
        ("XLV", "Health care", "etf"),
        ("XLP", "Staples", "etf"),
        ("XLU", "Utilities", "etf"),
        ("XLRE", "Real estate", "etf"),
    ]),
]

SYMBOLS = [sym for _, _, items in GROUPS for sym, _, _ in items]
# The stock market's own session, from the S&P 500 quote.
SESSION_SYMBOL = "^GSPC"
SPARK_POINTS = 96


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _round(value, digits=4):
    value = _num(value)
    return None if value is None else round(value, digits)


def spark_points(series, limit=SPARK_POINTS):
    """``[[HH:MM, close], ...]`` for today's 5-minute closes, thinned to ``limit``.

    ``series`` is a list of ``(label, close)`` in time order; the last point is
    always kept so the line ends at the latest price.
    """
    pts = [(label, _num(close)) for label, close in series or []]
    pts = [(label, close) for label, close in pts if close is not None]
    if len(pts) > limit:
        step = len(pts) / float(limit)
        picked = [pts[int(i * step)] for i in range(limit - 1)]
        pts = picked + [pts[-1]]
    return [[label, round(close, 4)] for label, close in pts]


def _item(symbol, name, kind, quote, spark):
    quote = quote or {}
    price = _num(quote.get("price"))
    prev = _num(quote.get("previous_close"))
    change = price - prev if price is not None and prev else None
    pct = (price / prev - 1) * 100 if price is not None and prev else None
    return dict(
        symbol=symbol, name=name, kind=kind,
        price=_round(price), previous_close=_round(prev),
        open=_round(quote.get("open")), high=_round(quote.get("day_high")), low=_round(quote.get("day_low")),
        change=_round(change), change_pct=_round(pct, 2),
        # A yield's move reads in basis points (0.01 percentage point each).
        change_bp=_round(change * 100, 1) if kind == "yield" and change is not None else None,
        time=quote.get("time"), market_state=quote.get("market_state"),
        spark=spark_points(spark),
    )


def build_snapshot(quotes: dict, intraday: dict, *, as_of: str | None = None, stale=False):
    """Assemble the page payload.

    ``quotes`` maps symbol -> live quote (``live_quote.parse_live_quote`` shape);
    ``intraday`` maps symbol -> ``[(label, close), ...]`` for today.
    """
    groups = []
    for key, label, items in GROUPS:
        rows = [_item(sym, name, kind, quotes.get(sym), intraday.get(sym)) for sym, name, kind in items]
        groups.append(dict(key=key, label=label, items=rows))

    by_symbol = {row["symbol"]: row for g in groups for row in g["items"]}
    sectors = [row for row in next(g for g in groups if g["key"] == "sectors")["items"] if row["change_pct"] is not None]
    ranked = sorted(sectors, key=lambda r: r["change_pct"], reverse=True)
    session = by_symbol.get(SESSION_SYMBOL) or {}
    state = (session.get("market_state") or "").upper()
    summary = dict(
        sp500_pct=session.get("change_pct"),
        vix=by_symbol.get("^VIX", {}).get("price"),
        vix_pct=by_symbol.get("^VIX", {}).get("change_pct"),
        sectors_up=sum(1 for r in sectors if r["change_pct"] > 0),
        sectors_down=sum(1 for r in sectors if r["change_pct"] < 0),
        sectors_total=len(sectors),
        best=dict(symbol=ranked[0]["symbol"], name=ranked[0]["name"], change_pct=ranked[0]["change_pct"]) if ranked else None,
        worst=dict(symbol=ranked[-1]["symbol"], name=ranked[-1]["name"], change_pct=ranked[-1]["change_pct"]) if ranked else None,
    )
    return dict(
        as_of=as_of or session.get("time"),
        market_state=state or None,
        market_open=state == "REGULAR",
        stale=bool(stale),
        summary=summary,
        groups=groups,
        sector_ranking=[dict(symbol=r["symbol"], name=r["name"], change_pct=r["change_pct"]) for r in ranked],
        missing=[sym for sym in SYMBOLS if by_symbol[sym]["price"] is None],
    )
