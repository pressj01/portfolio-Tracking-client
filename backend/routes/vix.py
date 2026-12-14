"""VIX term structure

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


_macro_vix_lock = threading.Lock()


@_route("/api/macro/vix", methods=["POST"])
def macro_vix():
    import macro_vix as mv

    body = request.get_json(silent=True) or {}
    force = body.get("force") is True
    with _macro_vix_lock:
        cache = _app._macro_vix_cache
        if not force and cache["data"] and time.monotonic() < cache["expires"]:
            return jsonify(cache["data"])
        try:
            raw = _app._chunked_yf_download(mv.PRICE_TICKERS, start=mv.HISTORY_START, auto_adjust=False, progress=False)
            closes = raw["Close"] if isinstance(raw, pd.DataFrame) and "Close" in raw else pd.DataFrame()
            closes = closes.dropna(how="all").sort_index()
            if closes.empty:
                raise ValueError("VIX index data is unavailable right now")
            spot_series = closes[mv.SPX].dropna() if mv.SPX in closes else pd.Series(dtype=float)
            live = _app._spx_market_open()
            skew = _app._load_spx_skew(float(spot_series.iloc[-1]), live) if len(spot_series) else None
            log = None
            try:
                log = mv.skew_log(skew["skew"] if skew else None, record=bool(skew and live),
                                  expiration=skew and skew["expiration"], dte=skew and skew["dte"])
            except Exception:
                _app.app.logger.warning("VIX tab could not update the SPX skew log", exc_info=True)
            report = mv.build_report(closes, skew, log)
            report["market_open"] = live
            report["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
            # A missing skew is usually a passing Yahoo hiccup: retry on the next load.
            cache.update(data=report, expires=time.monotonic() + (600 if skew else 60))
            return jsonify(report)
        except ValueError as e:
            return jsonify({"error": str(e)}), 422
        except Exception as e:
            _app.app.logger.exception("VIX tab failed")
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
