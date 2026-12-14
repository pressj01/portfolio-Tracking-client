"""Technical Scanner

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


# ── Technical Scanner ─────────────────────────────────────────────────────────

@_route("/api/scanner/tickers", methods=["GET", "POST"])
def scanner_tickers_list():
    """GET: return saved scanner tickers.  POST: bulk-replace list."""
    conn = _app.get_connection()

    if request.method == "POST":
        data = request.get_json(force=True)
        rows = data.get("rows", [])
        conn.execute("DELETE FROM scanner_tickers")
        for i, r in enumerate(rows):
            ticker = str(r.get("ticker", "")).strip().upper()
            if not ticker:
                continue
            conn.execute(
                "INSERT OR IGNORE INTO scanner_tickers (ticker, sort_order) VALUES (?, ?)",
                (ticker, i),
            )
        conn.commit()
        conn.close()
        return jsonify(ok=True)

    # GET
    rows = conn.execute(
        "SELECT ticker, added_date FROM scanner_tickers ORDER BY sort_order, id"
    ).fetchall()
    conn.close()
    return jsonify(rows=[{"ticker": r["ticker"], "added_date": r["added_date"] or ""} for r in rows])


@_route("/api/scanner/scan")
def scanner_scan():
    """Run technical scan on saved tickers."""
    import yfinance as yf
    import warnings
    warnings.filterwarnings("ignore")

    timeframe = request.args.get("timeframe", "daily")
    period = request.args.get("period", "1y" if timeframe == "daily" else "5y")
    interval = "1d" if timeframe == "daily" else "1wk"
    sma_pct = float(request.args.get("sma_pct", 5)) / 100
    stoch_min = float(request.args.get("stoch_min", 19))
    stoch_max = float(request.args.get("stoch_max", 21))

    conn = _app.get_connection()
    ticker_rows = conn.execute("SELECT ticker FROM scanner_tickers ORDER BY sort_order, id").fetchall()
    conn.close()
    tickers = [r["ticker"] for r in ticker_rows]
    if not tickers:
        return jsonify(rows=[], error=None)

    try:
        df = _app._chunked_yf_download(tickers, period=period, interval=interval,
                         auto_adjust=True, progress=False)
    except Exception as e:
        return jsonify(rows=[], error=str(e))

    multi = isinstance(df.columns, pd.MultiIndex)
    results = []
    for t in tickers:
        try:
            if multi:
                close = df["Close"][t].dropna()
                high = df["High"][t].dropna()
                low = df["Low"][t].dropna()
            else:
                close = df["Close"].dropna()
                high = df["High"].dropna()
                low = df["Low"].dropna()

            if len(close) < 20:
                results.append({"ticker": t, "price": None, "sma_50": None,
                                "sma_175": None, "slow_k": None, "slow_d": None,
                                "buy_signal": False, "error": "Insufficient data"})
                continue

            price = float(close.iloc[-1])

            sma_50_raw = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else None
            sma_50_val = float(sma_50_raw) if sma_50_raw is not None and not pd.isna(sma_50_raw) else None

            sma_175_raw = close.rolling(175).mean().iloc[-1] if len(close) >= 175 else None
            sma_175_val = float(sma_175_raw) if sma_175_raw is not None and not pd.isna(sma_175_raw) else None

            slow_k, slow_d = _app._slow_stochastic(high, low, close)

            # Evaluate conditions (all must be computable for BUY)
            cond_sma_cross = sma_50_val is not None and sma_175_val is not None and sma_50_val >= sma_175_val
            cond_near_175 = sma_175_val is not None and abs(price - sma_175_val) / sma_175_val <= sma_pct
            cond_stoch = slow_k is not None and stoch_min <= slow_k <= stoch_max
            buy_signal = cond_sma_cross and cond_near_175 and cond_stoch

            results.append({
                "ticker": t,
                "price": round(price, 2),
                "sma_50": round(sma_50_val, 2) if sma_50_val is not None else None,
                "sma_175": round(sma_175_val, 2) if sma_175_val is not None else None,
                "slow_k": round(slow_k, 2) if slow_k is not None else None,
                "slow_d": round(slow_d, 2) if slow_d is not None else None,
                "buy_signal": buy_signal,
                "error": None,
            })
        except Exception:
            results.append({"ticker": t, "price": None, "sma_50": None,
                            "sma_175": None, "slow_k": None, "slow_d": None,
                            "buy_signal": False, "error": "Failed"})

    return jsonify(rows=results, error=None)


@_route("/api/scanner/chart/<ticker>")
def scanner_chart(ticker):
    """Return Plotly chart JSON for a single ticker with scanner indicators."""
    import yfinance as yf
    import warnings
    warnings.filterwarnings("ignore")
    from plotly.subplots import make_subplots
    import plotly.graph_objects as go
    import json, plotly

    timeframe = request.args.get("timeframe", "daily")
    period = request.args.get("period", "1y" if timeframe == "daily" else "5y")
    interval = "1d" if timeframe == "daily" else "1wk"

    # Fetch extra history to warm up the 175 SMA so it spans the full display range
    warmup_map = {"1mo": "1y", "3mo": "2y", "6mo": "2y", "1y": "2y",
                  "2y": "5y", "3y": "5y", "5y": "10y", "10y": "max", "max": "max"}
    fetch_period = warmup_map.get(period, "max")

    try:
        df = _app._chunked_yf_download(ticker, period=fetch_period, interval=interval,
                         auto_adjust=True, progress=False)
    except Exception as e:
        return jsonify(error=str(e)), 502

    if df.empty or len(df) < 50:
        return jsonify(error="Insufficient data for " + ticker), 400

    # Flatten MultiIndex columns if present
    if hasattr(df.columns, "levels"):
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]

    # Compute indicators on full dataset (including warmup)
    close_full = df["Close"]
    high_full = df["High"]
    low_full = df["Low"]

    sma_50_full = close_full.rolling(50).mean()
    sma_175_full = close_full.rolling(175).mean()

    k_period, k_smooth, d_period = 14, 3, 3
    lowest_low = low_full.rolling(k_period).min()
    highest_high = high_full.rolling(k_period).max()
    denom = highest_high - lowest_low
    denom = denom.replace(0, float("nan"))
    raw_k = (close_full - lowest_low) / denom * 100
    slow_k_full = raw_k.rolling(k_smooth).mean()
    slow_d_full = slow_k_full.rolling(d_period).mean()

    # Trim to display period — find the cutoff date
    from dateutil.relativedelta import relativedelta
    import re
    display_start = None
    if period != "max":
        m = re.match(r"(\d+)(mo|y)", period)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            if unit == "y":
                display_start = df.index[-1] - relativedelta(years=n)
            else:
                display_start = df.index[-1] - relativedelta(months=n)

    if display_start is not None:
        mask = df.index >= display_start
        df = df[mask]
        sma_50_full = sma_50_full[mask]
        sma_175_full = sma_175_full[mask]
        slow_k_full = slow_k_full[mask]
        slow_d_full = slow_d_full[mask]

    dates = list(df.index)
    close = df["Close"].tolist()
    high = df["High"].tolist()
    low = df["Low"].tolist()
    op = df["Open"].tolist()
    sma_50_list = sma_50_full.tolist()
    sma_175_list = sma_175_full.tolist()
    slow_k_list = slow_k_full.tolist()
    slow_d_list = slow_d_full.tolist()

    tf_label = "Daily" if timeframe == "daily" else "Weekly"
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                        row_heights=[0.7, 0.3], vertical_spacing=0.04,
                        subplot_titles=[f"{ticker} ({tf_label} {period})", "Slow Stochastic (14,3)"])

    fig.add_trace(go.Candlestick(x=dates, open=op, high=high, low=low, close=close,
                                  name="Price", increasing_line_color="#4dff91",
                                  decreasing_line_color="#ff6b6b"), row=1, col=1)
    fig.add_trace(go.Scatter(x=dates, y=sma_50_list, mode="lines",
                              name="50 SMA", line=dict(color="#7ecfff", width=1.5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dates, y=sma_175_list, mode="lines",
                              name="175 SMA", line=dict(color="#ff9800", width=1.5)), row=1, col=1)

    fig.add_trace(go.Scatter(x=dates, y=slow_k_list, mode="lines",
                              name="%K", line=dict(color="#7ecfff", width=1.2)), row=2, col=1)
    fig.add_trace(go.Scatter(x=dates, y=slow_d_list, mode="lines",
                              name="%D", line=dict(color="#ff9800", width=1.2)), row=2, col=1)

    # Overbought/oversold reference lines
    fig.add_hline(y=80, line_dash="dot", line_color="#8899aa", line_width=0.8, row=2, col=1)
    fig.add_hline(y=20, line_dash="dot", line_color="#8899aa", line_width=0.8, row=2, col=1)

    fig.update_layout(
        paper_bgcolor="#0e1117", plot_bgcolor="#0e1117",
        font=dict(color="#e0e8f5", size=12),
        xaxis_rangeslider_visible=False,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    font=dict(size=10)),
        margin=dict(l=50, r=20, t=50, b=30),
        height=560,
    )
    for ax in ["xaxis", "xaxis2", "yaxis", "yaxis2"]:
        fig.update_layout(**{ax: dict(gridcolor="#1a2233", zerolinecolor="#1a2233")})

    fig_json = json.loads(json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder))

    return jsonify(fig_data=fig_json["data"], fig_layout=fig_json["layout"], error=None)


@_route("/api/general-scanner/chart/<ticker>")
def general_scanner_chart(ticker):
    """Return Plotly chart JSON with SMA 20/50/200, MACD, RSI, and Slow Stochastic."""
    import yfinance as yf
    import warnings
    warnings.filterwarnings("ignore")
    from plotly.subplots import make_subplots
    import plotly.graph_objects as go
    import json, plotly
    import numpy as np

    period = request.args.get("period", "1y")

    # Extra history for SMA warm-up
    warmup_map = {"1mo": "1y", "3mo": "2y", "6mo": "2y", "1y": "2y",
                  "2y": "5y", "3y": "5y", "5y": "10y", "10y": "max", "max": "max"}
    fetch_period = warmup_map.get(period, "max")

    try:
        df = _app._chunked_yf_download(ticker, period=fetch_period, interval="1d",
                         auto_adjust=True, progress=False)
    except Exception as e:
        return jsonify(error=str(e)), 502

    if df.empty or len(df) < 30:
        return jsonify(error="Insufficient data for " + ticker), 400

    if hasattr(df.columns, "levels"):
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]

    close_full = df["Close"]
    high_full = df["High"]
    low_full = df["Low"]

    # SMAs
    sma_20_full = close_full.rolling(20).mean()
    sma_50_full = close_full.rolling(50).mean()
    sma_200_full = close_full.rolling(200).mean()

    # MACD (12, 26, 9)
    ema_12 = close_full.ewm(span=12, adjust=False).mean()
    ema_26 = close_full.ewm(span=26, adjust=False).mean()
    macd_line = ema_12 - ema_26
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_signal

    # RSI (14)
    delta = close_full.diff()
    gain = delta.where(delta > 0, 0.0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi_full = 100 - (100 / (1 + rs))

    # Slow Stochastic (14, 3, 3)
    lowest_low = low_full.rolling(14).min()
    highest_high = high_full.rolling(14).max()
    denom = (highest_high - lowest_low).replace(0, float("nan"))
    raw_k = (close_full - lowest_low) / denom * 100
    slow_k_full = raw_k.rolling(3).mean()
    slow_d_full = slow_k_full.rolling(3).mean()

    # Trim to display period
    from dateutil.relativedelta import relativedelta
    import re
    display_start = None
    if period != "max":
        m = re.match(r"(\d+)(mo|y)", period)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            if unit == "y":
                display_start = df.index[-1] - relativedelta(years=n)
            else:
                display_start = df.index[-1] - relativedelta(months=n)

    if display_start is not None:
        mask = df.index >= display_start
        df = df[mask]
        sma_20_full = sma_20_full[mask]
        sma_50_full = sma_50_full[mask]
        sma_200_full = sma_200_full[mask]
        macd_line = macd_line[mask]
        macd_signal = macd_signal[mask]
        macd_hist = macd_hist[mask]
        rsi_full = rsi_full[mask]
        slow_k_full = slow_k_full[mask]
        slow_d_full = slow_d_full[mask]

    dates = list(df.index)

    fig = make_subplots(
        rows=4, cols=1, shared_xaxes=True,
        row_heights=[0.45, 0.18, 0.18, 0.19], vertical_spacing=0.03,
        subplot_titles=[f"{ticker} (Daily {period})", "MACD (12,26,9)",
                        "RSI (14)", "Slow Stochastic (14,3,3)"],
    )

    # Row 1: Candlestick + SMAs
    fig.add_trace(go.Candlestick(
        x=dates, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"],
        name="Price", increasing_line_color="#4dff91", decreasing_line_color="#ff6b6b",
    ), row=1, col=1)
    fig.add_trace(go.Scatter(x=dates, y=sma_20_full, mode="lines",
        name="SMA 20", line=dict(color="#ffeb3b", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dates, y=sma_50_full, mode="lines",
        name="SMA 50", line=dict(color="#7ecfff", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dates, y=sma_200_full, mode="lines",
        name="SMA 200", line=dict(color="#ff9800", width=1.5)), row=1, col=1)

    # Row 2: MACD
    hist_colors = ["#4dff91" if v >= 0 else "#ff6b6b" for v in macd_hist.fillna(0)]
    fig.add_trace(go.Bar(x=dates, y=macd_hist, name="Histogram",
        marker_color=hist_colors, showlegend=False), row=2, col=1)
    fig.add_trace(go.Scatter(x=dates, y=macd_line, mode="lines",
        name="MACD", line=dict(color="#7ecfff", width=1.2)), row=2, col=1)
    fig.add_trace(go.Scatter(x=dates, y=macd_signal, mode="lines",
        name="Signal", line=dict(color="#ff9800", width=1.2)), row=2, col=1)
    fig.add_hline(y=0, line_dash="dot", line_color="#555", line_width=0.6, row=2, col=1)

    # Row 3: RSI
    fig.add_trace(go.Scatter(x=dates, y=rsi_full, mode="lines",
        name="RSI 14", line=dict(color="#b388ff", width=1.2)), row=3, col=1)
    fig.add_hline(y=70, line_dash="dot", line_color="#ff6b6b", line_width=0.7, row=3, col=1)
    fig.add_hline(y=30, line_dash="dot", line_color="#4dff91", line_width=0.7, row=3, col=1)
    fig.add_hline(y=50, line_dash="dot", line_color="#555", line_width=0.5, row=3, col=1)

    # Row 4: Slow Stochastic
    fig.add_trace(go.Scatter(x=dates, y=slow_k_full, mode="lines",
        name="%K", line=dict(color="#7ecfff", width=1.2)), row=4, col=1)
    fig.add_trace(go.Scatter(x=dates, y=slow_d_full, mode="lines",
        name="%D", line=dict(color="#ff9800", width=1.2)), row=4, col=1)
    fig.add_hline(y=80, line_dash="dot", line_color="#ff6b6b", line_width=0.7, row=4, col=1)
    fig.add_hline(y=20, line_dash="dot", line_color="#4dff91", line_width=0.7, row=4, col=1)

    fig.update_layout(
        paper_bgcolor="#0e1117", plot_bgcolor="#0e1117",
        font=dict(color="#e0e8f5", size=11),
        xaxis_rangeslider_visible=False,
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    font=dict(size=10)),
        margin=dict(l=50, r=20, t=50, b=30),
        height=780,
    )
    for ax in ["xaxis", "xaxis2", "xaxis3", "xaxis4",
               "yaxis", "yaxis2", "yaxis3", "yaxis4"]:
        fig.update_layout(**{ax: dict(gridcolor="#1a2233", zerolinecolor="#1a2233")})

    fig_json = json.loads(json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder))
    return jsonify(fig_data=fig_json["data"], fig_layout=fig_json["layout"], error=None)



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
