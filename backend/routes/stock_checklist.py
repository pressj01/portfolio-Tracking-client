"""Stock Buying Checklist

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd
import re

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Stock Buying Checklist: extra indicators + metric builder ────────────────

def _awesome_oscillator(high, low, fast=5, slow=34):
    """Bill Williams Awesome Oscillator: SMA(fast) - SMA(slow) of median price.

    Returns (value, signal). Bullish above zero and rising, bearish below and
    falling, otherwise neutral.
    """
    if high is None or low is None or len(high) < slow + 1:
        return None, "NEUTRAL"
    median = (high + low) / 2
    ao = median.rolling(fast).mean() - median.rolling(slow).mean()
    if len(ao) < 2 or pd.isna(ao.iloc[-1]) or pd.isna(ao.iloc[-2]):
        return None, "NEUTRAL"
    last = float(ao.iloc[-1])
    prev = float(ao.iloc[-2])
    eps = 1e-9  # tolerate float noise so a flat-but-positive AO still reads bullish
    if last > 0 and last >= prev - eps:
        sig = "BUY"
    elif last < 0 and last <= prev + eps:
        sig = "SELL"
    else:
        sig = "NEUTRAL"
    return round(last, 4), sig


def _obv_volume_signal(close, volume, lookback=20):
    """On-Balance Volume trend + latest volume vs its recent average.

    Returns {obv_trend_pct, volume_vs_avg, signal}. Rising OBV (accumulation)
    confirms buying interest; falling OBV (distribution) confirms selling.
    """
    import numpy as np

    result = {"obv_trend_pct": None, "volume_vs_avg": None, "signal": "NEUTRAL"}
    if close is None or volume is None or len(close) < lookback + 1:
        return result
    volume = volume.fillna(0)
    direction = np.sign(close.diff().fillna(0))
    obv = (direction * volume).cumsum()
    window = obv.iloc[-lookback:]
    start = float(window.iloc[0])
    end = float(window.iloc[-1])
    if start != 0:
        result["obv_trend_pct"] = round((end - start) / abs(start) * 100, 2)
    avg_vol = float(volume.iloc[-lookback:].mean())
    if avg_vol > 0:
        result["volume_vs_avg"] = round(float(volume.iloc[-1]) / avg_vol, 2)
    delta = end - start
    if delta > 0:
        result["signal"] = "BUY"
    elif delta < 0:
        result["signal"] = "SELL"
    return result


def _macd_values(close):
    """Return {macd, signal_line, histogram, state} for the standard 12/26/9 MACD."""
    result = {"macd": None, "signal_line": None, "histogram": None, "state": "NEUTRAL"}
    if close is None or len(close) < 35:
        return result
    macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    sig_line = macd_line.ewm(span=9, adjust=False).mean()
    m, s = macd_line.iloc[-1], sig_line.iloc[-1]
    if pd.isna(m) or pd.isna(s):
        return result
    m, s = float(m), float(s)
    result.update({
        "macd": round(m, 4),
        "signal_line": round(s, 4),
        "histogram": round(m - s, 4),
        "state": "BUY" if m > s else "SELL",
    })
    return result


def _stochastic_state(slow_k, slow_d):
    """Classify a slow stochastic reading: oversold (<20) buy, overbought (>80) sell."""
    if slow_k is None or slow_d is None:
        return "NEUTRAL"
    if slow_k < 20 and slow_d < 20:
        return "BUY"
    if slow_k > 80 and slow_d > 80:
        return "SELL"
    return "NEUTRAL"


def _stock_earnings_facts(tk):
    """Best-effort next-earnings date and recent surprise history (optional)."""
    facts = {
        "next_earnings_date": None,
        "days_to_earnings": None,
        "last_surprise_pct": None,
        "recent_beats": None,
        "recent_reports": None,
    }
    try:
        ed = None
        getter = getattr(tk, "get_earnings_dates", None)
        if callable(getter):
            ed = getter(limit=12)
        else:
            ed = getattr(tk, "earnings_dates", None)
        if ed is None or ed.empty:
            return facts
        now = pd.Timestamp.now(tz=ed.index.tz)
        future = ed[ed.index >= now]
        if not future.empty:
            nd = future.index.min()
            facts["next_earnings_date"] = nd.strftime("%Y-%m-%d")
            facts["days_to_earnings"] = int((nd - now).days)
        past = ed[ed.index < now]
        col = next((c for c in ed.columns if "surprise" in str(c).lower()), None)
        if col and not past.empty:
            sp = past[col].dropna()
            if not sp.empty:
                raw = float(sp.iloc[0])
                facts["last_surprise_pct"] = round(raw * 100, 2) if abs(raw) <= 1 else round(raw, 2)
                facts["recent_reports"] = int(len(sp))
                facts["recent_beats"] = int((sp > 0).sum())
    except Exception:
        pass
    return facts


def _checklist_frac_pct(value):
    """Convert a yfinance ratio that is always stored as a fraction (margins,
    ROE/ROA, growth rates, payout ratio) into a percentage. Unlike
    ``_research_pct`` this always multiplies by 100, so values above 1.0
    (e.g. an ROE of 1.41 = 141%) are handled correctly.
    """
    value = _app._research_clean_value(value)
    if value is None:
        return None
    try:
        return round(float(value) * 100, 2)
    except (TypeError, ValueError):
        return None


def _build_stock_checklist(symbol, skip_if_fund=False):
    """Fetch fundamentals + technicals for one ticker for the buying checklist.

    Returns (metrics_dict, error). Scoring/grading happens client-side so the
    sector-relative thresholds stay user-editable; this only supplies raw
    fundamentals and standard technical indicator values/signals.
    """
    import yfinance as yf

    symbol = (symbol or "").strip().upper()
    if not symbol:
        return None, "ticker is required"
    lookup = _app._yahoo_symbol_for_ticker(symbol)
    try:
        tk = _app._yf_ticker(lookup)
        info = tk.info or {}
        info_symbol = (info.get("symbol") or "").upper()
        if info_symbol and info_symbol != lookup:
            lookup = info_symbol
            tk = _app._yf_ticker(lookup)
            info = tk.info or {}
    except Exception as exc:
        return None, f"Could not load {symbol}: {exc}"

    name = _app._research_info_value(info, "longName", "shortName", "displayName")
    quote_type = (_app._research_info_value(info, "quoteType") or "").upper()
    if not name:
        return None, f"Ticker {symbol} not found in Yahoo Finance."

    fund_kind = _app._stock_checklist_fund_kind(quote_type, info, name)
    # The checklist grades individual stocks. When asked to skip funds (batch
    # scan), short-circuit before the expensive history fetch and let the caller
    # report it as skipped instead of scoring it on stock criteria.
    if skip_if_fund and fund_kind:
        return {
            "ticker": lookup, "requested_ticker": symbol, "name": name,
            "quote_type": quote_type, "sector": _app._research_info_value(info, "sector"),
            "is_fund": True, "fund_kind": fund_kind, "skipped": True,
        }, None

    enterprise_value = _app._research_clean_value(_app._research_info_value(info, "enterpriseValue"))
    ebitda = _app._research_clean_value(_app._research_info_value(info, "ebitda"))
    ev_to_ebitda = None
    if enterprise_value is not None and ebitda not in (None, 0):
        try:
            ev_to_ebitda = round(float(enterprise_value) / float(ebitda), 2)
        except (TypeError, ZeroDivisionError, ValueError):
            ev_to_ebitda = None

    fundamentals = {
        "trailing_pe": _app._research_clean_value(_app._research_info_value(info, "trailingPE")),
        "forward_pe": _app._research_clean_value(_app._research_info_value(info, "forwardPE")),
        "peg_ratio": _app._research_clean_value(_app._research_info_value(info, "pegRatio", "trailingPegRatio")),
        "price_to_book": _app._research_clean_value(_app._research_info_value(info, "priceToBook")),
        "price_to_sales_ttm": _app._research_clean_value(_app._research_info_value(info, "priceToSalesTrailing12Months")),
        "ev_to_ebitda": ev_to_ebitda,
        "profit_margin_pct": _checklist_frac_pct(_app._research_info_value(info, "profitMargins")),
        "operating_margin_pct": _checklist_frac_pct(_app._research_info_value(info, "operatingMargins")),
        "gross_margin_pct": _checklist_frac_pct(_app._research_info_value(info, "grossMargins")),
        "roe_pct": _checklist_frac_pct(_app._research_info_value(info, "returnOnEquity")),
        "roa_pct": _checklist_frac_pct(_app._research_info_value(info, "returnOnAssets")),
        "revenue_growth_pct": _checklist_frac_pct(_app._research_info_value(info, "revenueGrowth")),
        "earnings_growth_pct": _checklist_frac_pct(_app._research_info_value(info, "earningsGrowth")),
        "earnings_q_growth_pct": _checklist_frac_pct(_app._research_info_value(info, "earningsQuarterlyGrowth")),
        "eps": _app._research_clean_value(_app._research_info_value(info, "trailingEps")),
        "forward_eps": _app._research_clean_value(_app._research_info_value(info, "forwardEps")),
        "debt_to_equity": _app._research_clean_value(_app._research_info_value(info, "debtToEquity")),
        "current_ratio": _app._research_clean_value(_app._research_info_value(info, "currentRatio")),
        "quick_ratio": _app._research_clean_value(_app._research_info_value(info, "quickRatio")),
        "free_cash_flow": _app._research_money(_app._research_info_value(info, "freeCashflow")),
        "total_cash": _app._research_money(_app._research_info_value(info, "totalCash")),
        "total_debt": _app._research_money(_app._research_info_value(info, "totalDebt")),
        # yfinance reports dividendYield already as a percent (e.g. 2.68 = 2.68%),
        # so it is used as-is; payoutRatio is a fraction and is scaled to a percent.
        "dividend_yield_pct": _app._research_money(_app._research_info_value(info, "dividendYield", "trailingAnnualDividendYield")),
        "payout_ratio_pct": _checklist_frac_pct(_app._research_info_value(info, "payoutRatio")),
        "beta": _app._research_clean_value(_app._research_info_value(info, "beta")),
    }

    price = _app._research_money(_app._research_info_value(info, "regularMarketPrice", "currentPrice", "previousClose"))
    week_low = _app._research_money(_app._research_info_value(info, "fiftyTwoWeekLow"))
    week_high = _app._research_money(_app._research_info_value(info, "fiftyTwoWeekHigh"))
    range_position_pct = None
    if price is not None and week_low is not None and week_high is not None and week_high > week_low:
        range_position_pct = round((price - week_low) / (week_high - week_low) * 100, 1)

    # ── Technicals from 1y daily history ─────────────────────────────────────
    technicals = {
        "price": price,
        "sma50": None, "sma200": None,
        "pct_vs_sma50": None, "pct_vs_sma200": None,
        "trend_state": "NEUTRAL", "golden_cross": None,
        "rsi14": None, "rsi_state": "NEUTRAL",
        "macd": None, "macd_signal_line": None, "macd_histogram": None, "macd_state": "NEUTRAL",
        "stoch_k": None, "stoch_d": None, "stoch_state": "NEUTRAL",
        "awesome_oscillator": None, "ao_state": "NEUTRAL",
        "obv_trend_pct": None, "volume_vs_avg": None, "volume_state": "NEUTRAL",
        "fifty_two_week_low": week_low,
        "fifty_two_week_high": week_high,
        "range_position_pct": range_position_pct,
    }
    try:
        hist = tk.history(period="1y", auto_adjust=False)
    except Exception:
        hist = None
    if hist is not None and not hist.empty and "Close" in hist.columns:
        close = hist["Close"].dropna()
        high = hist["High"].dropna() if "High" in hist.columns else None
        low = hist["Low"].dropna() if "Low" in hist.columns else None
        volume = hist["Volume"] if "Volume" in hist.columns else None
        if len(close) >= 2:
            sma50_sig, sma50_val, sma50_pct = _app._bss_sma(close, 50)
            sma200_sig, sma200_val, sma200_pct = _app._bss_sma(close, 200)
            technicals["sma50"] = round(sma50_val, 4) if sma50_val is not None else None
            technicals["sma200"] = round(sma200_val, 4) if sma200_val is not None else None
            technicals["pct_vs_sma50"] = round(sma50_pct, 2) if sma50_pct is not None else None
            technicals["pct_vs_sma200"] = round(sma200_pct, 2) if sma200_pct is not None else None
            technicals["trend_state"] = sma200_sig if sma200_val is not None else sma50_sig
            if sma50_val is not None and sma200_val is not None:
                technicals["golden_cross"] = bool(sma50_val > sma200_val)

            rsi_sig, rsi_val = _app._bss_rsi(close)
            technicals["rsi14"] = round(rsi_val, 2) if rsi_val is not None else None
            technicals["rsi_state"] = rsi_sig

            macd = _macd_values(close)
            technicals["macd"] = macd["macd"]
            technicals["macd_signal_line"] = macd["signal_line"]
            technicals["macd_histogram"] = macd["histogram"]
            technicals["macd_state"] = macd["state"]

            if high is not None and low is not None:
                k_val, d_val = _app._slow_stochastic(high, low, close)
                technicals["stoch_k"] = round(k_val, 2) if k_val is not None else None
                technicals["stoch_d"] = round(d_val, 2) if d_val is not None else None
                technicals["stoch_state"] = _stochastic_state(k_val, d_val)

                ao_val, ao_sig = _awesome_oscillator(high, low)
                technicals["awesome_oscillator"] = ao_val
                technicals["ao_state"] = ao_sig

            vol = _obv_volume_signal(close, volume)
            technicals["obv_trend_pct"] = vol["obv_trend_pct"]
            technicals["volume_vs_avg"] = vol["volume_vs_avg"]
            technicals["volume_state"] = vol["signal"]
            if technicals["price"] is None:
                technicals["price"] = round(float(close.iloc[-1]), 4)

    metrics = {
        "ticker": lookup,
        "requested_ticker": symbol,
        "name": name,
        "quote_type": quote_type,
        "sector": _app._research_info_value(info, "sector"),
        "industry": _app._research_info_value(info, "industry"),
        "price": technicals["price"],
        "market_cap": _app._research_money(_app._research_info_value(info, "marketCap")),
        "is_fund": fund_kind is not None,
        "fund_kind": fund_kind,
        "fundamentals": fundamentals,
        "technicals": technicals,
        "earnings": _stock_earnings_facts(tk),
        "data_source": "Yahoo Finance",
    }
    return metrics, None


@_route("/api/stock-evaluate/<ticker>")
def stock_evaluate(ticker):
    """Fundamental + technical metrics for a single ticker (Stock Buying Checklist)."""
    metrics, error = _build_stock_checklist(ticker)
    if error:
        status = 404 if "not found" in error.lower() else 502
        return jsonify({"error": error}), status
    return jsonify(metrics)


def _val_stmt_value(df, *labels):
    """Best-effort single-cell (most recent period) lookup from a yfinance
    financial-statement DataFrame, tolerant of label/version differences."""
    try:
        if df is None or getattr(df, "empty", True):
            return None
        for label in labels:
            if label in df.index:
                return _app._research_money(df.loc[label, df.columns[0]])
    except Exception:
        pass
    return None


def _val_fcf_cagr(cashflow):
    """Compound annual growth of free cash flow across the statement's columns,
    used only as a last-resort DCF growth default. Returns a fraction or None."""
    try:
        if cashflow is None or cashflow.empty:
            return None
        op_label = next((l for l in ("Operating Cash Flow", "Total Cash From Operating Activities")
                         if l in cashflow.index), None)
        capex_label = next((l for l in ("Capital Expenditure", "Capital Expenditures")
                            if l in cashflow.index), None)
        if not op_label:
            return None
        op = cashflow.loc[op_label].dropna()
        capex = cashflow.loc[capex_label].dropna() if capex_label else None
        fcf = []
        for col in cashflow.columns:
            o = _app._research_clean_value(op.get(col)) if col in op.index else None
            if o is None:
                continue
            c = _app._research_clean_value(capex.get(col)) if (capex is not None and col in capex.index) else 0.0
            fcf.append(float(o) + float(c or 0.0))  # capex is reported negative
        # Columns are most-recent-first; reverse to oldest→newest for the CAGR.
        fcf = list(reversed(fcf))
        if len(fcf) < 2 or fcf[0] <= 0 or fcf[-1] <= 0:
            return None
        n = len(fcf) - 1
        return (fcf[-1] / fcf[0]) ** (1 / n) - 1
    except Exception:
        return None


def _fv_call(fn, default=None):
    """One Yahoo request for the fair value block. Its parts are optional, so a
    failure (or Yahoo's rate-limit cooldown) leaves that part out."""
    try:
        return _app.yahoo_gateway.call(fn, fail_fast=True)
    except Exception:
        return default


_risk_free_cache = {"value": None, "at": 0.0}


def _fv_risk_free():
    """10-year Treasury yield as a fraction, from ^TNX, cached for six hours."""
    import time
    cache = _risk_free_cache
    if cache["value"] is None or time.time() - cache["at"] > 6 * 3600:
        hist = _fv_call(lambda: _app._yf_ticker("^TNX").history(period="5d"))
        try:
            value = float(hist["Close"].dropna().iloc[-1]) / 100
            if 0 < value < 0.2:
                cache.update(value=value, at=time.time())
        except Exception:
            pass
    return cache["value"]


def _fv_average_fcf(cashflow):
    """Average free cash flow across the cash-flow statement's years."""
    try:
        if "Free Cash Flow" in cashflow.index:
            values = [float(v) for v in cashflow.loc["Free Cash Flow"].dropna()]
        else:
            ocf = cashflow.loc["Operating Cash Flow"]
            capex = cashflow.loc["Capital Expenditure"] if "Capital Expenditure" in cashflow.index else 0
            values = [float(v) for v in (ocf + capex).dropna()]
        return sum(values) / len(values) if len(values) >= 2 else None
    except Exception:
        return None


def _fv_inputs(tk, info, symbol, price, sector, industry, beta, dividend_rate, cashflow):
    """Gather fair_value.build's inputs, except ``dcf`` and ``fallback``, which
    the caller adds once its own DCF has run. Every part is optional."""
    import datetime as _dt
    import math as _math

    def num(value):
        value = _app._research_clean_value(value)
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return value if _math.isfinite(value) else None

    estimates, source = {}, None
    table = _fv_call(lambda: tk.earnings_estimate)
    try:
        for period, prefix in (("0y", "fy0"), ("+1y", "fy1")):
            if table is not None and period in table.index:
                row = table.loc[period]
                estimates.update({prefix: num(row.get("avg")), f"{prefix}_low": num(row.get("low")),
                                  f"{prefix}_high": num(row.get("high"))})
                estimates["analysts"] = int(num(row.get("numberOfAnalysts")) or 0) or estimates.get("analysts")
        source = "Yahoo" if estimates.get("fy0") or estimates.get("fy1") else None
    except Exception:
        estimates = {}
    revenue = _fv_call(lambda: tk.revenue_estimate)
    try:
        for period, key in (("0y", "rev0"), ("+1y", "rev1")):
            if revenue is not None and period in revenue.index:
                estimates[key] = num(revenue.loc[period].get("avg"))
    except Exception:
        pass
    if not source:
        try:
            import alpha_vantage
            rows = alpha_vantage.annual_estimates(symbol)
            if rows:
                estimates = {"fy0": rows[0]["eps"], "fy1": rows[1]["eps"] if len(rows) > 1 else None,
                             "analysts": int(rows[0].get("analysts") or 0) or None}
                source = "Alpha Vantage"
        except Exception:
            pass
    fye = None
    for key, shift in (("nextFiscalYearEnd", 0), ("lastFiscalYearEnd", 365)):
        stamp = num(info.get(key))
        if stamp:
            fye = (_dt.datetime.fromtimestamp(stamp, _dt.timezone.utc) + _dt.timedelta(days=shift)).date()
            while fye < _dt.date.today() - _dt.timedelta(days=1):
                fye += _dt.timedelta(days=365)
            break
    estimates.update(fiscal_year_end=fye, source=source)

    trend = {}
    eps_trend = _fv_call(lambda: tk.eps_trend)
    try:
        row = eps_trend.loc["+1y"]
        trend = {"current": num(row.get("current")), "ago_90d": num(row.get("90daysAgo"))}
    except Exception:
        pass

    quarter_estimates, reported = [], []
    dates = _fv_call(lambda: tk.get_earnings_dates(limit=100))
    try:
        for stamp, row in dates.iterrows():
            day = stamp.date()
            if num(row.get("EPS Estimate")) is not None:
                quarter_estimates.append((day, num(row.get("EPS Estimate"))))
            if num(row.get("Reported EPS")) is not None and day <= _dt.date.today():
                reported.append((day, num(row.get("Reported EPS"))))
    except Exception:
        pass

    daily, month_ends, history, change_3m = [], [], [], None
    hist = _fv_call(lambda: tk.history(period="max", auto_adjust=False))
    try:
        close = hist["Close"].dropna()
        close = close[close > 0]
        close.index = close.index.tz_localize(None) if close.index.tz is not None else close.index
        daily = [float(v) for v in close.values]
        month_ends = [(d.date(), float(v)) for d, v in close.resample("ME").last().dropna().items()]
        recent = close[close.index >= close.index[-1] - _dt.timedelta(days=730)]
        history = [{"date": d.date().isoformat(), "close": round(float(v), 2)}
                   for d, v in recent.resample("W-FRI").last().dropna().items()]
        if len(close) > 64:
            change_3m = float(close.iloc[-1]) / float(close.iloc[-64]) - 1
    except Exception:
        pass

    wall = None
    targets = _fv_call(lambda: tk.analyst_price_targets)
    try:
        if targets and num(targets.get("mean")):
            wall = {"mean": num(targets.get("mean")), "low": num(targets.get("low")),
                    "high": num(targets.get("high")), "analysts": int(num(info.get("numberOfAnalystOpinions")) or 0) or None}
    except Exception:
        wall = None

    return {
        "price": price, "sector": sector, "industry": industry, "beta": beta, "dividend": dividend_rate,
        "risk_free": _fv_risk_free(), "estimates": estimates, "estimate_trend": trend,
        "quarter_estimates": quarter_estimates, "reported_quarters": reported, "month_ends": month_ends,
        "daily_closes": daily, "price_change_3m": change_3m, "wall_street": wall,
        "dcf": {},
    }, history


def _fv_save_snapshot(symbol, fair):
    """One row per stock per day, so the targets can be scored a year later.
    Only the default assumptions are saved, never a user's what-if."""
    import datetime as _dt
    import json as _json

    target, intrinsic = fair.get("target") or {}, fair.get("intrinsic") or {}
    cone = fair.get("cone") or {}
    end = (cone.get("points") or [{}])[-1]
    conn = _app.get_connection()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO valuation_snapshots
               (ticker, observed_on, price, target, target_low, target_high, intrinsic, intrinsic_low,
                intrinsic_high, buy_below, cone_p5, cone_p50, cone_p95, eps_fy0, eps_fy1, estimates_source,
                cyclicality, details)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (symbol, _dt.date.today().isoformat(), fair.get("price"), target.get("base"), target.get("low"),
             target.get("high"), intrinsic.get("base"), intrinsic.get("low"), intrinsic.get("high"),
             (fair.get("buy_below") or {}).get("price"), end.get("p5"), end.get("p50"), end.get("p95"),
             fair["estimates"].get("fy0"), fair["estimates"].get("fy1"), fair["estimates"].get("source"),
             fair["cyclicality"]["score"],
             _json.dumps({k: fair.get(k) for k in ("target", "intrinsic", "buy_below", "cyclicality",
                                                     "wall_street", "estimates", "stale_estimates")})))
        conn.commit()
    except Exception:
        _app.app.logger.warning("Could not save the fair value snapshot for %s", symbol, exc_info=True)
    finally:
        conn.close()


