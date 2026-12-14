"""Macro Pulse

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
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


_macro_pulse_lock = threading.Lock()


@_route("/api/macro/pulse", methods=["POST"])
def macro_pulse():
    import macro_pulse as mp
    from concurrent.futures import ThreadPoolExecutor

    body = request.get_json(silent=True) or {}
    force = bool(body.get("force"))
    fred_key = _app.fred_provider.active_key()
    fred_key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
    cache = _app._macro_pulse_cache

    def fresh():
        return (not force and cache["data"] and cache.get("fred_key_hash") == fred_key_hash
                and time.time() - cache["timestamp"] < cache["ttl"])

    if fresh():
        return jsonify(cache["data"])
    with _macro_pulse_lock:
        if fresh():
            return jsonify(cache["data"])
        try:
            started = time.time()

            def network():
                # Downloads stay on one thread: yfinance shares state between calls.
                raw = _app._chunked_yf_download(mp.PRICE_TICKERS, start="2005-01-01", auto_adjust=True, progress=False)
                prices = raw["Close"].dropna(how="all").sort_index()
                quadrant = _app._quadrant_cache.get("data")
                if not quadrant or _app._quadrant_cache.get("fred_key_hash") != fred_key_hash:
                    with _app.app.app_context():
                        resp = _app.macro_quadrant()
                    quadrant = None if isinstance(resp, tuple) else resp.get_json()
                return prices, quadrant

            def fred_series():
                out = {}
                if not fred_key:
                    return out

                def _get(series_id):
                    try:
                        return series_id, _app._fetch_fred_series(series_id, fred_key, start="1995-01-01")["value"]
                    except Exception:
                        return series_id, None

                with ThreadPoolExecutor(max_workers=8) as inner:
                    for sid, series in inner.map(_get, mp.FRED_IDS):
                        if series is not None and len(series):
                            out[sid] = series
                return out

            with ThreadPoolExecutor(max_workers=2) as pool:
                net_f = pool.submit(network)
                fred_f = pool.submit(fred_series)
                prices, quadrant = net_f.result()
                fred = fred_f.result()
            if prices.empty:
                raise ValueError("Market prices are unavailable right now")
            result = mp.build_report(prices, fred, quadrant)
            result["fred_key_required"] = not bool(fred_key)
            result["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
            result["compute_seconds"] = round(time.time() - started, 1)
            cache.update(data=result, timestamp=time.time(), fred_key_hash=fred_key_hash)
            return jsonify(result)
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
