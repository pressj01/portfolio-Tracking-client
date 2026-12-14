"""Analytics: Yield Trend

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Analytics: Yield Trend ────────────────────────────────────────────────────

@_route("/api/analytics/yield-trend", methods=["POST"])
def analytics_yield_trend():
    import yfinance as yf
    data = request.get_json() or {}
    req_tickers = [t.upper() for t in data.get("tickers", [])]
    period = data.get("period", "2y")
    if not req_tickers:
        return jsonify({"series": []})

    result_series = []
    for t in req_tickers:
        try:
            tk = _app._yf_ticker(t)
            hist = tk.history(period=period)
            divs = tk.dividends
            if hist.empty or divs.empty:
                continue

            # Make both timezone-naive for comparison
            hist.index = hist.index.tz_localize(None)
            divs.index = divs.index.tz_localize(None)

            dates_out = []
            values_out = []
            close_prices = hist["Close"]
            # Compute trailing 12-month yield at sampled points
            step = max(1, len(close_prices) // 100)
            for i in range(step, len(close_prices), step):
                date = close_prices.index[i]
                price = float(close_prices.iloc[i])
                if price <= 0:
                    continue
                start = date - pd.Timedelta(days=365)
                ttm_divs = divs[(divs.index >= start) & (divs.index <= date)]
                ttm_yield = float(ttm_divs.sum()) / price * 100
                dates_out.append(date.strftime("%Y-%m-%d"))
                values_out.append(round(ttm_yield, 3))

            if dates_out:
                result_series.append({"ticker": t, "dates": dates_out, "values": values_out})
        except Exception:
            continue

    return jsonify({"series": result_series})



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
