"""Options Positioning tab and after-close collection, registered by options_api."""
from contextlib import closing
import json
import threading
import time

from flask import current_app, jsonify, request
import yfinance as yf

import macro_positioning as mp
import yahoo_gateway
from config import get_connection
from market_calendar import eastern_now, nyse_session_close_hour
from refresh_sessions import closes_by_session, current_sessions

_lock = threading.Lock()
_cache = {}


def register_routes(app):
    app.add_url_rule("/api/macro/positioning", view_func=macro_positioning, methods=["POST"])


def _prices(ticker, session, period="1mo", bars=None):
    frame = yahoo_gateway.call(lambda: ticker.history(
        period=period, auto_adjust=False, actions=False, timeout=10), fail_fast=True)
    prices = closes_by_session(frame["Close"]) if "Close" in frame else {}
    if session not in prices or len(prices) < 6:
        raise ValueError("Waiting for current session prices")
    if bars is not None:
        # Daily range for wall scoring; a missing high or low falls back to the close.
        lows = closes_by_session(frame["Low"]) if "Low" in frame else {}
        highs = closes_by_session(frame["High"]) if "High" in frame else {}
        bars.update({day: (lows.get(day, close), highs.get(day, close), close)
                     for day, close in prices.items()})
    return {day: prices[day] for day in sorted(prices) if day <= session}


def _context(conn, session, previous):
    # These existing logs are created lazily by their respective tabs.
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    ctx = {}
    for table, fields, condition, keys in (
        ("breadth_daily_log", "pct_above_50", "source='live'", ["breadth"]),
        ("macro_verdict_log", "tone, verdict", "tab='liquidity'", ["liquidity", "liquidity_state"]),
        ("cboe_put_call_daily", "total", "total IS NOT NULL", ["put_call"]),
    ):
        if table not in tables:
            continue
        row = conn.execute(f"SELECT observed_on, {fields} FROM {table} WHERE {condition} "
                           "AND observed_on IN (?, ?) ORDER BY observed_on DESC LIMIT 1",
                           (session.isoformat(), previous.isoformat())).fetchone()
        if row:
            ctx[keys[0] + "_date"] = row[0]
            ctx.update(zip(keys, row[1:]))
    return ctx


def _market(symbol, session, prior, closes, warnings, bars):
    ticker = yf.Ticker(symbol)
    # A year of sessions so every recorded close can be scored against later prices.
    prices = _prices(ticker, session, "1y", bars.setdefault(symbol, {}))
    if symbol == "SPY":
        closes.update(prices)
    spot = prices[session]
    dates = yahoo_gateway.call(lambda: ticker.options, fail_fast=True)
    books = {}
    selected = mp.expirations(dates, session)
    for expiry, days in selected.items():
        try:
            chain = yahoo_gateway.coalesce(
                ("options.chain", symbol, expiry),
                lambda: yahoo_gateway.call(lambda: ticker.option_chain(expiry), fail_fast=True))
            rows = list(mp.contracts(chain, spot, days))
            if any(r[1] > 0 for r in rows) and any(r[1] < 0 for r in rows):
                books[expiry] = (days, rows)
        except Exception:
            current_app.logger.warning("Chain unavailable for %s %s", symbol, expiry, exc_info=True)
    if books and len(books) < max(3, len(selected)):
        warnings.append(f"{symbol} has partial coverage ({len(books)} expirations).")
    return mp.analyze(symbol, spot, 100 * (spot / list(prices.values())[-6] - 1), books, prior)


