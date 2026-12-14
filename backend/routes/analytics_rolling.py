"""Analytics: Rolling Metrics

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


# ── Analytics: Rolling Metrics ────────────────────────────────────────────────

@_route("/api/analytics/rolling-metrics", methods=["POST"])
def analytics_rolling_metrics():
    import yfinance as yf
    data = request.get_json() or {}
    req_tickers = [t.upper() for t in data.get("tickers", [])]
    period = data.get("period", "2y")
    window = int(data.get("window", 126))
    if not req_tickers:
        return jsonify({"dates": [], "sharpe": [], "sortino": []})

    try:
        close = _app._chunked_yf_download(req_tickers, period=period, auto_adjust=True, progress=False)
        if hasattr(close, "columns") and isinstance(close.columns, pd.MultiIndex):
            close = close["Close"]
        elif "Close" in close.columns:
            close = close[["Close"]]
            close.columns = req_tickers[:1]
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if close.empty:
        return jsonify({"dates": [], "sharpe": [], "sortino": []})

    returns = close.pct_change().dropna()
    sharpe_series = []
    sortino_series = []

    for t in req_tickers:
        if t not in returns.columns:
            continue
        r = returns[t].dropna()
        if len(r) < window + 10:
            continue

        sharpe_vals = []
        sortino_vals = []
        indices = range(window, len(r), max(1, (len(r) - window) // 200))
        for i in indices:
            w_ret = r.iloc[i - window:i]
            mean_ret = float(w_ret.mean()) * 252
            std_ret = float(w_ret.std()) * (252 ** 0.5)
            downside = w_ret[w_ret < 0]
            down_std = float(downside.std()) * (252 ** 0.5) if len(downside) > 1 else 0

            sharpe_vals.append(round(mean_ret / std_ret, 3) if std_ret > 0 else 0)
            sortino_vals.append(round(mean_ret / down_std, 3) if down_std > 0 else 0)

        dates_idx = [r.index[i] for i in indices]
        sharpe_series.append({"ticker": t, "values": sharpe_vals})
        sortino_series.append({"ticker": t, "values": sortino_vals})

    if sharpe_series:
        # Use first ticker's dates as reference
        t0 = req_tickers[0] if req_tickers[0] in returns.columns else list(returns.columns)[0]
        r0 = returns[t0].dropna()
        indices = range(window, len(r0), max(1, (len(r0) - window) // 200))
        dates = [r0.index[i].strftime("%Y-%m-%d") for i in indices]
    else:
        dates = []

    return jsonify({"dates": dates, "sharpe": sharpe_series, "sortino": sortino_series})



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
