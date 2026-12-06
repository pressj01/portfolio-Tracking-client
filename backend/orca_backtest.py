"""Historical tests and published-call checks for the Orca market rules."""

from __future__ import annotations

import numpy as np
import pandas as pd

from macro_orca import CONFIRMATION_DAYS, LOOKBACK, _clean, market_histories, market_quads

HISTORY_START = "1996-01-01"  # Warm-up for the earlier comparison.
EARLIER_START = "1997-01-01"
TEST_START = "2013-01-01"
WARNING_SESSIONS = 63
MODES = ("raw", "confirmed")
PUBLISHED_CALLS = (
    ("2026-07-17", 2, None, None, "credit-and-vol-buying-signals-are"),
    ("2026-07-24", 3, -0.40, 43, "uh-oh-dashboard-changed-regimes-now"),
    ("2026-07-31", 2, None, None, "the-collapse-of-ai-momentum-stocks"),
    ("2026-08-19", 3, -0.29, 65, "the-treasury-blinked-and-the-market"),
    ("2026-08-28", 2, 0.16, None, "a-bit-of-calm-before-the-storm"),
    ("2026-09-04", 3, -0.16, 67, "the-market-before-and-after-midterms"),
)


def _date(day):
    return day.date().isoformat()


def _number(value, digits=2):
    return round(float(value), digits) if pd.notna(value) and np.isfinite(value) else None


def drawdowns(close):
    """One episode starts at a peak and ends when that level is recovered."""
    peak = low = 0
    breach = None
    events = []

    def event(open_episode):
        return dict(peak=close.index[peak], low=close.index[low], breach=close.index[breach],
                    first_eligible=close.index[max(0, peak - WARNING_SESSIONS)],
                    fall=(values[low] / values[peak] - 1) * 100, open=open_episode)

    values = close.to_numpy()
    for i in range(1, len(values)):
        if values[i] >= values[peak]:
            if breach is not None:
                events.append(event(False))
            peak = low = i
            breach = None
        elif values[i] < values[low]:
            low = i
            if breach is None and values[i] <= values[peak] * 0.90:
                breach = i
    if breach is not None:
        events.append(event(True))
    return events


def _next_session(history, dates):
    """Make an observation usable from the first subsequent S&P 500 session."""
    positions = dates.searchsorted(history.index, side="right")
    eligible = positions < len(dates)
    shifted = history.loc[eligible, list(MODES)].copy()
    shifted.index = dates[positions[eligible]]
    if shifted.empty:
        return shifted
    shifted = shifted[~shifted.index.duplicated(keep="last")]
    return shifted.reindex(dates[dates <= shifted.index[-1]], method="ffill",
                           tolerance=pd.Timedelta(days=7)).dropna()


def _runs(series):
    starts = np.r_[0, np.flatnonzero(series.to_numpy()[1:] != series.to_numpy()[:-1]) + 1]
    return zip(starts, np.r_[starts[1:] - 1, len(series) - 1])


def _score(quads, events, close):
    stress = quads.isin([3, 4])
    flagged = []
    for episode in events:
        window = stress.loc[episode["first_eligible"]:episode["low"]]
        first = window[window].first_valid_index()
        flagged.append(None if first is None else dict(
            date=_date(first), early=bool(first < episode["breach"]),
            weeks=round((episode["low"] - first).days / 7, 1),
        ))

    # Recent or ongoing unmatched stress runs still have time to precede a drawdown.
    cutoff_position = close.index.get_loc(quads.index[-1]) - WARNING_SESSIONS
    cutoff = close.index[cutoff_position] if cutoff_position >= 0 else pd.Timestamp.min
    alarm_hits = false_alarms = whipsaws = 0
    for first, last in _runs(stress):
        if not stress.iloc[first]:
            continue
        start, end = stress.index[first], stress.index[last]
        matched = any(start <= e["low"] and end >= e["first_eligible"] for e in events)
        alarm_hits += int(matched)
        false_alarms += int(not matched and end <= cutoff)
        complete = first > 0 and last < len(stress) - 1
        whipsaws += int(complete and last - first + 1 < CONFIRMATION_DAYS)

    hits = [flag for flag in flagged if flag is not None]
    precision = alarm_hits / (alarm_hits + false_alarms) if alarm_hits + false_alarms else 0
    recall = len(hits) / len(events) if events else 0
    elapsed = (quads.index[-1] - quads.index[0]).days / 365.25
    durations = [last - first + 1 for first, last in _runs(quads)]
    return dict(
        drawdowns=len(events), flagged=len(hits), early=sum(flag["early"] for flag in hits),
        lead_weeks=_number(np.median([flag["weeks"] for flag in hits]), 1) if hits else None,
        false_alarms=false_alarms, scored_alarms=alarm_hits + false_alarms,
        whipsaws=whipsaws, flips_per_year=_number((len(durations) - 1) / elapsed, 1) if elapsed else None,
        median_weeks=_number(np.median(durations) / 5, 1), stress_pct=_number(stress.mean() * 100, 1),
        f1=_number(2 * precision * recall / (precision + recall)) if precision + recall else (0 if events else None),
    ), flagged


