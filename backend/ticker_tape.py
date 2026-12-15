"""Ticker tape: the scrolling banner across the top of the Dashboard.

The user picks the tickers (the Dashboard keeps the list, its names, groups
and units). For each ticker this returns the latest price, the change since
yesterday's close and the change over the past year. Prices come from the
batched Yahoo live-quote call; the year-ago closes from a daily download that
the route keeps for hours, since they barely move.

Everything here is pure assembly so it can be tested without the network.
"""
from __future__ import annotations

import math
import re
from datetime import date, timedelta

# The tape the Dashboard starts with: major indexes, then commodities.
DEFAULT_TICKERS = [
    "^GSPC", "QQQ", "^RUT",
    "CL=F", "NG=F", "GC=F", "SI=F", "PL=F", "HG=F", "ALI=F",
    "ZC=F", "ZW=F", "ZS=F", "SB=F",
]

# Enough for a long tape; one Yahoo batch call answers all of them.
MAX_TICKERS = 50
# Letters, digits and the punctuation Yahoo symbols use: ^GSPC, GC=F, BRK.B, BTC-USD.
_TICKER = re.compile(r"^[A-Z0-9^=.\-/]{1,20}$")


def clean_tickers(raw):
    """Upper-cased, de-duplicated, valid tickers from ``"QQQ, ^gspc,GC=F"``, in order."""
    out = []
    for part in str(raw or "").split(","):
        ticker = part.strip().upper()
        if ticker and _TICKER.match(ticker) and ticker not in out:
            out.append(ticker)
    return out[:MAX_TICKERS]


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def _pct(now, then):
    return round((now / then - 1) * 100, 2) if now is not None and then else None


def year_ago_close(series, today: date | None = None):
    """The close nearest to, but not after, one year before ``today``.

    ``series`` is ``[(date, close), ...]`` in time order. When the history
    starts later than a year ago (a short download), its first close is used.
    """
    points = [(d, _num(c)) for d, c in series or []]
    points = [(d, c) for d, c in points if c is not None]
    if not points:
        return None
    cutoff = (today or date.today()) - timedelta(days=365)
    before = [c for d, c in points if d <= cutoff]
    return before[-1] if before else points[0][1]


def build_tape(symbol_for: dict, quotes: dict, year_ago: dict, *, stale=False):
    """The tape payload, keyed by the tickers the Dashboard asked for.

    ``symbol_for`` maps each requested ticker to its Yahoo symbol; ``quotes``
    maps Yahoo symbol -> live quote (``live_quote.parse_live_quote`` shape);
    ``year_ago`` maps Yahoo symbol -> close about a year ago. Prices are in the
    quote's own unit: the Dashboard applies any display scaling. Tickers with
    no price are listed in ``missing``.
    """
    out, missing = {}, []
    for ticker, symbol in symbol_for.items():
        quote = quotes.get(symbol) or {}
        price = _num(quote.get("price"))
        if price is None:
            missing.append(ticker)
            continue
        out[ticker] = dict(
            symbol=symbol,
            price=round(price, 4),
            change_pct=_pct(price, _num(quote.get("previous_close"))),
            change_1y_pct=_pct(price, _num(year_ago.get(symbol))),
        )
    return dict(quotes=out, missing=missing, stale=bool(stale))
