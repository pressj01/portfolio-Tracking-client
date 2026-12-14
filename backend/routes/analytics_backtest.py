"""Analytics: Backtest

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


# ── Analytics: Backtest ───────────────────────────────────────────────────────

@_route("/api/analytics/backtest", methods=["POST"])
def analytics_backtest():
    import yfinance as yf
    data = request.get_json() or {}
    req_tickers = [t.upper() for t in data.get("tickers", [])]
    period = data.get("period", "1y")
    benchmark = str(data.get("benchmark", "") or "").strip().upper()
    if not req_tickers:
        return jsonify({"dates": [], "series": []})

    # Download the benchmark alongside the tickers so its line shares the window.
    dl_tickers = list(dict.fromkeys(req_tickers + ([benchmark] if benchmark else [])))
    try:
        close = _app._chunked_yf_download(dl_tickers, period=period, auto_adjust=True, progress=False)
        if hasattr(close, "columns") and isinstance(close.columns, pd.MultiIndex):
            close = close["Close"]
        elif "Close" in close.columns:
            close = close[["Close"]]
            close.columns = dl_tickers[:1]
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if close.empty:
        return jsonify({"dates": [], "series": []})

    valid_tickers = [t for t in req_tickers if t in close.columns and close[t].dropna().size >= 2]
    bench_valid = bool(benchmark) and benchmark in close.columns and close[benchmark].dropna().size >= 2
    if not valid_tickers and not bench_valid:
        return jsonify({"dates": [], "series": []})

    align_cols = valid_tickers + ([benchmark] if bench_valid and benchmark not in valid_tickers else [])
    aligned = close[align_cols].dropna(how="all").ffill()

    # For "Max", clip to the common window so every series starts on the same date
    # (the latest inception among the holdings/benchmark — i.e. the shortest-history
    # fund). This keeps the growth-of-$10k comparison apples-to-apples instead of
    # letting a long-history benchmark dwarf a recently-launched fund.
    if period == "max" and len(align_cols) > 1:
        starts = [aligned[c].first_valid_index() for c in align_cols]
        starts = [s for s in starts if s is not None]
        if starts:
            common_start = max(starts)
            aligned = aligned.loc[aligned.index >= common_start]

    step = max(1, len(aligned) // 200)
    sampled = aligned.iloc[::step]
    dates = [d.strftime("%Y-%m-%d") for d in sampled.index]

    def _normalize_series(col):
        first_valid = col.first_valid_index()
        if first_valid is None:
            return None
        base = col.loc[first_valid]
        normalized = (col / base) * 10000
        return [round(float(v), 2) if pd.notna(v) else None for v in normalized.values]

    series = []
    for t in valid_tickers:
        vals = _normalize_series(sampled[t])
        if vals is not None:
            series.append({"ticker": t, "values": vals})

    if bench_valid:
        vals = _normalize_series(sampled[benchmark])
        if vals is not None:
            series.append({"ticker": benchmark, "values": vals, "is_benchmark": True})

    return jsonify({"dates": dates, "series": series})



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
