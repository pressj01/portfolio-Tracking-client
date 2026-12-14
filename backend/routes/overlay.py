"""Trend Overlay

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


# ── Trend Overlay ─────────────────────────────────────────────────────────────
# Market-confirmed growth/inflation regime plus a volatility-adjusted trend
# state per ETF, combined into a position guide (trend_overlay.py), and the
# accuracy statistics that compare it with the Regime Quadrants maps and with
# trend-only / regime-only / buy-and-hold rules. One price download (about 55
# tickers since 2005) feeds all three endpoints and is kept for an hour.

_trend_overlay_state = {"close": None, "timestamp": 0, "ttl": 3600, "report": None, "model": None, "accuracy": {}}
_trend_overlay_lock = threading.Lock()


def _trend_overlay_data(force=False):
    """The shared price panel; a fresh download drops every derived result."""
    import trend_overlay as tov

    st = _trend_overlay_state
    if force or st["close"] is None or time.time() - st["timestamp"] > st["ttl"]:
        raw = _app._chunked_yf_download(tov.ALL_TICKERS, start=tov.HISTORY_START, auto_adjust=True, progress=False)
        close = raw["Close"].dropna(how="all") if not raw.empty else pd.DataFrame()
        if close.empty:
            raise ValueError("Market prices are unavailable right now")
        st.update(close=close, timestamp=time.time(), report=None, model=None, accuracy={})
    return st


def _trend_overlay_model(st):
    import trend_overlay as tov

    if st["model"] is None:
        st["model"] = tov.model(st["close"])
    return st["model"]


@_route("/api/macro/trend-overlay", methods=["POST"])
def macro_trend_overlay():
    import trend_overlay as tov

    body = request.get_json(silent=True) or {}
    try:
        with _trend_overlay_lock:
            st = _trend_overlay_data(force=bool(body.get("force")))
            if st["report"] is None:
                started = time.time()
                report = tov.build_report(st["close"])
                report["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
                report["compute_seconds"] = round(time.time() - started, 1)
                st["report"] = report
            return jsonify(st["report"])
    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e)}), 502


@_route("/api/macro/trend-overlay/accuracy", methods=["POST"])
def macro_trend_overlay_accuracy():
    """Body: {horizon_weeks?: 1|4|13, long_only?: bool, start?: "YYYY-MM-DD"}."""
    import trend_overlay as tov

    body = request.get_json(silent=True) or {}
    try:
        horizon = int(body.get("horizon_weeks") or 4)
    except (TypeError, ValueError):
        horizon = 4
    long_only = bool(body.get("long_only", True))
    start = body.get("start") or None
    try:
        # The Economic Data Map needs the Quadrants tab's FRED history; without
        # a FRED key the comparison runs on the two market-priced methods.
        fred_history = None
        fred_key = _app.fred_provider.active_key()
        fred_key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
        quadrant = _app._quadrant_cache.get("data")
        if fred_key and (not quadrant or _app._quadrant_cache.get("fred_key_hash") != fred_key_hash):
            resp = _app.macro_quadrant()
            quadrant = None if isinstance(resp, tuple) else resp.get_json()
        if quadrant:
            fred_history = quadrant.get("fred_history")

        with _trend_overlay_lock:
            st = _trend_overlay_data()
            key = (horizon, long_only, start, fred_key_hash if fred_history else None)
            if key not in st["accuracy"]:
                m = _trend_overlay_model(st)
                result = tov.accuracy_report(m, fred_history, horizon, long_only, start)
                result["econ_available"] = bool(fred_history)
                result["fred_key_required"] = not bool(fred_key)
                st["accuracy"][key] = result
            return jsonify(st["accuracy"][key])
    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e)}), 502


@_route("/api/macro/trend-overlay/ticker", methods=["POST"])
def macro_trend_overlay_ticker():
    """Body: {ticker, long_only?: bool, start?: "YYYY-MM-DD"} - one ETF's backtest."""
    import trend_overlay as tov

    body = request.get_json(silent=True) or {}
    ticker = str(body.get("ticker") or "SPY").strip().upper()
    try:
        with _trend_overlay_lock:
            st = _trend_overlay_data()
            m = _trend_overlay_model(st)
            return jsonify(tov.ticker_backtest(m["panel"], m["expect"], m["states"], ticker,
                                               bool(body.get("long_only", True)), body.get("start") or None))
    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e)}), 502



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
