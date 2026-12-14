"""NAV Erosion screens

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import json

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator




@_route("/api/nav-erosion/data")
def nav_erosion_data():
    """One fund: the Dashboard's NAV assessment plus a dollar back-test."""
    sym = request.args.get("ticker", "").strip().upper()
    typed = request.args.get("benchmark", "").strip().upper()
    try:
        amount = float(request.args.get("amount", 0))
    except (TypeError, ValueError):
        amount = 0.0
    try:
        reinvest_pct = min(100.0, max(0.0, float(request.args.get("reinvest", 0))))
    except (TypeError, ValueError):
        reinvest_pct = 0.0
    if not sym:
        return jsonify(error="Please enter a ticker symbol.")
    if amount <= 0:
        return jsonify(error="Initial investment must be greater than zero.")
    try:
        start, end = _app._nav_screen_dates(request.args.get)
    except ValueError as exc:
        return jsonify(error=str(exc))

    try:
        import plotly.graph_objects as go
        import plotly.utils

        is_aggregate, profile_ids = _app.get_profile_filter()
        conn = _app.get_connection()
        try:
            info, saved, _cash = _app._nav_assessment_inputs(conn, is_aggregate, profile_ids, [sym])
        finally:
            conn.close()
        choices, used, notes = _app._nav_screen_reference_choices({sym: typed}, info, saved)
        payload = _app._run_nav_assessment(info, choices, 0, start_date=start.isoformat(), as_of=end)
        row = payload["results"][0]
        market = _app._nav_screen_market_history(sym, start, end)
        if not market:
            return jsonify(error=f"No data found for ticker {sym}. Check the symbol and date range.")
        rows, summary = _app._nav_screen_backtest(
            market, row, start, end, amount, reinvest_pct,
            lambda symbol, a, b: _app._nav_reference_history(symbol, a, b, "prices", start, end))
    except ValueError as exc:
        return jsonify(error=str(exc))
    except Exception:
        import traceback
        return jsonify(error=traceback.format_exc(limit=5))

    summary["benchmark_source"] = _app._nav_screen_reference_source(row, sym in used)
    reference = summary["benchmark"] or "Reference"
    fig = go.Figure()
    dates = [item["date"] for item in rows]
    fig.add_trace(go.Scatter(x=dates, y=[item["price"] for item in rows], name=f"{sym} Share Price",
                             line=dict(color="#7ecfff", width=2), yaxis="y1",
                             hovertemplate="<b>%{x}</b><br>Price: $%{y:.2f}<extra></extra>"))
    if any(item["benchmark_price"] is not None for item in rows):
        fig.add_trace(go.Scatter(x=dates, y=[item["benchmark_price"] for item in rows],
                                 name=f"{reference} price (normalized)",
                                 line=dict(color="#ffb74d", width=2, dash="dot"), yaxis="y1",
                                 hovertemplate=f"<b>%{{x}}</b><br>{reference} normalized: $%{{y:.2f}}<extra></extra>"))
    fig.add_trace(go.Scatter(x=dates, y=[item["portfolio_val"] for item in rows], name="Portfolio Value",
                             line=dict(color="#00e89a", width=2), yaxis="y2",
                             hovertemplate="<b>%{x}</b><br>Portfolio Value: $%{y:,.2f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=dates, y=[amount] * len(rows), name="Initial Investment",
                             line=dict(color="#888", width=1.5, dash="dash"), yaxis="y2",
                             hovertemplate="<b>%{x}</b><br>Break-Even: $%{y:,.2f}<extra></extra>"))
    fig.update_layout(
        title=f"{sym} vs {reference} — NAV Erosion Back-Test ({summary['actual_start']} → {summary['actual_end']})",
        template="plotly_dark", margin=dict(t=50, l=60, r=60, b=50), height=420,
        legend=dict(orientation="h", y=1.08, x=0),
        hoverlabel=dict(bgcolor="#111124", bordercolor="#3a3a5c", font=dict(color="#e0e0e0", size=13)),
        yaxis=dict(title="Share Price ($)", tickprefix="$", side="left"),
        yaxis2=dict(title="Portfolio Value ($)", tickprefix="$", overlaying="y", side="right", showgrid=False),
        hovermode="x unified",
    )
    return jsonify(fig_json=json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder), error=None,
                   warning=_app._nav_screen_notes(row, summary, start, notes.get(sym)),
                   rows=rows, summary=summary, assessment=row)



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