def _build_stock_valuation(symbol, overrides=None):
    """Estimate intrinsic value for one ticker via a DCF blended with multiples,
    plus the full ratio set and a quality/risk scorecard.

    Returns (payload, error). Funds (ETF/CEF/mutual fund/BDC) are rejected with a
    friendly payload because a company DCF does not apply to them.
    """
    import yfinance as yf
    import valuation as ve

    overrides = overrides or {}
    symbol = (symbol or "").strip().upper()
    if not symbol:
        return None, "ticker is required"
    lookup = _app._yahoo_symbol_for_ticker(symbol)
    try:
        tk = _app._yf_ticker(lookup)
        info = tk.info or {}
        info_symbol = (info.get("symbol") or "").upper()
        if info_symbol and info_symbol != lookup:
            lookup = info_symbol
            tk = _app._yf_ticker(lookup)
            info = tk.info or {}
    except Exception as exc:
        return None, f"Could not load {symbol}: {exc}"

    name = _app._research_info_value(info, "longName", "shortName", "displayName")
    quote_type = (_app._research_info_value(info, "quoteType") or "").upper()
    if not name:
        return None, f"Ticker {symbol} not found in Yahoo Finance."

    sector = _app._research_info_value(info, "sector")
    industry = _app._research_info_value(info, "industry")
    currency = _app._research_info_value(info, "currency") or "USD"
    price = _app._research_money(_app._research_info_value(info, "regularMarketPrice", "currentPrice", "previousClose"))
    market_cap = _app._research_money(_app._research_info_value(info, "marketCap"))

    fund_kind = _app._stock_checklist_fund_kind(quote_type, info, name)
    if fund_kind:
        return {
            "ticker": lookup, "requested_ticker": symbol, "name": name,
            "sector": sector, "industry": industry, "price": price, "currency": currency,
            "is_fund": True, "fund_kind": fund_kind,
            "message": (
                f"{lookup} is a {fund_kind}, not an operating company. A discounted-cash-flow "
                "valuation models company earnings and doesn't apply to funds. Use the ETF, "
                "Option-Income ETF, or CEF evaluators for funds instead."
            ),
        }, None

    # ── raw inputs from the info blob ────────────────────────────────────────
    shares = _app._research_clean_value(_app._research_info_value(info, "sharesOutstanding", "impliedSharesOutstanding"))
    beta = _app._research_clean_value(_app._research_info_value(info, "beta"))
    forward_eps = _app._research_clean_value(_app._research_info_value(info, "forwardEps"))
    trailing_eps = _app._research_clean_value(_app._research_info_value(info, "trailingEps"))
    book_value_ps = _app._research_clean_value(_app._research_info_value(info, "bookValue"))
    revenue_ps = _app._research_clean_value(_app._research_info_value(info, "revenuePerShare"))
    forward_pe = _app._research_clean_value(_app._research_info_value(info, "forwardPE"))
    price_to_book = _app._research_clean_value(_app._research_info_value(info, "priceToBook"))
    price_to_sales = _app._research_clean_value(_app._research_info_value(info, "priceToSalesTrailing12Months"))
    free_cash_flow = _app._research_money(_app._research_info_value(info, "freeCashflow"))
    total_cash = _app._research_money(_app._research_info_value(info, "totalCash"))
    total_debt = _app._research_money(_app._research_info_value(info, "totalDebt"))
    dividend_rate = _app._research_clean_value(_app._research_info_value(info, "dividendRate"))
    operating_margin = _checklist_frac_pct(_app._research_info_value(info, "operatingMargins"))
    profit_margin = _checklist_frac_pct(_app._research_info_value(info, "profitMargins"))
    gross_margin = _checklist_frac_pct(_app._research_info_value(info, "grossMargins"))
    debt_to_equity = _app._research_clean_value(_app._research_info_value(info, "debtToEquity"))
    current_ratio = _app._research_clean_value(_app._research_info_value(info, "currentRatio"))
    earnings_growth_pct = _checklist_frac_pct(_app._research_info_value(info, "earningsGrowth"))
    revenue_growth_pct = _checklist_frac_pct(_app._research_info_value(info, "revenueGrowth"))
    info_payout = _checklist_frac_pct(_app._research_info_value(info, "payoutRatio"))
    info_peg = _app._research_clean_value(_app._research_info_value(info, "pegRatio", "trailingPegRatio"))
    info_roe = _checklist_frac_pct(_app._research_info_value(info, "returnOnEquity"))
    info_roa = _checklist_frac_pct(_app._research_info_value(info, "returnOnAssets"))

    # ── financial statements (tolerant lookups) ──────────────────────────────
    try:
        balance_sheet = tk.balance_sheet
    except Exception:
        balance_sheet = None
    try:
        income_stmt = tk.financials
    except Exception:
        income_stmt = None
    try:
        cashflow = tk.cashflow
    except Exception:
        cashflow = None

    total_assets = _val_stmt_value(balance_sheet, "Total Assets")
    equity = _val_stmt_value(balance_sheet, "Stockholders Equity", "Total Stockholder Equity", "Common Stock Equity")
    ebit = _val_stmt_value(income_stmt, "EBIT", "Operating Income", "Ebit")
    interest_expense = _val_stmt_value(income_stmt, "Interest Expense", "Interest Expense Non Operating")
    net_income = _val_stmt_value(income_stmt, "Net Income", "Net Income Common Stockholders")

    # FCF fallback from the cash-flow statement (capex is reported negative).
    if free_cash_flow is None:
        op_cf = _val_stmt_value(cashflow, "Operating Cash Flow", "Total Cash From Operating Activities")
        capex = _val_stmt_value(cashflow, "Capital Expenditure", "Capital Expenditures")
        if op_cf is not None:
            free_cash_flow = round(float(op_cf) + float(capex or 0.0), 2)

    # ── derived ratios (compute what yfinance omitted) ───────────────────────
    fcf_yield = ve.fcf_yield_pct(free_cash_flow, market_cap)
    dratio = ve.debt_ratio(total_debt, total_assets)
    int_cov = ve.interest_coverage(ebit, interest_expense)
    payout = info_payout if info_payout is not None else ve.payout_ratio_pct(dividend_rate, trailing_eps)
    peg = info_peg if info_peg is not None else ve.peg_ratio(forward_pe, earnings_growth_pct)
    roe = info_roe if info_roe is not None else ve.roe_pct(net_income, equity)
    roa = info_roa if info_roa is not None else ve.roa_pct(net_income, total_assets)
    roic = None
    try:
        capital = balance_sheet.loc["Invested Capital"].dropna() if "Invested Capital" in balance_sheet.index else []
        if len(capital):
            roic = ve.roic_pct(ebit, _val_stmt_value(income_stmt, "Tax Rate For Calcs"), capital.iloc[0],
                               capital.iloc[1] if len(capital) > 1 else None)
    except Exception:
        roic = None
    if revenue_ps is None and shares not in (None, 0):
        total_revenue = _val_stmt_value(income_stmt, "Total Revenue", "Operating Revenue")
        revenue_ps = _app._research_money(_app._research_clean_value(total_revenue) / float(shares)) if total_revenue else None

    # ── DCF assumptions (auto defaults, query-overridable) ───────────────────
    def _clamp(v, lo, hi):
        return max(lo, min(hi, v))

    # Analysts' next-year growth first (see fair_value.suggested_growth); the
    # latest quarter's year-on-year change only when there are no estimates.
    import fair_value as fv
    fv_inputs, history = None, []
    try:
        fv_inputs, history = _fv_inputs(tk, info, lookup, price, sector, industry, beta, dividend_rate, cashflow)
    except Exception:
        _app.app.logger.warning("Fair value inputs failed for %s", lookup, exc_info=True)
    fv_defaults = fv.dcf_defaults(fv_inputs, free_cash_flow, _fv_average_fcf(cashflow)) if fv_inputs else {}
    growth_default = fv_defaults.get("growth")
    if growth_default is None:
        for cand in (earnings_growth_pct, revenue_growth_pct):
            if cand is not None and cand > 0:
                growth_default = cand / 100.0
                break
        if growth_default is None:
            cagr = _val_fcf_cagr(cashflow)
            growth_default = cagr if (cagr is not None and cagr > 0) else 0.05
        growth_default = round(_clamp(growth_default, 0.03, 0.20), 4)

    discount_default = fv_defaults.get("discount") or ve.capm_cost_of_equity(beta)
    base_fcf = fv_defaults.get("base_fcf") or free_cash_flow
    terminal_default = 0.025
    years_default = 10

    def _ov(key, fallback):
        try:
            return float(overrides[key]) if overrides.get(key) not in (None, "") else fallback
        except (TypeError, ValueError):
            return fallback

    growth = round(_clamp(_ov("growth", growth_default), -0.5, 0.6), 4)
    discount = round(_clamp(_ov("discount", discount_default), 0.03, 0.30), 4)
    terminal = round(_clamp(_ov("terminal", terminal_default), 0.0, 0.05), 4)
    try:
        years = int(_ov("years", years_default))
    except (TypeError, ValueError):
        years = years_default
    years = int(_clamp(years, 3, 20))
    # Gordon terminal value requires the discount rate to exceed terminal growth.
    if terminal >= discount:
        terminal = round(discount - 0.01, 4)

    net_cash = None
    if total_cash is not None or total_debt is not None:
        net_cash = (total_cash or 0.0) - (total_debt or 0.0)

    dcf = ve.discounted_cash_flow(
        base_fcf=base_fcf, growth=growth, discount=discount,
        terminal_growth=terminal, years=years, net_cash=net_cash or 0.0, shares=shares,
    )
    dcf_value = dcf["value"] if dcf else None

    # ── multiples-implied fair values + DDM ──────────────────────────────────
    fair = ve.sector_fair_multiples(sector)
    pe_fv = ve.fair_value_from_multiple(fair["forward_pe"], forward_eps)
    pb_fv = ve.fair_value_from_multiple(fair["price_to_book"], book_value_ps)
    ps_fv = ve.fair_value_from_multiple(fair["price_to_sales"], revenue_ps)
    # The Gordon DDM explodes as dividend growth approaches the discount rate
    # (common for low-beta payers where CAPM gives a small discount). Cap growth
    # so there is always a ≥3% spread, keeping the DDM value realistic.
    div_growth = round(min(growth, 0.06, discount - 0.03), 4)
    ddm_fv = ve.dividend_discount_value(dividend_rate, discount, div_growth)

    intrinsic = ve.blend_intrinsic_value([
        {"name": "Discounted cash flow", "value": dcf_value, "weight": 0.45},
        {"name": "Fair forward P/E", "value": pe_fv, "weight": 0.25},
        {"name": "Fair price / book", "value": pb_fv, "weight": 0.15},
        {"name": "Fair price / sales", "value": ps_fv, "weight": 0.10},
        {"name": "Dividend discount model", "value": ddm_fv, "weight": 0.15},
    ])
    intrinsic["upside_pct"] = None
    if intrinsic["value"] is not None and price not in (None, 0):
        intrinsic["upside_pct"] = round((intrinsic["value"] - price) / price * 100, 1)

    # ── fair value: 12-month target, scenario intrinsic value, cone ──────────
    fair = None
    try:
        inputs = dict(fv_inputs)
        inputs["dcf"] = {"base_fcf": base_fcf, "fcf_basis": fv_defaults.get("fcf_basis"), "growth": growth,
                         "discount": discount, "terminal": terminal, "years": years,
                         "net_cash": net_cash or 0.0, "shares": shares}
        inputs["fallback"] = {"value": intrinsic["value"], "low": intrinsic["low"], "high": intrinsic["high"]}
        inputs["quality"] = {"operating_margin": operating_margin, "roe": roe, "roic": roic, "interest_coverage": int_cov,
                             "debt_to_equity": debt_to_equity}
        fair = fv.build(inputs, ve.discounted_cash_flow)
        fair["history"] = history
        if not any(overrides.get(k) not in (None, "") for k in ("growth", "discount", "terminal", "years")):
            _fv_save_snapshot(lookup, fair)
    except Exception:
        _app.app.logger.warning("Fair value failed for %s", lookup, exc_info=True)
        fair = None
    fair_intrinsic = ((fair or {}).get("intrinsic") or {}).get("base")
    verdict = ve.valuation_verdict(price, fair_intrinsic or intrinsic["value"])

    # ── risk-adjusted ratios from ~3y daily history ──────────────────────────
    try:
        hist = tk.history(period="3y", auto_adjust=True)
        close = hist["Close"].dropna() if (hist is not None and not hist.empty and "Close" in hist.columns) else None
    except Exception:
        close = None
    risk = ve.risk_ratios(close)

    sections = [
        ve.valuation_section(forward_pe, peg, price_to_book, price_to_sales, fcf_yield, payout, sector),
        ve.quality_section(roe, roa, operating_margin, profit_margin, gross_margin, roic),
        ve.health_section(debt_to_equity, dratio, int_cov, current_ratio),
        ve.risk_section(risk["sharpe"], risk["sortino"], risk["calmar"], risk["omega"]),
    ]

    payload = {
        "ticker": lookup, "requested_ticker": symbol, "name": name,
        "sector": sector, "industry": industry, "currency": currency,
        "price": price, "market_cap": market_cap, "is_fund": False,
        "intrinsic": intrinsic,
        "verdict": verdict,
        "fair_value": fair,
        "dcf": {
            "assumptions": {"growth": growth, "discount": discount, "terminal": terminal, "years": years},
            "defaults": {"growth": growth_default, "discount": discount_default,
                         "terminal": terminal_default, "years": years_default},
            "value": dcf_value,
            "projection": dcf["projection"] if dcf else [],
            "base_fcf": base_fcf,
            "fcf_basis": fv_defaults.get("fcf_basis") if fv_defaults.get("base_fcf") else "latest",
            "net_cash": _app._research_money(net_cash) if net_cash is not None else None,
            "note": (
                None if dcf else
                "DCF unavailable — needs positive free cash flow and a share count. "
                "The blended value below leans on the multiples instead."
            ),
        },
        "sections": sections,
        "data_source": "Yahoo Finance",
    }
    return payload, None


