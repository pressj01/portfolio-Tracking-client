"""Broker symbol

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import bisect
import datetime
import math
import os
import pandas as pd
import re
import threading

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Broker symbol -> Yahoo symbol ───────────────────────────────
#
# The broker symbol is the identity everywhere in this app: it is what an import
# writes, what reconciles against a statement, and what the user recognises. But
# it is not always what Yahoo calls the same security. Translation happens here,
# at the moment of the call, and the result is mapped straight back so no caller
# ever sees the Yahoo spelling.

_SYMBOL_MAP_CACHE = {"ts": 0.0, "map": {}}
_SYMBOL_MAP_TTL_SEC = 300

# Exchange suffixes worth probing, most likely first. Yahoo appends these to the
# bare symbol a broker exports for a non-US listing.
_YAHOO_EXCHANGE_SUFFIXES = (
    ".V",    # TSX Venture
    ".TO",   # Toronto
    ".CN",   # Canadian Securities Exchange
    ".NE",   # Cboe Canada / NEO
    ".L",    # London
    ".AX",   # Australia
    ".DE",   # Xetra
    ".HK",   # Hong Kong
)


def _yahoo_symbols_for(tickers):
    """Symbols to fetch for a batch, and how to hand the columns back.

    Returns (symbols, reverse, copies):
    * reverse {yahoo_symbol: broker_symbol} renames a fetched column back to
      the one broker symbol that asked for it, and only carries entries that
      actually differ.
    * copies {broker_symbol: column} covers a second spelling of a symbol
      already in the batch (Fidelity's BRKB beside Schwab's BRK-B). Each held
      spelling keeps its own column, filled from the one Yahoo download, rather
      than the second being sent to Yahoo as written, which Yahoo cannot price.
    """
    requested = [str(t or "").strip().upper() for t in tickers]
    present = set(requested)
    out, reverse, copies = [], {}, {}

    def fetch(symbol):
        if symbol not in out:
            out.append(symbol)

    for broker in requested:
        yahoo = _app._yahoo_symbol(broker)
        if yahoo == broker:
            fetch(broker)
        elif yahoo in present and _app._yahoo_symbol(yahoo) == yahoo:
            copies[broker] = yahoo
            fetch(yahoo)
        elif yahoo in present:
            # The other spelling is itself fetched as something else; asking
            # for this one as written is the only answer left.
            fetch(broker)
        elif yahoo in reverse:
            copies[broker] = reverse[yahoo]
        else:
            reverse[yahoo] = broker
            fetch(yahoo)
    return out, reverse, copies


def _copy_symbol_columns(frame, copies):
    """Add a column per {broker: source} in `copies`, holding source's data."""
    if not copies or frame is None or getattr(frame, "empty", True):
        return frame
    columns = frame.columns
    sources = set(copies.values())
    picks, labels = [], []
    if isinstance(columns, pd.MultiIndex):
        level = next(
            (lvl for lvl in range(columns.nlevels)
             if set(columns.get_level_values(lvl)) & sources),
            None,
        )
        if level is None:
            return frame
        for position, column in enumerate(columns):
            for broker, source in copies.items():
                if column[level] == source:
                    picks.append(position)
                    labels.append(column[:level] + (broker,) + column[level + 1:])
        if not picks:
            return frame
        extra = frame.iloc[:, picks].copy()
        extra.columns = pd.MultiIndex.from_tuples(labels, names=columns.names)
    else:
        for position, column in enumerate(columns):
            for broker, source in copies.items():
                if column == source:
                    picks.append(position)
                    labels.append(broker)
        if not picks:
            return frame
        extra = frame.iloc[:, picks].copy()
        extra.columns = labels
    return pd.concat([frame, extra], axis=1)


def _restore_broker_symbols(frame, reverse, copies=None):
    """Hand columns back under the broker symbols the caller passed."""
    if frame is None or getattr(frame, "empty", True):
        return frame
    if not reverse:
        return _copy_symbol_columns(frame, copies)
    columns = frame.columns
    if isinstance(columns, pd.MultiIndex):
        # yfinance uses (price_type, ticker) by default and (ticker, price_type)
        # under group_by="ticker". Rename whichever level holds the symbols;
        # a level with no match is left alone, so this works without having to
        # know which layout the caller asked for.
        for level in range(columns.nlevels):
            if set(columns.get_level_values(level)) & set(reverse):
                frame.columns = columns.set_levels(
                    [reverse.get(v, v) for v in columns.levels[level]], level=level
                )
                break
    else:
        frame.columns = [reverse.get(c, c) for c in columns]
    return _copy_symbol_columns(frame, copies)


def _yahoo_symbol_candidates(ticker):
    """Plausible Yahoo spellings for a broker symbol, best guess first.

    Preferred-share and share-class patterns (CIM-PRB, BRKB, ...) are NOT
    generated here — `market_symbols.yahoo_symbol_for_ticker` already covers
    those by pattern, and `_yahoo_symbol` checks it before this function is
    ever reached (see there). What's left, and what has no pattern to derive
    from, is a non-US listing a broker exports without its exchange suffix.
    """
    symbol = str(ticker or "").strip().upper()
    if not symbol:
        return []
    # Already Yahoo-shaped, or already resolved by the static map — nothing
    # left to guess.
    if symbol.endswith(_YAHOO_EXCHANGE_SUFFIXES):
        return []
    static = _app._yahoo_symbol_for_ticker(symbol)
    if static and static != symbol:
        return []
    candidates = []

    def add(candidate):
        if candidate and candidate != symbol and candidate not in candidates:
            candidates.append(candidate)

    # Only worth guessing a suffix onto a plain alphabetic symbol — anything
    # with its own punctuation or digits is already a specific spelling.
    if re.match(r"^[A-Z]{1,6}$", symbol):
        for suffix in _YAHOO_EXCHANGE_SUFFIXES:
            add(f"{symbol}{suffix}")
    return candidates


# Column labels yfinance uses for the measurement, as opposed to the symbol.
# `actions=True` adds the event columns; `auto_adjust=False` adds Adj Close.
_YF_FIELD_LABELS = {
    "open", "high", "low", "close", "adj close",
    "volume", "dividends", "stock splits", "capital gains",
}


