"""Drawdown and implied-volatility stress scenarios for a portfolio.

What would the portfolio be worth, and what would it pay, if a past crash
happened again (or a market move you choose)?

Value. Each holding gets the price change it actually had over the
scenario's S&P 500 peak-to-trough window when it traded through it ("own
history"). Holdings that didn't exist then get their beta to SPY times the
S&P move over the same window ("beta x S&P"); beta comes from the last three
years of weekly returns. With too little fund history, an option-income fund
can use its NAV reference's window move or beta. Remaining holdings with
prices assume beta 1. Cash, money-market funds and unpriced holdings keep
their value.

Income. Three editable assumptions, with defaults per scenario that are
judgement calls, not measurements:

* option-income funds: their payout is roughly NAV x the option premium they
  collect, so income moves with the fund's price and with the premium change
  (premiums rise when implied volatility spikes);
* closed-end funds: the change in their distributions;
* everything else: the change in dividends.

Prices are split-adjusted closes without dividends, so the value change is a
market-value drop, not a total return.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from nav_price_screen import reference_price_index

SCENARIOS = {
    "gfc": {
        "label": "2007–09 financial crisis",
        "start": "2007-10-09", "end": "2009-03-09",
        "assumptions": {"dividend_change": -20.0, "cef_distribution_change": -15.0, "option_premium_change": 50.0},
    },
    "covid": {
        "label": "2020 COVID crash",
        "start": "2020-02-19", "end": "2020-03-23",
        "assumptions": {"dividend_change": -5.0, "cef_distribution_change": -5.0, "option_premium_change": 80.0},
    },
    "rates2022": {
        "label": "2022 rate-hike bear market",
        "start": "2022-01-03", "end": "2022-10-12",
        "assumptions": {"dividend_change": 0.0, "cef_distribution_change": -5.0, "option_premium_change": 20.0},
    },
    "custom": {
        "label": "Custom market move",
        "start": None, "end": None,
        "assumptions": {"market_move": -20.0, "dividend_change": 0.0, "cef_distribution_change": 0.0,
                        "option_premium_change": 40.0},
    },
}

BETA_YEARS = 3
MIN_BETA_WEEKS = 52
BETA_CLIP = (-1.0, 3.0)
EDGE_DAYS = 7  # a close this close to a window edge still counts as "traded then"
# Approximate the upside sold through calls. The price-only shock does not
# assume that the fund retains any premium to cushion a loss.
COVERED_CALL_UPSIDE_CAPTURE = 0.60
SOURCE_KEYS = ("own_history", "beta", "reference_history", "reference_beta", "assumed_beta", "cash", "no_data")


def _close_on(series, day, before=True):
    """Close on ``day`` or the nearest trading day within EDGE_DAYS."""
    s = series.dropna()
    if s.empty:
        return None
    day = pd.Timestamp(day)
    if before:
        part = s[s.index <= day]
        if part.empty or (day - part.index[-1]).days > EDGE_DAYS:
            return None
        return float(part.iloc[-1])
    part = s[s.index >= day]
    if part.empty or (part.index[0] - day).days > EDGE_DAYS:
        return None
    return float(part.iloc[0])


def window_move(series, start, end):
    """Price change over [start, end] in %, or None if not traded through it."""
    if series is None:
        return None
    a = _close_on(series, start, before=False) or _close_on(series, start, before=True)
    b = _close_on(series, end, before=True)
    if not a or b is None:
        return None
    return (b / a - 1) * 100


def beta_to_market(series, market, as_of=None, years=BETA_YEARS):
    """Beta of weekly returns to the market's over the last ``years``."""
    if series is None or market is None:
        return None
    df = pd.concat([series.rename("a"), market.rename("m")], axis=1).dropna()
    df = df.resample("W-FRI").last().dropna()
    if as_of is not None:
        df = df[df.index <= pd.Timestamp(as_of)]
    if len(df):
        df = df[df.index > df.index[-1] - pd.DateOffset(years=years)]
    r = df.pct_change().dropna()
    if len(r) < MIN_BETA_WEEKS or r["m"].var() <= 0:
        return None
    beta = float(r["a"].cov(r["m"]) / r["m"].var())
    return float(np.clip(beta, *BETA_CLIP))


def resolve_assumptions(scenario_id, overrides=None):
    base = dict(SCENARIOS[scenario_id]["assumptions"])
    for k, v in (overrides or {}).items():
        if k in base:
            try:
                base[k] = float(v)
            except (TypeError, ValueError):
                pass
    return base


def _reference_closes(reference, closes):
    legs = reference["legs"]
    if any(leg["symbol"] not in closes for leg in legs):
        return None
    if len(legs) == 1 and legs[0]["weight"] == 1:
        return closes[legs[0]["symbol"]]
    symbols = [leg["symbol"] for leg in legs]
    shared = closes[symbols].where(closes[symbols] > 0).dropna()
    if shared.empty:
        return None
    shared.index = shared.index.date
    index = reference_price_index(reference, shared.index[0], shared.index[-1],
                                  lambda symbol, _first, _last: shared[symbol].to_dict())
    if index is None:
        return None
    series = pd.Series(index, dtype=float)
    series.index = pd.to_datetime(series.index)
    return series