@_route("/api/stock-valuation/<ticker>")
def stock_valuation(ticker):
    """Blended DCF + multiples intrinsic value, ratios, and a quality/risk scorecard."""
    overrides = {k: request.args.get(k) for k in ("growth", "discount", "terminal", "years")}
    payload, error = _build_stock_valuation(ticker, overrides)
    if error:
        status = 404 if "not found" in error.lower() else 502
        return jsonify({"error": error}), status
    return jsonify(payload)


@_route("/api/stock-checklist/scan", methods=["POST"])
def stock_checklist_scan():
    """Batch metrics for a list of tickers or a named source (portfolio/watchlist).

    Body: {"tickers": [...]} and/or {"source": "portfolio" | "watchlist"}.
    Sector-relative grading is done client-side from the returned set.
    """
    SCAN_LIMIT = 60
    payload = request.get_json(silent=True) or {}
    tickers = []

    raw_list = payload.get("tickers") or []
    if isinstance(raw_list, str):
        raw_list = re.split(r"[\s,;]+", raw_list)
    for t in raw_list:
        sym = str(t or "").strip().upper()
        if sym:
            tickers.append(sym)

    source = (payload.get("source") or "").strip().lower()
    if source == "portfolio":
        # Scoped to whatever account the page is on: the selected profile, or
        # every member of the selected aggregate. Resolving a single profile
        # here made an aggregate fall back to profile 1 (the owner rollup).
        _, profile_ids = _app.get_profile_filter()
        conn = _app.get_connection()
        try:
            placeholders = ",".join("?" * len(profile_ids))
            rows = conn.execute(
                f"SELECT DISTINCT ticker FROM all_account_info "
                f"WHERE profile_id IN ({placeholders}) AND quantity > 0 ORDER BY ticker",
                profile_ids,
            ).fetchall()
        finally:
            conn.close()
        tickers += [r["ticker"] if isinstance(r, dict) else r[0] for r in rows]
    elif source == "watchlist":
        # The watchlist is deliberately account-independent — one list shared by
        # every profile — so it is not narrowed the way holdings are.
        tickers += [r["Ticker"] for r in _app._read_watchlist_rows() if r.get("Ticker")]

    # De-dupe while preserving order, then cap.
    seen = set()
    ordered = []
    for sym in tickers:
        if sym and sym not in seen:
            seen.add(sym)
            ordered.append(sym)
    if not ordered:
        return jsonify({"error": "No tickers to scan. Provide a ticker list or a source."}), 400
    truncated = len(ordered) > SCAN_LIMIT
    ordered = ordered[:SCAN_LIMIT]

    results = []
    errors = []
    skipped_funds = []
    for sym in ordered:
        try:
            metrics, error = _build_stock_checklist(sym, skip_if_fund=True)
            if error:
                errors.append({"ticker": sym, "error": error})
            elif metrics.get("is_fund"):
                skipped_funds.append({
                    "ticker": metrics.get("ticker", sym),
                    "name": metrics.get("name", ""),
                    "kind": metrics.get("fund_kind") or "Fund",
                })
            else:
                results.append(metrics)
        except Exception as exc:  # noqa: BLE001 - one bad ticker must not kill the batch
            errors.append({"ticker": sym, "error": str(exc)})

    return jsonify({
        "results": results,
        "errors": errors,
        "skipped_funds": skipped_funds,
        "requested": len(ordered),
        "returned": len(results),
        "truncated": truncated,
        "scan_limit": SCAN_LIMIT,
    })


