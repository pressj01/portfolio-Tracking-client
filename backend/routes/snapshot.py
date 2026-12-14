"""Market Snapshot

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd
import threading
import time

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Market Snapshot ─────────────────────────────────────────────────────────
# Today's market at a glance (opened from the Dashboard). Quotes use the
# batched live-quote call; the intraday lines one Yahoo 5-minute download,
# reused for two minutes because the page refreshes every minute.

_market_snapshot_intraday = {"data": None, "at": 0.0}
_market_snapshot_lock = threading.Lock()
MARKET_SNAPSHOT_INTRADAY_TTL = 120


def _market_snapshot_intraday_lines(symbols, force=False):
    cache = _market_snapshot_intraday
    if not force and cache["data"] is not None and time.time() - cache["at"] < MARKET_SNAPSHOT_INTRADAY_TTL:
        return cache["data"]
    lines = {}
    try:
        raw = _app._chunked_yf_download(list(symbols), period="1d", interval="5m", auto_adjust=False,
                                   prepost=False, provider_override="yahoo", progress=False)
        close = raw["Close"] if isinstance(raw, pd.DataFrame) and "Close" in raw else pd.DataFrame()
        if isinstance(close, pd.Series):
            close = close.to_frame(symbols[0])
        for sym in symbols:
            if sym not in close:
                continue
            s = close[sym].dropna()
            if s.empty:
                continue
            idx = s.index
            if getattr(idx, "tz", None) is not None:
                idx = idx.tz_convert("America/New_York")
            lines[sym] = [(stamp.strftime("%H:%M"), float(v)) for stamp, v in zip(idx, s.values)]
    except Exception:
        _app.app.logger.warning("Market Snapshot could not load intraday prices", exc_info=True)
        return cache["data"] or {}
    cache.update(data=lines, at=time.time())
    return lines


@_route("/api/market-snapshot")
def market_snapshot():
    """Today's indexes, volatility, rates, dollar, metals, energy, Bitcoin and sectors."""
    import live_quote
    import market_snapshot as ms

    force = request.args.get("force") == "1"
    with _market_snapshot_lock:
        rows, meta = live_quote.fetch_live_quotes(ms.SYMBOLS, live_quote._yahoo_request)
        quotes = {sym: rows.get(sym.upper()) for sym in ms.SYMBOLS}
        intraday = _market_snapshot_intraday_lines(ms.SYMBOLS, force=force)
    if not any(quotes.values()):
        return jsonify(error=meta.get("error") or "Market prices are unavailable right now",
                       cooling_down=bool(meta.get("cooling_down"))), 502
    payload = ms.build_snapshot(quotes, intraday, stale=meta.get("stale"))
    payload["cooling_down"] = bool(meta.get("cooling_down"))
    return jsonify(payload)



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
