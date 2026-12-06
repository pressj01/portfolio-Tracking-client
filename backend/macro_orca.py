"""Local Orca-style market readings from daily closes and FRED observations."""

from __future__ import annotations

import numpy as np
import pandas as pd

LOOKBACK = 126
CONFIRMATION_DAYS = 10
HEDGE_RATIO = 0.45
HISTORY_WEEKS = 156
FRED_IDS = ("DGS10", "BAA10Y", "CPILFESL")


def _clean(series):
    if series is None or series.empty:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    dated = series.copy()
    dated.index = pd.DatetimeIndex(dated.index).tz_localize(None).normalize()
    return dated[np.isfinite(dated) & ~dated.index.duplicated(keep="last")].sort_index()


def _confirm(raw):
    """A candidate needs an uninterrupted run of usable readings to take over."""
    confirmed = candidate = None
    streak = 0
    history = []
    for quad in raw:
        streak = streak + 1 if quad == candidate else 1
        candidate = quad
        if streak == CONFIRMATION_DAYS:
            confirmed = quad
        history.append(confirmed)
    return history, streak if candidate != confirmed else 0


def _summarize(readings, as_of):
    active = readings.dropna()
    if active.empty:
        return dict(quad=None, since=None, changes_last_year=0)
    runs = active[active.ne(active.shift())]
    recent = runs.iloc[1:].loc[as_of - pd.DateOffset(years=1):]
    return dict(quad=int(active.iloc[-1]), since=runs.index[-1].date().isoformat(),
                changes_last_year=len(recent))


def market_quads(credit, yields):
    return pd.Series(np.where(credit >= 0, np.where(yields > 0, 2, 1), np.where(yields > 0, 3, 4)),
                     index=yields.index)


def _market_history(yield_bps, *, spread=None, hyg=None, ief=None):
    inputs = {"yield": yield_bps}
    if spread is not None:
        inputs["spread"] = spread
    else:
        inputs["hyg"] = hyg.where(hyg > 0)
        if ief is not None:
            inputs["ief"] = ief.where(ief > 0)

    # Align before taking changes. Holidays and missing quotes never create
    # synthetic sessions or use a value published after the observation date.
    aligned = pd.DataFrame(inputs).dropna()
    if len(aligned) <= LOOKBACK:
        return None
    yields = aligned["yield"].diff(LOOKBACK).iloc[LOOKBACK:]
    if spread is not None:
        credit = -aligned["spread"].diff(LOOKBACK).iloc[LOOKBACK:]
    else:
        credit = aligned["hyg"].pct_change(LOOKBACK, fill_method=None).iloc[LOOKBACK:] * 100
        if ief is not None:
            hedge_return = aligned["ief"].pct_change(LOOKBACK, fill_method=None).iloc[LOOKBACK:] * 100
            credit = credit - HEDGE_RATIO * hedge_return

    raw = market_quads(credit, yields)
    confirmed, pending_sessions = _confirm(raw)
    return pd.DataFrame({
        "raw": raw, "confirmed": confirmed, "yield_change": yields,
        "credit_change": -credit if spread is not None else credit,
    }), pending_sessions


def market_histories(prices, fred):
    yields = (_clean(fred.get("DGS10")) * 100).round()
    spread = (_clean(fred.get("BAA10Y")) * 100).round()
    return dict(
        fixed=_market_history(yields, spread=spread),
        orca=_market_history(yields, hyg=_clean(prices.get(("Close", "HYG")))),
        hedged=_market_history(yields, hyg=_clean(prices.get(("Adj Close", "HYG"))),
                               ief=_clean(prices.get(("Adj Close", "IEF")))),
    )


def _market_rule(history, spread=False):
    if history is None:
        return None
    readings, pending_sessions = history
    readings = readings.assign(observed=readings.index)
    as_of = readings.index[-1]
    weekly = {}
    for week, row in readings.resample("W-FRI").last().tail(HISTORY_WEEKS).dropna(subset=["raw"]).iterrows():
        weekly[week.date().isoformat()] = dict(
            date=row["observed"].date().isoformat(), raw=int(row["raw"]),
            confirmed=int(row["confirmed"]) if pd.notna(row["confirmed"]) else None,
        )
    latest = readings.iloc[-1]
    return dict(
        as_of=as_of.date().isoformat(),
        credit_change=int(latest["credit_change"]) if spread else float(latest["credit_change"]),
        yield_change=int(latest["yield_change"]), pending_sessions=pending_sessions,
        raw=_summarize(readings["raw"], as_of), confirmed=_summarize(readings["confirmed"], as_of),
        weekly=weekly,
    )


def _core_cpi(series):
    index = _clean(series)
    if index.empty:
        return {}
    index = index.resample("MS").last()
    yoy = index.where(index > 0).pct_change(12, fill_method=None) * 100
    history = pd.DataFrame({"yoy": yoy, "three_months_prior": yoy.shift(3)}).tail(12).dropna()
    return {day.strftime("%Y-%m"): row.to_dict() for day, row in history.iterrows()}


def build_report(prices, fred):
    return dict(
        lookback=LOOKBACK, confirmation_days=CONFIRMATION_DAYS,
        rules={name: _market_rule(history, spread=name == "fixed")
               for name, history in market_histories(prices, fred).items()},
        core_cpi=_core_cpi(fred.get("CPILFESL")),
    )