@_route("/api/buy-sell-signals")
def buy_sell_signals_data():
    """Compute 5-indicator majority-vote signals for portfolio + sector/watchlist tickers."""
    import yfinance as yf
    import json
    import math
    import warnings
    warnings.filterwarnings("ignore")

    try:
        import plotly.graph_objects as go
        import plotly.utils
        has_plotly = True
    except ImportError:
        has_plotly = False

    WATCHLIST_SIZE = 1000

    formula = _app._request_signal_formula()

    def _fmt_pct(v):
        if v is None:
            return "\u2014"
        return f"+{v:.1f}%" if v >= 0 else f"{v:.1f}%"

    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    try:
        port = pd.read_sql("""
            SELECT ticker, description, classification_type, purchase_value,
                   current_annual_yield, estim_payment_per_year,
                   div_frequency, div
            FROM all_account_info
            WHERE purchase_value IS NOT NULL AND purchase_value > 0
              AND profile_id = ?
            ORDER BY ticker
        """, conn, params=[profile_id])
    except Exception:
        port = pd.DataFrame(columns=[
            "ticker", "description", "classification_type", "purchase_value",
            "current_annual_yield", "estim_payment_per_year", "div_frequency", "div",
        ])
    try:
        safety_by_ticker = _app.get_dividend_safety_for_holdings(
            conn,
            profile_id,
            port.to_dict("records"),
            refresh=request.args.get("refresh_safety") in {"1", "true", "yes"},
        )
    except Exception:
        safety_by_ticker = {}
    conn.close()

    port["description"] = port["description"].fillna("")
    port["classification_type"] = port["classification_type"].fillna("")
    port_sizes = dict(zip(port["ticker"].tolist(), port["purchase_value"].tolist()))
    port_desc = dict(zip(port["ticker"].tolist(), port["description"].tolist()))
    port_type = dict(zip(port["ticker"].tolist(), port["classification_type"].tolist()))

    all_wl = _app.SECTOR_WATCHLIST + _app.ALT_WATCHLIST
    display_tickers = sorted(set(port["ticker"].tolist() + all_wl))
    benchmark_tickers = sorted({
        part
        for t in display_tickers
        for part in _app._nav_benchmark_parts(_app._nav_benchmark_for_ticker(
            t,
            port_desc.get(t) or _app.BSS_WATCHLIST_NAMES.get(t, ""),
            port_type.get(t, ""),
        ))
    })
    all_tickers = sorted(set(display_tickers + benchmark_tickers))

    error = None
    fig_json = None
    table_rows = []

    try:
        raw = _app._chunked_yf_download(
            " ".join(all_tickers),
            period="1y",
            interval="1d",
            auto_adjust=False,
            actions=True,
            progress=False,
            ignore_tz=True,
            threads=False,
        )

        if raw.empty:
            error = "No price data returned from Yahoo Finance."
        else:
            try:
                high_df = raw["High"]
                low_df = raw["Low"]
                close_df = raw["Adj Close"] if "Adj Close" in raw.columns.get_level_values(0) else raw["Close"]
                nav_close_df = raw["Close"]
            except KeyError:
                high_df = low_df = close_df = nav_close_df = None

            # Extract distributions for NAV erosion ratio
            try:
                divs_df = raw["Dividends"]
            except KeyError:
                divs_df = None

            if any(df is None for df in [high_df, low_df, close_df, nav_close_df]):
                error = "Missing OHLC price data from Yahoo Finance."
            else:
                SECTOR_SET = set(_app.SECTOR_WATCHLIST)
                labels = ["State Street Sectors"]
                parents_list = [""]
                values_list = [0]
                colors_list = ["#1a1a3a"]
                hover_texts = [""]
                empty = pd.Series([], dtype=float)

                for ticker in display_tickers:
                    has_data = (ticker in close_df.columns and
                                ticker in high_df.columns and
                                ticker in low_df.columns)
                    if has_data:
                        close = close_df[ticker].dropna()
                        high = high_df[ticker].dropna()
                        low = low_df[ticker].dropna()
                    else:
                        close = high = low = empty

                    ao_sig, ao_val, ao_dir = _app._bss_ao(high, low, formula["ao_zero_buffer"])
                    rsi_sig, rsi_val = _app._bss_rsi(
                        close,
                        buy_below=formula["rsi_buy_below"],
                        sell_above=formula["rsi_sell_above"],
                    )
                    macd_sig = _app._bss_macd(close)
                    sma50_sig, sma50_v, sma50_pct = _app._bss_sma(close, 50, formula["sma_buffer_pct"])
                    sma200_sig, sma200_v, sma200_pct = _app._bss_sma(close, 200, formula["sma_buffer_pct"])
                    sharpe_val = _app._bss_sharpe(close)
                    sortino_val = _app._bss_sortino(close)

                    # Benchmark-adjusted NAV erosion ratio (same formula as /api/portfolio-coverage)
                    tk_divs = pd.Series(dtype=float)
                    if divs_df is not None and has_data:
                        if isinstance(divs_df, pd.DataFrame) and ticker in divs_df.columns:
                            tk_divs = divs_df[ticker].dropna()
                        elif isinstance(divs_df, pd.Series):
                            tk_divs = divs_df.dropna()
                    nav_name = port_desc.get(ticker) or _app.BSS_WATCHLIST_NAMES.get(ticker, "")
                    nav_type = port_type.get(ticker, "")
                    if _app._is_nav_erosion_candidate(ticker, nav_name, nav_type):
                        bench_ticker = _app._nav_benchmark_for_ticker(ticker, nav_name, nav_type)
                        nav_close = nav_close_df[ticker].dropna() if ticker in nav_close_df.columns else close
                        bench_close = _app._nav_benchmark_close_from_df(close_df, bench_ticker, close)
                        cov_ratio, cov_sig, nav_erosion = _app._bss_coverage(
                            nav_close,
                            tk_divs,
                            bench_close,
                            low_ratio=formula["nav_buy_max_ratio"],
                            high_ratio=formula["nav_sell_above_ratio"],
                            hard_decline_pct=formula["nav_hard_decline_pct"],
                            hard_deficit_pct=formula["nav_hard_deficit_pct"],
                        )
                    else:
                        cov_ratio, cov_sig, nav_erosion = None, None, None

                    signal = _app._bss_vote(
                        [ao_sig, rsi_sig, macd_sig, sma50_sig, sma200_sig, cov_sig],
                        _app._signal_formula_weights(formula),
                        formula["majority_pct"],
                    )

                    is_portfolio = ticker in port_sizes
                    is_sector = ticker in SECTOR_SET and not is_portfolio
                    size = port_sizes.get(ticker, WATCHLIST_SIZE)
                    safety = safety_by_ticker.get(ticker, {}) if is_portfolio else {}
                    if is_portfolio:
                        safety = _app.apply_nav_coverage_overlay(safety, cov_ratio, nav_erosion)

                    # Treemap nodes
                    if has_plotly:
                        ao_val_str = f"{ao_val:.4f}" if ao_val is not None else "\u2014"
                        rsi_val_str = f"{rsi_val:.1f}" if rsi_val is not None else "\u2014"
                        cov_str = f"{cov_ratio:.2f}" if cov_ratio is not None else "\u2014"
                        def _reading(value):
                            return {"BUY": "Bullish", "SELL": "Bearish", "NEUTRAL": "Neutral"}.get(value, value)

                        hover_text = (
                            f"<b>{_reading(signal)}</b><br>"
                            f"AO: {_reading(ao_sig)} ({ao_val_str}, {ao_dir or chr(8212)})<br>"
                            f"RSI: {_reading(rsi_sig)} ({rsi_val_str})<br>"
                            f"MACD: {_reading(macd_sig)}<br>"
                            f"SMA 50: {_reading(sma50_sig)} ({_fmt_pct(sma50_pct)})<br>"
                            f"SMA 200: {_reading(sma200_sig)} ({_fmt_pct(sma200_pct)})<br>"
                            f"NAV Ratio: {cov_str} ({nav_erosion or chr(8212)} erosion risk)"
                        )
                        if is_portfolio:
                            labels.append(ticker)
                            parents_list.append("")
                            values_list.append(float(size))
                            colors_list.append(_app.SIGNAL_COLOR[signal])
                            hover_texts.append(hover_text)
                        elif is_sector:
                            labels.append(ticker)
                            parents_list.append("State Street Sectors")
                            values_list.append(WATCHLIST_SIZE)
                            colors_list.append(_app.SIGNAL_COLOR[signal])
                            hover_texts.append(hover_text)

                    table_rows.append({
                        "ticker": ticker,
                        "desc": port_desc.get(ticker) or _app.BSS_WATCHLIST_NAMES.get(ticker, ""),
                        "ctype": port_type.get(ticker, ""),
                        "source": "Portfolio" if is_portfolio else ("Sectors" if is_sector else "Watchlist"),
                        "signal": signal,
                        "sig_order": _app.SIGNAL_ORDER[signal],
                        "ao_sig": ao_sig,
                        "ao_sig_ord": _app.SIGNAL_ORDER[ao_sig],
                        "ao_value": f"{ao_val:.4f}" if ao_val is not None else "\u2014",
                        "ao_val_num": ao_val if ao_val is not None else "",
                        "ao_dir": ao_dir,
                        "rsi_sig": rsi_sig,
                        "rsi_sig_ord": _app.SIGNAL_ORDER[rsi_sig],
                        "rsi_value": f"{rsi_val:.1f}" if rsi_val is not None else "\u2014",
                        "rsi_val_num": rsi_val if rsi_val is not None else "",
                        "macd_sig": macd_sig,
                        "macd_sig_ord": _app.SIGNAL_ORDER[macd_sig],
                        "sma50_sig": sma50_sig,
                        "sma50_sig_ord": _app.SIGNAL_ORDER[sma50_sig],
                        "sma50_pct": _fmt_pct(sma50_pct),
                        "sma200_sig": sma200_sig,
                        "sma200_sig_ord": _app.SIGNAL_ORDER[sma200_sig],
                        "sma200_pct": _fmt_pct(sma200_pct),
                        "sharpe_val": f"{sharpe_val:.2f}" if sharpe_val is not None else "\u2014",
                        "sharpe_val_num": sharpe_val if sharpe_val is not None else "",
                        "sortino_val": f"{sortino_val:.2f}" if sortino_val is not None else "\u2014",
                        "sortino_val_num": sortino_val if sortino_val is not None else "",
                        "cov_ratio": f"{cov_ratio:.2f}" if cov_ratio is not None else "\u2014",
                        "cov_ratio_num": cov_ratio if cov_ratio is not None else "",
                        "cov_sig": cov_sig or "NEUTRAL",
                        "cov_sig_ord": _app.SIGNAL_ORDER.get(cov_sig or "NEUTRAL", 1),
                        "nav_erosion": nav_erosion or "\u2014",
                        "div_safety_score": safety.get("safety_score"),
                        "div_safety_risk": safety.get("risk_level") or ("\u2014" if not is_portfolio else "Unknown"),
                        "div_cut_risk": bool(safety.get("cut_risk_flag")) if is_portfolio else False,
                        "div_risk_reasons": safety.get("risk_reasons") or [],
                        "pv_fmt": f"${size:,.2f}" if is_portfolio else "\u2014",
                        "pv_num": float(size) if is_portfolio else 0,
                        "src_order": 0 if is_portfolio else (1 if is_sector else 2),
                    })

                table_rows.sort(key=lambda r: (r["src_order"], r["sig_order"], -r["pv_num"]))

                if has_plotly:
                    fig = go.Figure(go.Treemap(
                        labels=labels,
                        parents=parents_list,
                        values=values_list,
                        text=hover_texts,
                        marker=dict(colors=colors_list),
                        textinfo="label",
                        hovertemplate="<b>%{label}</b><br>%{text}<extra></extra>",
                    ))
                    fig.update_layout(
                        title="Technical Readings",
                        template="plotly_dark",
                        margin=dict(t=50, l=5, r=5, b=5),
                        height=720,
                        hoverlabel=dict(bgcolor="#111124", bordercolor="#3a3a5c",
                                        font=dict(color="#e0e0e0", size=13)),
                    )
                    fig_json = json.dumps(fig, cls=plotly.utils.PlotlyJSONEncoder)

    except Exception:
        import traceback
        error = traceback.format_exc(limit=5)

    def _scrub(obj):
        if isinstance(obj, list):
            return [_scrub(v) for v in obj]
        if isinstance(obj, dict):
            return {k: _scrub(v) for k, v in obj.items()}
        if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
            return None
        if obj is pd.NaT:
            return None
        if hasattr(obj, 'isoformat'):
            return obj.isoformat()
        return obj

    table_rows = _scrub(table_rows)
    return jsonify(fig_json=fig_json, error=error, table_rows=table_rows, formula=formula)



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