def _ticker_level(columns):
    """Which level of a download's MultiIndex holds the symbols.

    Found by identifying the *field* level and taking the other one, never by
    testing which level contains the requested symbols: LOW and OPEN are real
    tickers, so a symbol-match test picks the wrong level for any portfolio
    that holds one of them. A level is the field level only when every label on
    it is a known yfinance field name and one of them is Close, which no
    plausible basket of tickers satisfies.
    """
    if not isinstance(columns, pd.MultiIndex) or columns.nlevels != 2:
        return None
    for level in range(2):
        values = {str(value).casefold() for value in columns.get_level_values(level)}
        if values and values <= _YF_FIELD_LABELS and "close" in values:
            return 1 - level
    return None


def _frame_symbols_with_data(frame, tickers):
    """Symbols that came back with at least one real observation.

    A rate-limited symbol is NOT absent from the frame: yfinance still emits
    its columns and fills them with NaN end to end. Presence therefore has to
    be judged on the values, not on the column labels.
    """
    if frame is None or getattr(frame, "empty", True):
        return set()
    wanted = {str(t).strip().upper() for t in tickers}
    columns = frame.columns
    level = _ticker_level(columns)
    present = set()
    if level is None:
        # Flat columns: a single-ticker download whose columns are the field
        # names. Any real observation means that one ticker priced.
        try:
            if len(wanted) == 1 and int(frame.notna().sum().sum()) > 0:
                return set(wanted)
        except Exception:
            return set()
        return set()
    for position, label in enumerate(columns):
        symbol = str(label[level]).strip().upper()
        if symbol not in wanted or symbol in present:
            continue
        try:
            if int(frame.iloc[:, position].notna().sum()) > 0:
                present.add(symbol)
        except Exception:
            continue
    return present


def _drop_symbol_columns(frame, symbols):
    """Remove every column belonging to `symbols` from a download frame."""
    if frame is None or getattr(frame, "empty", True) or not symbols:
        return frame
    unwanted = {str(s).strip().upper() for s in symbols}
    columns = frame.columns
    level = _ticker_level(columns)
    if level is None:
        return frame
    keep = [
        position for position, label in enumerate(columns)
        if str(label[level]).strip().upper() not in unwanted
    ]
    if len(keep) == len(columns):
        return frame
    return frame.iloc[:, keep]


def _as_multiindex_chunk(raw, symbol, caller_group_by):
    """Give a single-ticker download the column shape a multi-ticker one has."""
    if raw is None or getattr(raw, "empty", True):
        return raw
    if isinstance(raw.columns, pd.MultiIndex):
        return raw
    if caller_group_by == "ticker":
        # Caller wants (ticker, price_type) MultiIndex
        return pd.concat({symbol: raw}, axis=1)
    # Default yfinance format: (price_type, ticker) MultiIndex
    raw.columns = pd.MultiIndex.from_tuples([(col, symbol) for col in raw.columns])
    return raw


def _merge_download_frames(frames):
    """Concat chunk frames and drop the duplicate labels Yahoo sometimes repeats.

    A repeated label makes scalar lookups such as ``frame.loc[date, ticker]``
    return a Series instead of a number.
    """
    if not frames:
        return pd.DataFrame()
    combined = frames[0] if len(frames) == 1 else pd.concat(frames, axis=1)
    if combined.index.has_duplicates:
        combined = combined.loc[~combined.index.duplicated(keep="last")]
    if combined.columns.has_duplicates:
        combined = combined.loc[:, ~combined.columns.duplicated(keep="first")]
    return combined


# A recovery pass this size is no longer "the occasional dropped symbol".
# Below it, retrying is cheap enough that the outage test should not fire even
# when the missing share looks high: one absent name out of two is 50% of the
# batch but still just one request.
_MIN_MISSING_FOR_OUTAGE = 3
# Ceiling on recovery requests from a single batch, whatever the proportions.
_MAX_RECOVERY_REQUESTS = 8


def _looks_like_feed_outage(missing, tickers):
    """Whether a batch's empty symbols mean the feed failed, not the symbols.

    Half or more of the batch coming back empty is the feed refusing the
    account rather than Yahoo dropping names — but only once enough symbols are
    involved for the proportion to mean anything. A two-name request with one
    blank is a dropped symbol, and calling that an outage would suppress the
    recovery that fixes it.
    """
    return len(missing) >= _MIN_MISSING_FOR_OUTAGE and len(missing) * 2 >= len(tickers)


def _retry_unpriced_symbols(combined, tickers, kwargs, caller_group_by):
    """Re-request only the symbols the batch failed to price.

    Three rules keep this from making a throttle worse:

    * It runs *only* on the symbols with no observations, never on the whole
      list. A batch that mostly worked has a handful of genuine drop-outs, and
      those are cheap to fetch.
    * It does not run at all when the pattern says the feed failed rather than
      the symbols — firing one request per holding into a live rate limit is
      precisely what turns a brief throttle into a long one.
    * It stops at the first refusal, and never issues more than
      `_MAX_RECOVERY_REQUESTS` in one pass.
    """
    import yfinance as yf

    present = _frame_symbols_with_data(combined, tickers)
    missing = [t for t in tickers if str(t).strip().upper() not in present]
    if not missing or _looks_like_feed_outage(missing, tickers):
        return combined
    if _app.yahoo_gateway.is_cooling_down():
        return combined
    missing = missing[:_MAX_RECOVERY_REQUESTS]

    recovered = []
    for symbol in missing:
        try:
            raw = _app.yahoo_gateway.call(
                lambda s=symbol: yf.download(s, **kwargs),
                lock=_app._YF_DOWNLOAD_LOCK,
            )
        except Exception:
            # Includes YahooCooldown: the breaker closed partway through the
            # recovery pass, so stop asking rather than finish the list.
            break
        shaped = _as_multiindex_chunk(raw, symbol, caller_group_by)
        if shaped is not None and not getattr(shaped, "empty", True):
            recovered.append(shaped)

    if not recovered:
        return combined
    # Drop the all-NaN placeholders first: concatenating over them would leave
    # two columns per symbol, and the de-duplication below keeps the first —
    # which is the empty one.
    base = _drop_symbol_columns(combined, missing)
    frames = [base] if base is not None and not getattr(base, "empty", True) else []
    return _merge_download_frames(frames + recovered)


def _download_kwargs_key(kwargs):
    """Hashable identity for a download's parameters, for request coalescing."""
    return tuple(sorted((str(k), repr(v)) for k, v in kwargs.items()))


# Mirrors MIN_PERFORMANCE_DATE in src/utils/performancePeriods.js. Any real
# range starts long after this; anything earlier is a half-typed year.
_MIN_PERFORMANCE_DATE = datetime.date(1970, 1, 1)

