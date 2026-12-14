"""Orca market rules

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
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


_orca_lock = threading.Lock()
_orca_backtest_cache = {"data": None, "expires": 0, "fred_key_hash": None}
_orca_backtest_lock = threading.Lock()


def _load_orca_inputs(fred_key, start, end, tickers, fred_ids):
    from concurrent.futures import ThreadPoolExecutor

    def prices():
        try:
            return _app._chunked_yf_download(tickers, start=start, end=end, auto_adjust=False)
        except Exception:
            _app.app.logger.warning("Orca could not load market prices")
            return pd.DataFrame()

    def fred_series(series_id):
        try:
            return series_id, _app._fetch_fred_series(series_id, fred_key, start=start)["value"]
        except Exception:
            _app.app.logger.warning("Orca could not load FRED series %s", series_id)
            return series_id, None

    with ThreadPoolExecutor(max_workers=len(fred_ids) + 1) as pool:
        price_job = pool.submit(prices)
        fred = dict(pool.map(fred_series, fred_ids))
        return price_job.result(), fred


@_route("/api/macro/orca", methods=["POST"])
@_route("/api/macro/orca/backtest", methods=["POST"], defaults={"historical": True})
def macro_orca(historical=False):
    import macro_orca as orca

    body = request.get_json(silent=True)
    force = isinstance(body, dict) and body.get("force") is True
    fred_key = _app.fred_provider.active_key()
    if not fred_key:
        return jsonify(orca.build_report(pd.DataFrame(), {}) | {"fred_key_required": True})

    key_hash = _app.fred_provider.token_hash(fred_key)
    cache, lock = (_orca_backtest_cache, _orca_backtest_lock) if historical else (_app._orca_cache, _orca_lock)
    with lock:
        if not force and cache["fred_key_hash"] == key_hash and time.monotonic() < cache["expires"]:
            return jsonify(cache["data"])

        market_time = pd.Timestamp.now(tz="America/New_York")
        # The daily quote can include the running session until the market closes.
        end = (market_time.date() + datetime.timedelta(days=int(market_time.hour >= 16))).isoformat()
        if historical:
            import orca_backtest

            prices, fred = _load_orca_inputs(fred_key, orca_backtest.HISTORY_START, end,
                                             ["HYG", "IEF", "^GSPC"], ("DGS10", "BAA10Y"))
            report = orca_backtest.build_report(prices, fred)
            complete = report["test"] and len(report["test"]["summary"]) == 3
            ttl = 6 * 3600
        else:
            start = (market_time - pd.DateOffset(years=5)).date().isoformat()
            prices, fred = _load_orca_inputs(fred_key, start, end, ["HYG", "IEF"], orca.FRED_IDS)
            report = orca.build_report(prices, fred)
            complete = all(report["rules"].values()) and report["core_cpi"]
            ttl = 1800

        # Retry incomplete data sooner while still coalescing normal tab loads.
        cache.update(data=report, fred_key_hash=key_hash,
                     expires=time.monotonic() + (ttl if complete else 120))
        return jsonify(report)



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