def _holding_shock(holding, closes, market, scenario, market_move):
    """Return the price shock, its source, and any beta used to estimate it."""
    ticker = holding["ticker"]
    if holding.get("kind") == "cash":
        return 0.0, "cash", None
    s = closes[ticker] if ticker in closes else None
    start, end = scenario["start"], scenario["end"]
    own = window_move(s, start, end) if start else None
    if own is not None:
        return own, "own_history", None
    beta = beta_to_market(s, market)
    if beta is not None:
        return beta * market_move, "beta", beta
    reference = holding.get("reference")
    if reference:
        prices = _reference_closes(reference, closes)
        move = window_move(prices, start, end) if start else None
        source = "reference_history"
        if move is None:
            beta = beta_to_market(prices, market)
            if beta is not None:
                move, source = beta * market_move, "reference_beta"
        if move is not None:
            if reference.get("covered_call") and move > 0:
                move *= COVERED_CALL_UPSIDE_CAPTURE
            return move, source, beta
    if s is None or s.dropna().empty:
        return 0.0, "no_data", None
    return market_move, "assumed_beta", 1.0


def run_scenario(holdings, closes, scenario_id, overrides=None, market="SPY", *, cash=0):
    """Value and income after the scenario, per holding and in total.

    holdings: [{ticker, kind, value, annual_income, name?}], kind one of
              cef / option_income / etf / other / cash. Option-income funds
              may include a NAV reference with labeled, weighted legs.
    closes:   DataFrame of daily closes for holdings, references and ``market``.
    cash:     Account cash balance, separate from positions held in sweep funds.
    """
    if scenario_id not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario_id}")
    sc = SCENARIOS[scenario_id]
    a = resolve_assumptions(scenario_id, overrides)
    mkt = closes[market] if market in closes else None

    if sc["start"]:
        market_move = window_move(mkt, sc["start"], sc["end"])
        if market_move is None:
            raise ValueError("No S&P 500 history for this scenario's window.")
    else:
        market_move = a["market_move"]

    rows = []
    for h in holdings:
        shock, source, beta = _holding_shock(h, closes, mkt, sc, market_move)
        shock = max(shock, -100.0)
        value = float(h.get("value") or 0)
        income = float(h.get("annual_income") or 0)
        kind = h.get("kind") or "other"
        if source in ("cash", "no_data"):
            factor = 1.0  # coupons and sweep interest stay flat
        elif kind == "option_income":
            factor = (1 + shock / 100) * (1 + a["option_premium_change"] / 100)
        elif kind == "cef":
            factor = 1 + a["cef_distribution_change"] / 100
        else:
            factor = 1 + a["dividend_change"] / 100
        row = {
            "ticker": h["ticker"], "name": h.get("name"), "kind": kind,
            "value": round(value, 2), "value_after": round(value * (1 + shock / 100), 2),
            "shock_pct": round(shock, 1), "source": source,
            "beta": round(beta, 2) if beta is not None else None,
            "annual_income": round(income, 2), "income_after": round(max(income * factor, 0.0), 2),
        }
        if source in ("reference_history", "reference_beta"):
            reference = h["reference"]
            row["reference"] = reference["label"]
            if reference.get("covered_call"):
                row["upside_capture_pct"] = COVERED_CALL_UPSIDE_CAPTURE * 100
        rows.append(row)

    cash = round(float(cash or 0), 2)
    v0 = sum(r["value"] for r in rows) + cash
    v1 = sum(r["value_after"] for r in rows) + cash
    i0 = sum(r["annual_income"] for r in rows)
    i1 = sum(r["income_after"] for r in rows)
    rows.sort(key=lambda r: r["value_after"] - r["value"])
    return {
        "scenario": {"id": scenario_id, "label": sc["label"], "start": sc["start"], "end": sc["end"]},
        "assumptions": a,
        "market_move": round(market_move, 1),
        "totals": {
            "value": round(v0, 2), "value_after": round(v1, 2),
            "cash": cash,
            "value_change_pct": round((v1 / v0 - 1) * 100, 1) if v0 else None,
            "income": round(i0, 2), "income_after": round(i1, 2),
            "income_change_pct": round((i1 / i0 - 1) * 100, 1) if i0 else None,
        },
        "sources": {k: sum(1 for r in rows if r["source"] == k) for k in SOURCE_KEYS},
        "holdings": rows,
    }


def scenario_list():
    return [{"id": k, "label": v["label"], "start": v["start"], "end": v["end"],
             "assumptions": v["assumptions"]} for k, v in SCENARIOS.items()]