def _forward_returns(close):
    returns = close.pct_change(fill_method=None)
    return pd.DataFrame({
        "one_month": (close.shift(-21) / close - 1) * 100,
        "three_months": (close.shift(-63) / close - 1) * 100,
        "volatility": returns.rolling(21).std().shift(-21) * np.sqrt(252) * 100,
    })


def _outcomes(quads, forward):
    rows = []
    for quad in range(1, 5):
        index = quads[quads == quad].index
        values = forward.loc[index]
        full = values["three_months"].dropna()
        rows.append(dict(quad=quad, time_pct=_number(len(index) / len(quads) * 100, 1),
                         one_month=_number(values["one_month"].mean()),
                         three_months=_number(full.mean()), count=len(full),
                         up_pct=_number((full > 0).mean() * 100, 1),
                         volatility=_number(values["volatility"].mean(), 1)))
    return rows


def _evaluate(rules, close, include_detail):
    start, end = next(iter(rules.values())).index[[0, -1]]
    benchmark = close.loc[:end]
    events = [e for e in drawdowns(benchmark) if e["breach"] >= start]
    summary, outcomes, warnings = {}, {}, {}
    forward = _forward_returns(benchmark) if include_detail else None
    for rule, frame in rules.items():
        summary[rule], outcomes[rule], warnings[rule] = {}, {}, {}
        for mode in MODES:
            summary[rule][mode], warnings[rule][mode] = _score(frame[mode], events, benchmark)
            if include_detail:
                outcomes[rule][mode] = _outcomes(frame[mode], forward)

    result = dict(start=_date(start), end=_date(end), summary=summary)
    if include_detail:
        result["outcomes"] = outcomes
        result["drawdowns"] = [
            dict(peak=_date(e["peak"]), low=_date(e["low"]), breach=_date(e["breach"]),
                 fall=_number(e["fall"], 1), open=e["open"],
                 warnings={rule: {mode: modes[mode][i] for mode in MODES} for rule, modes in warnings.items()})
            for i, e in enumerate(events)
        ]
    return result


def _published_audit(histories, prices, fred):
    stamps = pd.to_datetime([call[0] for call in PUBLISHED_CALLS])
    rows = [dict(date=date, quad=quad, hyg=hyg, yield_change=yields,
                 source=f"https://oraclum.substack.com/p/{slug}", readings={})
            for date, quad, hyg, yields, slug in PUBLISHED_CALLS]
    matches = {}
    for name, payload in histories.items():
        if payload is None:
            continue
        frame, _ = payload
        matches[name] = dict(hits=0, compared=0)
        for row, stamp in zip(rows, stamps):
            if stamp not in frame.index:
                continue
            reading = frame.loc[stamp]
            row["readings"][name] = dict(quad=int(reading["raw"]), credit=_number(reading["credit_change"]),
                                         yield_change=int(reading["yield_change"]))
            matches[name]["hits"] += int(reading["raw"] == row["quad"])
            matches[name]["compared"] += 1

    variants = []
    if histories["orca"] is not None:
        frame, _ = histories["orca"]
        hyg = _clean(prices.get(("Close", "HYG")))
        yields = _clean(fred.get("DGS10"))
        hyg = hyg[hyg > 0].loc[hyg.index.intersection(yields.index)]
        reported = pd.Series({pd.Timestamp(row["date"]): row["hyg"] for row in rows}, dtype=float)
        quads = pd.Series({pd.Timestamp(row["date"]): row["quad"] for row in rows})
        definitions = [(f"{days}-session price return", hyg.pct_change(days, fill_method=None) * 100)
                       for days in (LOOKBACK, 42, 21)]
        definitions += [(f"Price vs. {days}-session average", (hyg / hyg.rolling(days).mean() - 1) * 100)
                        for days in (21, 42, 63, 84, 105, 120)]
        for label, values in definitions:
            credit = values.reindex(stamps).dropna()
            yield_change = frame["yield_change"].reindex(credit.index).dropna()
            inferred = market_quads(credit.loc[yield_change.index], yield_change)
            errors = (credit - reported).dropna().abs()
            variants.append(dict(label=label, error=_number(errors.mean()), quotes=len(errors),
                                 hits=int(inferred.eq(quads.reindex(inferred.index)).sum()), compared=len(inferred)))

    return dict(rows=rows, matches=matches, variants=variants)


def build_report(prices, fred):
    histories = market_histories(prices, fred)
    close = _clean(prices.get(("Close", "^GSPC")))
    close = close[close > 0]
    daily = {name: _next_session(payload[0], close.index) for name, payload in histories.items()
             if payload is not None}
    main = {name: frame.loc[TEST_START:] for name, frame in daily.items() if not frame.loc[TEST_START:].empty}
    test = None
    if main:
        common_dates = next(iter(main.values())).index
        for frame in main.values():
            common_dates = common_dates.intersection(frame.index)
        if len(common_dates) > 1:
            test = _evaluate({name: frame.loc[common_dates] for name, frame in main.items()}, close, True)
    earlier = {}
    for name, frame in daily.items():
        sample = frame.loc[EARLIER_START:"2012-12-31"]
        if len(sample) > 1:
            earlier[name] = _evaluate({name: sample}, close, False)
    return dict(test=test, earlier=earlier, published=_published_audit(histories, prices, fred),
                warning_sessions=WARNING_SESSIONS)