def _build(conn, session, previous, now, final, history):
    prior = {m["symbol"]: m for r in history if r["session"] == previous.isoformat()
             for m in r["markets"]}
    ctx = _context(conn, session, previous)
    markets, warnings, closes, bars = [], [], {}, {}
    for symbol in mp.SYMBOLS:
        try:
            markets.append(_market(symbol, session, prior.get(symbol), closes, warnings, bars))
        except Exception as exc:
            current_app.logger.warning("Positioning unavailable for %s", symbol, exc_info=True)
            reason = str(exc) if isinstance(exc, ValueError) else "Yahoo data unavailable"
            warnings.append(f"{symbol} • {reason}")
    try:
        prices = _prices(yf.Ticker("^VIX"), session)
        ctx.update(vix=round(prices[session], 2),
                   vix_change=round(prices[session] - list(prices.values())[-6], 2))
    except Exception:
        warnings.append("VIX unavailable. Its vote was omitted.")
    result = dict(session=session.isoformat(), fetched=now.strftime("%Y-%m-%d %H:%M"),
                  markets=markets, context=ctx, warnings=warnings, **mp.outlook(markets, ctx))
    # Never reconstruct an old session from today's chain or rewrite a scored forecast.
    if final and result["bias"] != "Insufficient data":
        snapshot = dict(result, markets=[{k: v for k, v in m.items() if k != "profile"}
                                         for m in markets])
        with conn:
            conn.execute("INSERT OR IGNORE INTO option_positioning_daily VALUES (?, ?)",
                         (result["session"], json.dumps(snapshot, allow_nan=False)))
        _add_open_interest(conn, result["session"], markets)
    result["accuracy"] = mp.accuracy(history, closes)
    result["wall_accuracy"] = mp.wall_accuracy(history, bars)
    result["history"] = [dict(session=r["session"], bias=r["bias"], markets=r["markets"])
                         for r in history if r["session"] < result["session"]][:20]
    return result


def _add_open_interest(conn, session, markets):
    """Add open-interest walls to a close saved before they were collected.

    Only the same session's after-close chain is used, and the gamma walls and
    forecast already saved are left untouched.
    """
    row = conn.execute("SELECT report FROM option_positioning_daily WHERE observed_on=?",
                       (session,)).fetchone()
    if not row:
        return
    saved = json.loads(row[0])
    current = {m["symbol"]: m.get("oi") for m in markets}
    changed = False
    for m in saved["markets"]:
        if not m.get("oi") and current.get(m["symbol"]):
            m["oi"] = current[m["symbol"]]
            changed = True
    if changed:
        with conn:
            conn.execute("UPDATE option_positioning_daily SET report=? WHERE observed_on=?",
                         (json.dumps(saved, allow_nan=False), session))


def macro_positioning():
    body = request.get_json(silent=True) or {}
    collect = body.get("collect") is True
    with _lock, closing(get_connection()) as conn:
        now = eastern_now()
        previous, session = current_sessions(now)
        final = (now.date() == session and
                 now.hour * 60 + now.minute >= nyse_session_close_hour(session) * 60 + 15)
        saved = conn.execute("SELECT report FROM option_positioning_daily WHERE observed_on=?",
                             (session.isoformat(),)).fetchone()
        if collect and (not final or saved):
            return jsonify(skipped=True)
        if collect:
            if yahoo_gateway.is_cooling_down():
                return jsonify(skipped=True)
            if _cache.get("attempt_session") == session and time.monotonic() < _cache["retry_at"]:
                return jsonify(skipped=True)
            _cache.update(attempt_session=session, retry_at=time.monotonic() + 3600)
        key = (session, final, now.date())
        if (_cache.get("key") == key and _cache["until"] > time.monotonic()
                and body.get("force") is not True):
            return jsonify(_cache["data"])
        history = [json.loads(r[0]) for r in conn.execute(
            "SELECT report FROM option_positioning_daily ORDER BY observed_on DESC LIMIT 252")]
        result = _build(conn, session, previous, now, final, history)
        if not result["markets"]:
            if not history:
                _cache.update(data=None, until=0, failed=True)
                return jsonify(error="No current option chains. Check Yahoo availability and retry.",
                               warnings=result["warnings"]), 503
            result = dict(history[0], stale=True, warnings=result["warnings"],
                          history=history[1:21], accuracy=[], wall_accuracy=[])
        result["recorded"] = bool(conn.execute(
            "SELECT 1 FROM option_positioning_daily WHERE observed_on=?", (result["session"],)
        ).fetchone())
        _cache.update(key=key, until=time.monotonic() + (120 if result["warnings"] else 600), failed=False,
                      data=result)
        return jsonify(result)