# Mirrors the year buttons in PERFORMANCE_PERIODS (src/utils/performancePeriods.js).
_PERFORMANCE_YEAR_PERIODS = (1, 2, 3, 5, 6, 7, 8, 9, 10)
_PERFORMANCE_YEAR_PERIOD_KEYS = {f"{years}y": years for years in _PERFORMANCE_YEAR_PERIODS}


def _last_business_day(value):
    """Roll a date back to Friday when it lands on a weekend."""
    while value.weekday() >= 5:
        value -= datetime.timedelta(days=1)
    return value


def _previous_business_day(value):
    """The weekday before ``value``, skipping the weekend."""
    return _last_business_day(value - datetime.timedelta(days=1))


# A ledger balance at or below this many shares counts as closed. Broker
# fractional rounding leaves dust like 0.0001 after a full sale.
_LOT_CLOSE_TOLERANCE_SHARES = 1e-3


def _transactions_aligned_to_current_lots(transactions, current_holdings):
    """Drop a closed cycle once a holding has been sold out and re-bought.

    Gains & Losses, dividends, and realized gains already scope to the live
    row's purchase_date (the earliest lot still open). Growth, Total Return,
    Growth 2, and the Dashboard tracker must use the same floor or a prior
    round-trip keeps compounding as if those shares were never sold. A trim
    that never went to zero leaves purchase_date on the original lot, so its
    intra-period buys and sells still replay.
    """
    lot_start_by_key = {}
    for holding in current_holdings or []:
        if not isinstance(holding, dict):
            continue
        try:
            quantity = float(holding.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0
        if quantity <= 1e-9:
            continue
        start = _app._portfolio_event_date(holding.get("purchase_date"))
        if start is None:
            continue
        key = holding.get("position_key") or (
            holding.get("profile_id"),
            str(holding.get("ticker") or "").strip().upper(),
        )
        previous = lot_start_by_key.get(key)
        if previous is None or start < previous:
            lot_start_by_key[key] = start
    if not lot_start_by_key:
        return list(transactions or [])

    def key_for(raw):
        return raw.get("position_key") or (
            raw.get("profile_id"),
            str(raw.get("ticker") or "").strip().upper(),
        )

    # purchase_date is the earliest lot still open, and a partial sale can
    # move it forward by using up the oldest lots first. That is not a closed
    # cycle: the position was held the whole time. Clip only where the
    # ledger itself reaches zero on or before purchase_date. Without this, a
    # trimmed WPC held since 2021 lost its 2021-2023 history and pushed
    # From First Trade's start to a later, unrelated ticker's first activity.
    flows_by_key = {}
    for raw in transactions or []:
        if not isinstance(raw, dict):
            continue
        key = key_for(raw)
        start = lot_start_by_key.get(key)
        if start is None:
            continue
        event_date = _app._portfolio_event_date(raw.get("transaction_date"))
        if event_date is None or event_date > start:
            continue
        txn_type = str(raw.get("transaction_type") or "BUY").strip().upper()
        if txn_type not in {"BUY", "SELL"}:
            continue
        try:
            shares = abs(float(raw.get("shares") or 0))
        except (TypeError, ValueError):
            continue
        day = flows_by_key.setdefault(key, {}).setdefault(event_date, [0.0, 0.0])
        if txn_type == "BUY":
            day[0] += shares
        else:
            day[1] += shares

    floor_by_key = {}
    for key, days in flows_by_key.items():
        balance = 0.0
        floor = None
        closed_after_day = False
        for event_date in sorted(days):
            buys, sells = days[event_date]
            if closed_after_day:
                floor = event_date
                closed_after_day = False
            # Dates carry no time, so a same-day round trip is read
            # sell-first: the position closed that day and the buy reopens it.
            # A sale that leaves the recorded balance at or below zero is a
            # close, including one of shares held before the ledger began.
            balance -= sells
            if sells > 0 and balance <= _LOT_CLOSE_TOLERANCE_SHARES:
                if buys > 0:
                    floor = event_date
                else:
                    closed_after_day = True
                balance = 0.0
            balance += buys
        if floor is not None:
            floor_by_key[key] = floor
        elif closed_after_day:
            # Closed before purchase_date with the rebuy on or after it.
            floor_by_key[key] = lot_start_by_key[key]

    clipped = []
    for raw in transactions or []:
        if not isinstance(raw, dict):
            continue
        floor = floor_by_key.get(key_for(raw))
        if floor is None:
            clipped.append(raw)
            continue
        event_date = _app._portfolio_event_date(raw.get("transaction_date"))
        if event_date is None or event_date >= floor:
            clipped.append(raw)
    return clipped


def _should_apply_yahoo_split_adjustment(native_net, split_adjusted_net, snapshot_quantity):
    """Return True when as-traded shares should be converted into today's units.

    Yahoo Close is already in today's share basis. Schwab/Fidelity history is
    usually as-traded, so a later reverse split must scale those quantities or
    Start Value is priced in mixed units. Snowball's importer, though, already
    rewrites historical lots into today's units. Applying Yahoo's factor on top
    of that ledger makes the replay miss the saved snapshot, and the engine then
    invents an opening lot — overstating beginning value while current holdings
    still look right.

    Prefer the conversion that lands closer to the saved quantity. A tie (a
    round-trip that nets to zero either way) still converts, because the
    intra-period share count has to match Yahoo's split-adjusted close.
    """
    native_err = abs(float(snapshot_quantity or 0) - float(native_net or 0))
    split_err = abs(float(snapshot_quantity or 0) - float(split_adjusted_net or 0))
    return split_err <= native_err + 1e-8


def _event_date_key(value):
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()[:10]
    return str(value)[:10]


def _shares_after_yahoo_splits(ticker, event_date, shares, split_factors):
    """Multiply `shares` by Yahoo split factors strictly after `event_date`."""
    adjusted = float(shares or 0)
    for split_date, factor in split_factors.get(ticker) or ():
        if _event_date_key(split_date) <= _event_date_key(event_date):
            continue
        try:
            factor = float(factor)
        except (TypeError, ValueError):
            continue
        if factor <= 0 or math.isclose(factor, 1.0, rel_tol=1e-12, abs_tol=1e-12):
            continue
        adjusted *= factor
    return adjusted


# Share of the book that has to drop out before the replay stops being a
# portfolio return and starts being a return on whatever happened to survive.
# Below this a gap is a rounding error; at or above it the number is not the
# portfolio's and must not be presented as though it were.
_MATERIAL_COVERAGE_SHORTFALL = 0.02
# Past this the surviving slice is no longer a version of the portfolio at all,
# so the figure stops being a headline and becomes a footnote to the warning.
_SEVERE_COVERAGE_SHORTFALL = 0.20


def _holding_market_value(row):
    """Best available current value for one holding row."""
    for key in ("current_value", "market_value"):
        try:
            value = float(row.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if value:
            return abs(value)
    try:
        quantity = float(row.get("quantity") or 0)
    except (TypeError, ValueError):
        return 0.0
    for key in ("current_price", "price", "last_price"):
        try:
            price = float(row.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if price:
            return abs(quantity * price)
    # Cost basis last. It is the wrong number for a position that has moved,
    # but a stale weight still answers "is this most of the account?" — which
    # is the only question being asked here — far better than a zero does.
    for key in ("purchase_value", "broker_purchase_value"):
        try:
            value = float(row.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if value:
            return abs(value)
    return 0.0


def _bond_broker_price_series(symbol, index, transactions, current_holdings):
    """Step price series for a bond from broker prices, or None.

    Yahoo has no history for a CUSIP. Each trade's price holds from its date
    until the next one, the holding's saved price (from the latest positions
    file or trade) closes the window, and the first known price carries back
    to the start, so the bond counts at its broker value instead of dropping
    out of the portfolio's history.
    """
    points = []
    for txn in transactions or []:
        if not isinstance(txn, dict):
            continue
        sym = str(txn.get("market_symbol") or txn.get("ticker") or "").strip().upper()
        if sym != symbol:
            continue
        if str(txn.get("transaction_type") or "").strip().upper() not in {"BUY", "SELL"}:
            continue
        event_date = _app._portfolio_event_date(txn.get("transaction_date"))
        price = _safe_float_or_none(txn.get("price_per_share"))
        if event_date is not None and price and price > 0:
            points.append((pd.Timestamp(event_date), price))
    current = None
    for row in current_holdings or []:
        if not isinstance(row, dict):
            continue
        sym = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        price = _safe_float_or_none(row.get("current_price"))
        if sym == symbol and price and price > 0:
            current = price
    if not points and current is None:
        return None
    series = pd.Series(float("nan"), index=index, dtype=float)
    for event_date, price in sorted(points):
        later = series.index[series.index >= event_date]
        if len(later):
            series.loc[later[0]] = price
    if current is not None and len(series):
        series.iloc[-1] = current
    return series.ffill().bfill()


def _safe_float_or_none(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(number) else number


def _market_coverage_shortfall(
    missing_symbols,
    current_holdings,
    cash_equivalent_symbols=None,
):
    """Weigh the excluded symbols against the book they were excluded from.

    A list of dropped tickers cannot tell a reader whether the number built
    without them is off by a rounding error or is not their portfolio at all.
    Only the weight separates those, so it is measured here instead of being
    left to whoever reads the note. Symbols that are missing but hold no
    current value — a position closed inside the window — carry no weight and
    correctly raise nothing.

    A stable-NAV cash fund is different only after the replay has supplied its
    known $1.00 price. Silencing the warning while also leaving that balance out
    of Start and End Value overweights every risky asset in the portfolio. The
    caller therefore passes cash_equivalent_symbols only for funds it actually
    synthesized into the price frame; those balances count as covered here.
    """
    missing = {
        str(symbol).strip().upper()
        for symbol in (missing_symbols or [])
        if str(symbol or "").strip()
    }
    excluded_value = 0.0
    total_value = 0.0
    excluded_positions = 0
    cash_value = 0.0
    cash_positions = 0
    held_symbols = set()
    cash_symbols = {
        str(symbol).strip().upper()
        for symbol in (cash_equivalent_symbols or [])
        if str(symbol or "").strip()
    }
    held_unpriced = set()
    for row in current_holdings or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        if not symbol:
            continue
        value = _holding_market_value(row)
        total_value += value
        held_symbols.add(symbol)
        if symbol in cash_symbols:
            cash_value += value
            cash_positions += 1
            continue
        if symbol not in missing:
            continue
        excluded_value += value
        excluded_positions += 1
        held_unpriced.add(symbol)
    # No priced holdings means there is nothing to weigh against. Stay silent
    # rather than raising an alarm we cannot substantiate; the symbols are
    # still listed either way.
    weight = (excluded_value / total_value) if total_value > 0 else 0.0
    is_material = bool(held_unpriced) and weight >= _MATERIAL_COVERAGE_SHORTFALL
    if not is_material:
        severity = "none"
    elif weight >= _SEVERE_COVERAGE_SHORTFALL:
        severity = "severe"
    else:
        severity = "material"
    # Three reasons a symbol can be absent, and only one of them is a problem.
    # Splitting them here means every screen tells the same story instead of
    # each one re-deriving it from a flat list of tickers.
    return {
        "excluded_positions": excluded_positions,
        "excluded_value": round(excluded_value, 2),
        "covered_value": round(max(total_value - excluded_value, 0.0), 2),
        "portfolio_value": round(total_value, 2),
        "excluded_weight": round(weight, 6),
        "is_material": is_material,
        "severity": severity,
        "cash_equivalent_positions": cash_positions,
        "cash_equivalent_value": round(cash_value, 2),
        "cash_equivalent_symbols": sorted(cash_symbols),
        "held_unpriced_symbols": sorted(held_unpriced),
        "closed_unpriced_symbols": sorted(
            missing - cash_symbols - held_symbols,
        ),
    }


def _symbols_closed_outside_price_window(
    transactions,
    current_holdings,
    window_start,
    window_end,
):
    """Market symbols whose shares were flat for this whole price window.

    A closed ticker that last traded years earlier was never part of the
    replay, so naming it as unpriced makes Total Return and Growth disagree
    about a hole that this range does not have. Held symbols always stay.
    A symbol also stays when any of its positions lacks a dated buy or sell
    the replay could follow, because that ledger cannot prove the shares
    were already gone. A sell with no earlier buy closes shares that were
    already held. A later round trip does not stretch an earlier one across
    the gap between them.
    """
    if window_start is None or window_end is None:
        return set()

    held = set()
    for row in current_holdings or []:
        if not isinstance(row, dict):
            continue
        try:
            quantity = float(row.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0.0
        if quantity <= 1e-9:
            continue
        symbol = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        if symbol:
            held.add(symbol)

    positions = {}
    for raw in transactions or []:
        if not isinstance(raw, dict):
            continue
        symbol = str(raw.get("market_symbol") or raw.get("ticker") or "").strip().upper()
        if not symbol or symbol in held:
            continue
        explicit = raw.get("position_key")
        if isinstance(explicit, list):
            explicit = tuple(explicit)
        if not (isinstance(explicit, tuple) and explicit):
            explicit = (
                raw.get("profile_id"),
                str(raw.get("ticker") or "").strip().upper(),
            )
        entry = positions.setdefault(
            explicit, {"symbol": symbol, "events": [], "unproven": False},
        )
        if entry["symbol"] != symbol:
            entry["unproven"] = True
        event_date = _app._portfolio_event_date(raw.get("transaction_date"))
        try:
            shares = abs(float(raw.get("shares") or 0))
        except (TypeError, ValueError):
            shares = 0.0
        txn_type = str(raw.get("transaction_type") or "BUY").strip().upper()
        if shares <= 0:
            continue
        if event_date is None or txn_type not in {"BUY", "SELL"}:
            entry["unproven"] = True
            continue
        signed = shares if txn_type == "BUY" else -shares
        entry["events"].append((event_date, signed))

    outside = set()
    by_symbol = {}
    for entry in positions.values():
        by_symbol.setdefault(entry["symbol"], []).append(entry)
    for symbol, entries in by_symbol.items():
        if any(entry["unproven"] or not entry["events"] for entry in entries):
            continue
        overlaps = False
        for entry in entries:
            running = 0.0
            opened = None
            for event_date, signed in sorted(entry["events"], key=lambda item: item[0]):
                if signed < 0 and running <= 1e-9:
                    # Already held, with no opening row. Flat only after the sale,
                    # so a sale on or after the window still covers this range.
                    if event_date >= window_start:
                        overlaps = True
                        break
                    running = 0.0
                    opened = None
                    continue
                previous = running
                running = previous + signed
                if previous <= 1e-9 and running > 1e-9:
                    opened = event_date
                elif previous > 1e-9 and running <= 1e-9:
                    start = opened
                    if (
                        (start is None or start <= window_end)
                        and event_date >= window_start
                    ):
                        overlaps = True
                        break
                    running = 0.0
                    opened = None
            if overlaps:
                break
            if running > 1e-9:
                start = opened
                if start is None or start <= window_end:
                    overlaps = True
                    break
        if not overlaps:
            outside.add(symbol)
    return outside
_DISTRIBUTION_MATCH_LOOKBACK = datetime.timedelta(days=120)


def _merge_distribution_coverage_spans(spans):
    """Merge inclusive ISO-date spans; ``None`` is an unbounded endpoint."""
    normalized = []
    for start, end in spans or []:
        start_date = _app._portfolio_event_date(start) if start else None
        end_date = _app._portfolio_event_date(end) if end else None
        if (start and start_date is None) or (end and end_date is None):
            # None means open-ended. A date that cannot be read is not that:
            # treating it so would claim broker coverage for all of history.
            continue
        if start_date and end_date and end_date < start_date:
            start_date, end_date = end_date, start_date
        normalized.append((start_date, end_date))
    if not normalized:
        return []
    normalized.sort(key=lambda span: span[0] or datetime.date.min)
    merged = []
    for start, end in normalized:
        if not merged:
            merged.append([start, end])
            continue
        previous_start, previous_end = merged[-1]
        contiguous = (
            previous_end is None
            or start is None
            or start <= previous_end + datetime.timedelta(days=1)
        )
        if not contiguous:
            merged.append([start, end])
            continue
        if previous_end is None or end is None:
            merged[-1][1] = None
        elif end > previous_end:
            merged[-1][1] = end
    return [
        (
            start.isoformat() if start else None,
            end.isoformat() if end else None,
        )
        for start, end in merged
    ]


def _distribution_coverage_contains_window(spans, start, end):
    """Whether merged inclusive spans cover the complete requested window."""
    window_start = _app._portfolio_event_date(start) if start else None
    window_end = _app._portfolio_event_date(end) if end else None
    for span_start, span_end in _merge_distribution_coverage_spans(spans):
        parsed_start = _app._portfolio_event_date(span_start) if span_start else None
        parsed_end = _app._portfolio_event_date(span_end) if span_end else None
        starts_early_enough = parsed_start is None or (
            window_start is not None and parsed_start <= window_start
        )
        ends_late_enough = parsed_end is None or (
            window_end is not None and parsed_end >= window_end
        )
        if starts_early_enough and ends_late_enough:
            return True
    return False


def _tracker_position_keys(transactions, holdings):
    """Return canonical account-position keys represented by a tracker run."""
    keys = set()
    for row in list(transactions or []) + list(holdings or []):
        if not isinstance(row, dict):
            continue
        explicit = row.get("position_key")
        if isinstance(explicit, (tuple, list)) and len(explicit) > 1:
            keys.add((explicit[0], _app._accounting_symbol_for_ticker(explicit[1])))
        else:
            keys.add((
                row.get("profile_id"),
                _app._accounting_symbol_for_ticker(row.get("ticker")),
            ))
    return {key for key in keys if key[1]}


def _reconcile_tracker_payments(
    row_days, distribution_history, payment_events, included_positions, share_events,
    position_market_symbols, period,
):
    """Match ex-dates before applying the visible window to broker dollars."""
    import numpy as np

    recorded = np.zeros(len(row_days))
    replaced = {}
    undated = []
    resolved_dates = {}
    period_start = _app._portfolio_event_date((period or {}).get("start_date"))
    period_end = _app._portfolio_event_date((period or {}).get("end_date"))

    def record(position, pay_date, day, amount, *, matched, match_only):
        if matched:
            replaced.setdefault(position, set()).add(day)
            resolved_dates[(position, pay_date)] = day.isoformat()
        elif match_only:
            return
        if (period_start and day < period_start) or (period_end and day > period_end):
            return
        # An in-period payment can post on a non-trading day after the final quote.
        row = min(bisect.bisect_left(row_days, day), len(row_days) - 1)
        recorded[row] += amount

    for event in payment_events or ():
        if not isinstance(event, dict):
            continue
        position = event.get("position_key")
        if isinstance(position, list):
            position = tuple(position)
        if position not in included_positions:
            continue
        payment_date = _app._portfolio_event_date(event.get("payment_date"))
        ex_date = _app._portfolio_event_date(event.get("ex_date"))
        effective_date = ex_date or _app._portfolio_event_date(event.get("effective_date")) or payment_date
        try:
            amount = float(event.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        if effective_date is None or not math.isfinite(amount):
            continue
        match_only = event.get("match_only", False)
        if ex_date is not None:
            record(position, payment_date, ex_date, amount, matched=True, match_only=match_only)
        else:
            undated.append((payment_date or effective_date, position, amount, match_only))

    positions_to_match = {position for _, position, _, _ in undated}
    balances = {}
    for day, position, _, delta in share_events:
        if position not in positions_to_match:
            continue
        dates, shares = balances.setdefault(position, ([], []))
        dates.append(day)
        shares.append((shares[-1] if shares else 0.0) + delta)

    market_events = {}

    def candidates(position, payment_date):
        symbol = position_market_symbols.get(position)
        if symbol not in distribution_history.columns:
            return ()
        if symbol not in market_events:
            amounts = distribution_history[symbol]
            amounts = amounts[np.isfinite(amounts) & (amounts != 0)]
            market_events[symbol] = (list(amounts.index.date), amounts.tolist())
        dates, amounts = market_events[symbol]
        first = bisect.bisect_left(dates, payment_date - _DISTRIBUTION_MATCH_LOOKBACK)
        last = bisect.bisect_right(dates, payment_date)
        return zip(reversed(dates[first:last]), reversed(amounts[first:last]))

    unmatched = []
    for payment_date, position, amount, match_only in sorted(undated, key=lambda item: item[0]):
        taken = replaced.setdefault(position, set())
        trade_dates, quantities = balances.get(position, ((), ()))
        for ex_date, per_share in candidates(position, payment_date):
            if ex_date in taken:
                continue
            prior = bisect.bisect_left(trade_dates, ex_date) - 1
            shares = quantities[prior] if prior >= 0 else 0.0
            expected = shares * per_share
            # Market rates can be rounded to three decimals and broker cash to cents.
            if shares > 0 and amount * expected > 0 and abs(amount - expected) <= 0.01 + shares * 0.0005:
                record(position, payment_date, ex_date, amount, matched=True, match_only=match_only)
                break
        else:
            if not match_only:
                unmatched.append((payment_date, position, amount))

    for payment_date, position, amount in unmatched:
        # Keep the payment date when we cannot confirm the ex-date. Retain the
        # closest-event fallback for broker amounts that differ from market history.
        record(position, payment_date, payment_date, amount, matched=False, match_only=False)
        taken = replaced[position]
        candidate = next(
            (day for day, _ in candidates(position, payment_date) if day >= row_days[0] and day not in taken),
            None,
        )
        if candidate is not None:
            taken.add(candidate)

    replacement_rows = {
        position: {bisect.bisect_left(row_days, day) for day in dates if row_days[0] <= day <= row_days[-1]}
        for position, dates in replaced.items()
    }
    return recorded, replacement_rows, resolved_dates


def _xirr(cash_flows, guess=0.10):
    """Return the annualized IRR for irregularly dated cash flows.

    Cash paid into the investment is negative; proceeds, distributions, and
    ending value are positive. Solving in log-rate space keeps the search
    stable close to -100% and for unusually large positive returns. When a
    non-conventional flow pattern has more than one solution, prefer the root
    closest to the conventional 10% starting guess.
    """
    aggregated = {}
    for flow_date, amount in cash_flows or []:
        parsed_date = _app._portfolio_event_date(flow_date)
        try:
            parsed_amount = float(amount)
        except (TypeError, ValueError):
            continue
        if parsed_date is None or not math.isfinite(parsed_amount):
            continue
        aggregated[parsed_date] = aggregated.get(parsed_date, 0.0) + parsed_amount

    dated = sorted(
        (flow_date, amount)
        for flow_date, amount in aggregated.items()
        if abs(amount) > 1e-9
    )
    if len(dated) < 2 or dated[0][0] == dated[-1][0]:
        return None
    if not any(amount < 0 for _, amount in dated) or not any(amount > 0 for _, amount in dated):
        return None

    origin = dated[0][0]
    timed = [((flow_date - origin).days / 365.0, amount) for flow_date, amount in dated]

    def npv_at_log_rate(log_rate):
        total = 0.0
        try:
            for years, amount in timed:
                exponent = -log_rate * years
                if exponent > 700:
                    return math.copysign(math.inf, amount)
                if exponent < -700:
                    continue
                total += amount * math.exp(exponent)
            return total
        except (OverflowError, ValueError):
            return math.nan

    # Covers annual rates from about -99.9999% through +1,000,000%.
    log_min = math.log(0.000001)
    log_max = math.log(10001.0)
    steps = 640
    samples = [log_min + (log_max - log_min) * index / steps for index in range(steps + 1)]
    roots = []
    previous_log = samples[0]
    previous_value = npv_at_log_rate(previous_log)

    for current_log in samples[1:]:
        current_value = npv_at_log_rate(current_log)
        if math.isfinite(previous_value) and abs(previous_value) < 1e-7:
            roots.append(previous_log)
        if (
            math.isfinite(previous_value)
            and math.isfinite(current_value)
            and previous_value * current_value < 0
        ):
            low, high = previous_log, current_log
            low_value = previous_value
            for _ in range(100):
                middle = (low + high) / 2.0
                middle_value = npv_at_log_rate(middle)
                if not math.isfinite(middle_value) or abs(middle_value) < 1e-9:
                    low = high = middle
                    break
                if low_value * middle_value <= 0:
                    high = middle
                else:
                    low = middle
                    low_value = middle_value
            roots.append((low + high) / 2.0)
        previous_log = current_log
        previous_value = current_value

    if math.isfinite(previous_value) and abs(previous_value) < 1e-7:
        roots.append(previous_log)
    if not roots:
        return None

    unique_roots = []
    for root in roots:
        if not any(abs(root - existing) < 1e-7 for existing in unique_roots):
            unique_roots.append(root)
    target = math.log1p(guess)
    selected = min(unique_roots, key=lambda root: abs(root - target))
    result = math.exp(selected) - 1.0
    return result if math.isfinite(result) else None


@_route("/api/health", methods=["GET"])
def api_health():
    """Identify the backend instance started by the desktop launcher.

    A plain port check can accidentally attach an installed window to a
    developer's Flask process already listening on port 5001.  The launcher
    supplies a per-process token and waits for that token's fingerprint here
    before it opens the window. The token itself is the API credential, so
    this unauthenticated endpoint returns only its SHA-256.
    """
    token = os.environ.get(_app.api_security.TOKEN_ENV, "")
    return jsonify({
        "ok": True,
        "instance_token_sha256": _app.api_security.token_fingerprint(token) if token else "",
    })


@_route("/api/market-feed/status", methods=["GET"])
def market_feed_status():
    """Whether Yahoo requests are currently being held back, and for how long.

    Rate limiting used to be visible only as data that quietly went missing —
    blank grades, "--" in NAV cells, a scanner reporting no options. This
    reports the state directly so a screen can say the feed is cooling down and
    when it will resume, rather than presenting an outage as a result.
    """
    return jsonify({
        "ok": True,
        **_app.yahoo_gateway.breaker_state(),
        "price_reuse": _app.yahoo_gateway.reuse_stats(),
        "provider": _app.market_data_provider.provider_config(),
        "tiingo": _app.market_data_provider.runtime_status(),
    })


@_route("/api/market-feed/provider", methods=["GET", "POST"])
def market_feed_provider():
    """Read or save the explicit Tiingo-hybrid opt-in and validated key.

    A token is never returned. Enabling Tiingo always validates the candidate
    token first, and the provider independently checks the stored validation
    hash before every activation. A token in the database cannot enable Tiingo
    while the checkbox is off.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        requested = bool(data.get("use_tiingo"))
        clear_key = bool(data.get("clear_key"))
        test_only = bool(data.get("test_only"))
        supplied_key = str(data.get("tiingo_api_key") or "").strip()

        conn = _app.get_connection()
        try:
            existing = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (_app.market_data_provider.TIINGO_TOKEN_KEY,),
            ).fetchone()
            existing_key = str(existing["value"] or "").strip() if existing else ""
        finally:
            conn.close()

        candidate = "" if clear_key else (supplied_key or existing_key)
        if (requested or test_only) and not candidate:
            return jsonify({
                "error": "Enter a Tiingo API key before enabling Tiingo."
            }), 400

        # A newly supplied token is always tested, even when the checkbox is
        # currently off, so an unverified secret is never presented as ready.
        # Re-enabling a stored token revalidates it in case it was revoked.
        should_validate = bool(candidate and (supplied_key or requested))
        if should_validate:
            try:
                _app.market_data_provider.validate_token(candidate)
            except _app.market_data_provider.TiingoError as exc:
                return jsonify({
                    "error": f"Tiingo did not accept that key: {exc}",
                    "reason": exc.reason,
                }), 400
        if test_only:
            return jsonify({"ok": True, "valid": True})

        conn = _app.get_connection()
        try:
            if clear_key:
                conn.execute(
                    "DELETE FROM settings WHERE key IN (?, ?)",
                    (
                        _app.market_data_provider.TIINGO_TOKEN_KEY,
                        _app.market_data_provider.TIINGO_VALIDATED_HASH_KEY,
                    ),
                )
                requested = False
            elif supplied_key:
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (_app.market_data_provider.TIINGO_TOKEN_KEY, candidate),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (
                        _app.market_data_provider.TIINGO_VALIDATED_HASH_KEY,
                        _app.market_data_provider.token_hash(candidate),
                    ),
                )
            elif requested and candidate:
                # Revalidation refreshes the proof even when the token itself
                # was not retyped.
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (
                        _app.market_data_provider.TIINGO_VALIDATED_HASH_KEY,
                        _app.market_data_provider.token_hash(candidate),
                    ),
                )
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (_app.market_data_provider.USE_TIINGO_KEY, "true" if requested else "false"),
            )
            conn.commit()
        finally:
            conn.close()

        _app.market_data_provider.invalidate_config()
        _app.market_data_provider.reset_runtime_status()
        _app.yahoo_gateway.reset_reuse_cache()

    return jsonify({
        "ok": True,
        **_app.market_data_provider.provider_config(force=True),
        "runtime": _app.market_data_provider.runtime_status(),
    })


@_route("/api/fred/provider", methods=["GET", "POST"])
def fred_data_provider():
    """Read or save the user's own validated FRED API key.

    FRED requires each application user to use an individual key. The key is
    stored only in this installation's local database and is never returned.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        clear_key = bool(data.get("clear_key"))
        test_only = bool(data.get("test_only"))
        supplied_key = str(data.get("fred_api_key") or "").strip()

        conn = _app.get_connection()
        try:
            existing = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (_app.fred_provider.FRED_TOKEN_KEY,),
            ).fetchone()
            existing_key = str(existing["value"] or "").strip() if existing else ""
        finally:
            conn.close()

        candidate = "" if clear_key else (supplied_key or existing_key)
        if not clear_key and not candidate:
            return jsonify({"error": "Enter a FRED API key first."}), 400

        current_config = _app.fred_provider.provider_config(force=True)
        should_validate = bool(candidate and (supplied_key or test_only or not current_config.get("key_valid")))
        if should_validate:
            try:
                _app.fred_provider.validate_token(candidate)
            except _app.fred_provider.FredError as exc:
                return jsonify({"error": f"FRED did not accept that key: {exc}"}), 400
        if test_only:
            return jsonify({"ok": True, "valid": True})

        conn = _app.get_connection()
        try:
            if clear_key:
                conn.execute(
                    "DELETE FROM settings WHERE key IN (?, ?)",
                    (_app.fred_provider.FRED_TOKEN_KEY, _app.fred_provider.FRED_VALIDATED_HASH_KEY),
                )
            elif supplied_key or not current_config.get("key_valid"):
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (_app.fred_provider.FRED_TOKEN_KEY, candidate),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (_app.fred_provider.FRED_VALIDATED_HASH_KEY, _app.fred_provider.token_hash(candidate)),
                )
            conn.commit()
        finally:
            conn.close()

        _app.fred_provider.invalidate_config()
        _app._quadrant_cache.update(data=None, timestamp=0, fred_key_hash=None)

    return jsonify({
        "ok": True,
        **_app.fred_provider.provider_config(force=True),
        "key_url": _app.fred_provider.FRED_API_KEY_URL,
        "terms_url": _app.fred_provider.FRED_TERMS_URL,
    })


@_route("/api/alpha-vantage/provider", methods=["GET", "POST"])
def alpha_vantage_data_provider():
    """Read, test, save or remove the user's own Alpha Vantage API key.

    Free keys are licensed to one person for personal use. The key is stored
    only in this installation's local database and is never returned.
    """
    av = _app.alpha_vantage
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        clear_key = data.get("clear_key") is True
        test_only = data.get("test_only") is True
        supplied = str(data.get("alpha_vantage_api_key") or "").strip()
        saved = av._load_config(force=True)
        paid_plan = data["paid_plan"] is True if "paid_plan" in data else saved["paid_plan"]
        candidate = supplied or saved["token"]
        if not clear_key:
            if not candidate:
                return jsonify({"error": "Enter an Alpha Vantage API key first."}), 400
            if supplied or test_only or not saved["key_valid"]:
                try:
                    av.validate_token(candidate)
                except av.AlphaVantageError as exc:
                    return jsonify({"error": f"The key could not be confirmed: {exc}"}), 400
            if test_only:
                return jsonify({"ok": True, "valid": True})

        conn = _app.get_connection()
        try:
            if clear_key:
                conn.execute("DELETE FROM settings WHERE key IN (?, ?, ?, ?)",
                             (av.TOKEN_KEY, av.VALIDATED_HASH_KEY, av.USAGE_KEY, av.PAID_PLAN_KEY))
            else:
                conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", [
                    (av.TOKEN_KEY, candidate), (av.VALIDATED_HASH_KEY, av.token_hash(candidate)),
                    (av.PAID_PLAN_KEY, "1" if paid_plan else "0")])
            conn.commit()
        finally:
            conn.close()
        av.invalidate_config()
        if not clear_key and candidate != saved["token"]:
            av.reset_usage()
        elif not clear_key and paid_plan != saved["paid_plan"]:
            av.allow_again()

    return jsonify({"ok": True, **av.provider_config(force=True),
                    "key_url": av.KEY_URL, "premium_url": av.PREMIUM_URL, "terms_url": av.TERMS_URL})


@_route("/api/market-feed/price-reuse", methods=["GET", "POST"])
def market_feed_price_reuse():
    """Read or set the opt-in "reuse recent prices" preference.

    POST body: {"enabled": bool, "ttl_minutes": number}. Saving always clears
    whatever is currently held, so turning the setting off takes effect on the
    very next request rather than after the last cached window expires.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        enabled = bool(data.get("enabled"))
        try:
            minutes = float(data.get("ttl_minutes") or 10)
        except (TypeError, ValueError):
            minutes = 10.0
        minutes = max(1.0, min(60.0, minutes))
        conn = _app.get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (_app.PRICE_REUSE_ENABLED_KEY, "true" if enabled else "false"),
            )
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (_app.PRICE_REUSE_TTL_KEY, str(minutes)),
            )
            conn.commit()
        finally:
            conn.close()
        _app.yahoo_gateway.set_reuse_policy(enabled, minutes * 60.0)
    return jsonify({"ok": True, **_app.yahoo_gateway.reuse_stats()})


EXTENDED_HOURS_PRICES_KEY = "extended_hours_prices"


@_route("/api/market-feed/extended-hours", methods=["GET", "POST"])
def market_feed_extended_hours():
    """Read or set the opt-in "include extended-hours trades in prices" choice.

    POST body: {"enabled": bool}. The next price refresh picks it up.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        enabled = bool(data.get("enabled"))
        conn = _app.get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (EXTENDED_HOURS_PRICES_KEY, "true" if enabled else "false"),
            )
            conn.commit()
        finally:
            conn.close()
    return jsonify({"ok": True, "enabled": _app._extended_hours_setting()})


@_route("/api/market-feed/clear-price-cache", methods=["POST"])
def market_feed_clear_price_cache():
    """Drop every reused price so the next request goes to its provider."""
    _app.yahoo_gateway.reset_reuse_cache()
    return jsonify({"ok": True, **_app.yahoo_gateway.reuse_stats()})


@_route("/api/market-feed/resume", methods=["POST"])
def market_feed_resume():
    """Clear the cooldown early, at the user's request.

    The escalating cooldown is a good default but a poor cage: if Yahoo has in
    fact recovered, the user should be able to say so and retry immediately
    rather than wait out a 15-minute back-off.
    """
    _app.yahoo_gateway.reset_breaker()
    return jsonify({"ok": True, **_app.yahoo_gateway.breaker_state()})
_YF_INFO_CACHE = {}
_YF_INFO_TTL_SEC = 30 * 60
_YF_DIVIDENDS_CACHE = {}
_YF_DIVIDENDS_TTL_SEC = 30 * 60
_TOTAL_RETURN_MARKET_SNAPSHOT_CACHE = {}
# Guards the snapshot's bookkeeping and nothing slower. Saving an edit clears
# the snapshot, so holding this across a price download made the save wait for
# Yahoo.
_TOTAL_RETURN_MARKET_SNAPSHOT_LOCK = threading.Lock()
# Symbols a request is downloading right now, by market window. A second request
# that needs one of them waits for that download and reads the quote it stored,
# which is what keeps two account views on the same prices.
_TOTAL_RETURN_MARKET_SNAPSHOT_PENDING = {}
_TOTAL_RETURN_MARKET_SNAPSHOT_TTL_SEC = 10 * 60
_TOTAL_RETURN_MARKET_SNAPSHOT_MAX_WINDOWS = 12
_STOCK_SPLIT_HISTORY_CACHE = {}
_STOCK_SPLIT_HISTORY_TTL_SEC = 6 * 60 * 60


def _cache_value(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return tuple(_cache_value(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _cache_value(item)) for key, item in value.items()))
    return value


def _field_symbol_market_frame(frame, symbols):
    """Normalize a market download to ``(field, symbol)`` columns.

    A one-symbol yfinance response has flat field columns while a batch has a
    MultiIndex. Total Return's shared market snapshot grows as different
    account scopes request overlapping baskets, so it needs one internal shape
    before those responses can be merged safely.
    """
    if frame is None or getattr(frame, "empty", True):
        return pd.DataFrame()
    normalized = frame.copy(deep=True)
    if not isinstance(normalized.columns, pd.MultiIndex):
        if len(symbols) != 1:
            return normalized
        normalized.columns = pd.MultiIndex.from_tuples(
            [(column, symbols[0]) for column in normalized.columns]
        )
        return normalized
    ticker_level = _ticker_level(normalized.columns)
    if ticker_level == 0:
        normalized.columns = normalized.columns.swaplevel(0, 1)
    return normalized


def _market_batch_is_mostly_unpriced(frame, symbols):
    """Whether half or more of a downloaded batch has no closing price at all.

    That is what a throttled feed looks like: one or two symbols Yahoo does not
    list are normal and settle as unpriced, a batch that is mostly blank is an
    outage. A batch of two or three is too small to tell the two apart, and
    re-asking for it on every request would give up the stable quote the
    snapshot exists for.
    """
    if len(symbols) < 4 or not isinstance(frame.columns, pd.MultiIndex):
        return False
    priced = set()
    for field, symbol in frame.columns:
        if str(field) == "Close" and bool(frame[(field, symbol)].notna().any()):
            priced.add(str(symbol).strip().upper())
    unpriced = [symbol for symbol in symbols if symbol not in priced]
    return len(unpriced) * 2 >= len(symbols)

_UPLOAD_EXTENSION = re.compile(r"\.[A-Za-z0-9]{1,8}")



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
