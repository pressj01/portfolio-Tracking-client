"""S&P 500 Performance

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from datetime import datetime, timedelta
from flask import jsonify
import math

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── S&P 500 Performance ───────────────────────────────────────────────────────

def _now():
    """The clock this route reads; tests replace it."""
    return datetime.now()


def _ytd_year(today):
    """The year YTD measures: that of the latest NYSE session on or before today.

    The Dashboard's shared YTD counts from the latest market session the same
    way (_resolve_total_return_period), so until the new year's first session
    (Jan 1 is always a holiday) YTD still reports the year that just ended.
    """
    session = today
    while not _app.is_nyse_trading_day(session):
        session -= timedelta(days=1)
    return session.year


@_route("/api/sp500-performance")
def sp500_performance():
    """Return S&P 500 YTD and 1-day percent change from Yahoo Finance."""
    try:
        spy = _app._yf_ticker("^GSPC")
        today = _now()
        year_start = datetime(_ytd_year(today.date()), 1, 1)
        def history():
            # Reach back past the longest market closure so the prior year's
            # last close is present as the baseline.
            return spy.history(start=year_start - timedelta(days=10), end=today + timedelta(days=1))

        # HybridTicker only enters the gateway on its actual Yahoo fallback.
        hist = (history() if isinstance(spy, _app.market_data_provider.HybridTicker)
                else _app.yahoo_gateway.call(history, fail_fast=True))
        if hist.empty:
            return jsonify({"error": "No S&P 500 data available"}), 502

        # Yahoo can occasionally return rows whose Close is NaN. Treat those
        # as unavailable instead of returning HTTP 200 with JSON null values.
        closes = hist["Close"].dropna()
        closes = closes[closes.map(lambda value: math.isfinite(float(value)))]
        if closes.empty:
            return jsonify({"error": "No valid S&P 500 closing prices available"}), 502

        # YTD: compare latest valid close to last valid close of prior year
        first_of_year = closes.loc[closes.index >= str(year_start)]

        # Use the close before Jan 1 as the baseline
        prior = closes.loc[closes.index < str(year_start)]
        if not prior.empty:
            baseline = float(prior.iloc[-1])
        else:
            baseline = float(first_of_year.iloc[0])
        # Before the year's first session has a bar (that morning, pre-open),
        # the latest close is still the baseline, so YTD is exactly 0%.

        latest = float(closes.iloc[-1])
        ytd_pct = ((latest - baseline) / baseline) * 100

        # 1-day change
        if len(closes) >= 2:
            prev_close = float(closes.iloc[-2])
            day_pct = ((latest - prev_close) / prev_close) * 100
        else:
            day_pct = 0.0

        return jsonify({
            "price": round(latest, 2),
            "ytd_pct": round(ytd_pct, 2),
            "day_pct": round(day_pct, 2),
        })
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
