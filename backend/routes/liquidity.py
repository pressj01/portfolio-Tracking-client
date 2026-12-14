"""Liquidity: stablecoin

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


_liquidity_lock = threading.Lock()


@_route("/api/macro/liquidity", methods=["POST"])
def macro_liquidity_report():
    import requests as _req
    import macro_liquidity as ml
    from concurrent.futures import ThreadPoolExecutor

    body = request.get_json(silent=True) or {}
    force = body.get("force") is True
    fred_key = _app.fred_provider.active_key()
    key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
    with _liquidity_lock:
        cache = _app._liquidity_cache
        if (not force and cache["data"] and cache["fred_key_hash"] == key_hash
                and time.monotonic() < cache["expires"]):
            return jsonify(cache["data"])
        try:
            def stable(item):
                key, _, coin_id = item
                params = {"stablecoin": coin_id} if coin_id else None
                resp = _req.get(ml.LLAMA_URL, params=params, timeout=30)
                resp.raise_for_status()
                return key, ml.llama_series(resp.json())

            def fred_one(series_id):
                try:
                    return series_id, _app._fetch_fred_series(series_id, fred_key, start="2018-01-01")["value"]
                except Exception:
                    return series_id, None

            def btc():
                raw = _app._chunked_yf_download([ml.BTC], start="2016-01-01", auto_adjust=True, progress=False)
                close = raw["Close"] if isinstance(raw, pd.DataFrame) and "Close" in raw else pd.DataFrame()
                if isinstance(close, pd.DataFrame):
                    close = close[ml.BTC] if ml.BTC in close else close.squeeze()
                return close.dropna() if close is not None else pd.Series(dtype=float)

            with ThreadPoolExecutor(max_workers=10) as pool:
                stable_jobs = [pool.submit(stable, s) for s in ml.STABLECOINS]
                fred_jobs = [pool.submit(fred_one, f) for f in ml.FRED_IDS] if fred_key else []
                btc_job = pool.submit(btc)
                stables = {}
                for job in stable_jobs:
                    try:
                        k, s = job.result()
                        stables[k] = s
                    except Exception:
                        _app.app.logger.warning("Liquidity could not load stablecoin supply", exc_info=True)
                fred = {k: v for k, v in (j.result() for j in fred_jobs) if v is not None}
                try:
                    btc_close = btc_job.result()
                except Exception:
                    btc_close = pd.Series(dtype=float)
            report = ml.build_report(stables, btc_close, fred)
            report["fred_key_required"] = not bool(fred_key)
            report["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
            cache.update(data=report, fred_key_hash=key_hash, expires=time.monotonic() + 1800)
            return jsonify(report)
        except ValueError as e:
            return jsonify({"error": str(e)}), 422
        except Exception as e:
            _app.app.logger.exception("Liquidity tab failed")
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
