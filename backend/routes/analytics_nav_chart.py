"""Analytics: NAV Erosion Chart

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Analytics: NAV Erosion Chart ──────────────────────────────────────────────

@_route("/api/analytics/nav-erosion-chart", methods=["POST"])
def analytics_nav_erosion_chart():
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
            if hist.empty:
                continue

            hist.index = hist.index.tz_localize(None)
            close_prices = hist["Close"]

            # Build cumulative dividends
            cum_divs = [0.0] * len(close_prices)
            if not divs.empty:
                divs.index = divs.index.tz_localize(None)
                running = 0.0
                div_idx = 0
                sorted_divs = divs.sort_index()
                for i, date in enumerate(close_prices.index):
                    while div_idx < len(sorted_divs) and sorted_divs.index[div_idx] <= date:
                        running += float(sorted_divs.iloc[div_idx])
                        div_idx += 1
                    cum_divs[i] = round(running, 4)

            # Total return line (price + cumulative dividends, normalized to starting price)
            start_price = float(close_prices.iloc[0])
            total_return = [round(float(close_prices.iloc[i]) + cum_divs[i] - start_price + start_price, 2) for i in range(len(close_prices))]

            step = max(1, len(close_prices) // 200)
            dates = [d.strftime("%Y-%m-%d") for d in close_prices.index[::step]]
            prices = [round(float(v), 2) for v in close_prices.values[::step]]
            cum_d = [cum_divs[i] for i in range(0, len(cum_divs), step)]
            total_r = [total_return[i] for i in range(0, len(total_return), step)]

            result_series.append({
                "ticker": t, "dates": dates, "prices": prices,
                "cum_dividends": cum_d, "total_return_line": total_r,
            })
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
