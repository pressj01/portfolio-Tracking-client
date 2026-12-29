"""Calendar-month reporting using stored valuations and account ledgers."""
import json
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from math import prod

import income_forecasts
from market_calendar import is_nyse_trading_day

# Share replay can leave a few leftover units from rounding. Treat those as flat.
SHARE_EPSILON = 1e-7


def window(month, today):
    first = date.fromisoformat(month + "-01")
    if first.year < 1900 or first > today or first.isoformat()[:7] != month:
        raise ValueError("Invalid report month")
    last = income_forecasts._end(first)
    return first, min(last, today)


def close_date(day):
    while not is_nyse_trading_day(day.isoformat()):
        day -= timedelta(days=1)
    return day.isoformat()


def performance(history, first, last, gaps, to_date=False):
    """Link returns using end-of-day flows, as in the account performance chart.

    ``to_date`` is for the month in progress: today's close is not recorded
    until after the market closes, so the latest valuation so far ends the
    period instead of leaving every figure blank until then.
    """
    start = close_date(first - timedelta(days=1))
    end = close_date(last)
    points = [p for p in history if start <= p["date"] <= end]
    if to_date and points and start < points[-1]["date"] < end:
        end = points[-1]["date"]
    opening = points[0]["value"] if points and points[0]["date"] == start else None
    closing = points[-1]["value"] if points and points[-1]["date"] == end and end > start else None
    result = dict(start=start, end=end, opening=opening, closing=closing, gaps=bool(gaps),
                  gain=None, return_pct=None, drawdown=None, observations=len(points))
    if opening is None or closing is None or gaps:
        return result
    result["gain"] = round(points[-1]["total_return_value"] - points[0]["total_return_value"], 2)
    if any(p["value"] <= 0 for p in points[:-1]):
        return result
    factors = [1 + (b["total_return_value"] - a["total_return_value"]) / a["value"]
               for a, b in zip(points, points[1:])]
    if min(factors) < 0:
        return result
    result["return_pct"] = round((prod(factors) - 1) * 100, 4)
    if len(points) >= 3:
        level = peak = 1.0
        worst = 0.0
        for factor in factors:
            level *= factor
            peak = max(level, peak)
            worst = min(worst, level / peak - 1)
        result["drawdown"] = round(worst * 100, 4)
    return result


def income(conn, ids, first, last, covers):
    """Keep full-month receipts even when the only frozen forecast is partial."""
    month = first.isoformat()[:7]
    saved = conn.execute(
        "SELECT captured_on, payments FROM income_forecasts WHERE account_ids=? AND month=?",
        (income_forecasts._scope(ids), month)).fetchone()
    start = max(first, date.fromisoformat(saved[0]) + timedelta(days=1)) if saved else first
    marks = ",".join("?" for _ in ids)
    spans = defaultdict(list)
    for pid, a, b in conn.execute(
            f"SELECT profile_id,start_date,end_date FROM account_activity_coverage WHERE profile_id IN ({marks})",
            ids):
        spans[pid].append((a, b))
    totals = defaultdict(int)
    matched = set()
    comparable = 0
    for pid, ticker, day, value, source, a, b in conn.execute(
            f"""SELECT profile_id, UPPER(TRIM(ticker)), payment_date, amount, source,
                       coverage_start_date, coverage_end_date FROM dividend_payments
                WHERE profile_id IN ({marks}) AND payment_date BETWEEN ? AND ?""",
            [*ids, first.isoformat(), last.isoformat()]):
        source = (source or "").strip().lower()
        if source in income_forecasts.ESTIMATE_SOURCES or "estimate" in source:
            continue
        if a and b:
            spans[pid].append((a, b))
        cents = round(value * 100)
        totals[ticker] += cents
        if day >= start.isoformat():
            comparable += cents
            matched.add(ticker)
    covered = bool(ids) and all(covers(spans[pid], first, last) for pid in ids)
    payments = json.loads(saved[1]) if saved else []
    due = {ticker for ticker, day, amount in payments if day <= last.isoformat() and amount > 0}
    return dict(received=sum(totals.values()) / 100 if totals or covered else None,
                tickers={k: v / 100 for k, v in totals.items()},
                covered=covered, missing=sorted(due - matched),
                expected=sum(row[2] for row in payments) / 100 if saved else None,
                captured=saved[0] if saved else None, forecast_start=start.isoformat(),
                comparable=comparable / 100 if saved and start <= last and (totals or covered) else None)


def _session_on_or_before(market, day):
    index = bisect_right(market.days, day)
    return market.days[index - 1] if index else None


def price_contribution(accounts, payload, start, end):
    """Change in marked position value less net purchases, before distributions."""
    from drip_ledger import Market
    from income_changes import _share_changes
    market = Market(payload)
    opening, changes, inferred = _share_changes(accounts, market, start, end)
    if opening < SHARE_EPSILON:
        opening = 0.0
    if not opening and not changes:
        return None
    sessions = {d.isoformat() for d in market.days}
    if opening and close_date(start) not in sessions:
        return None
    cost = opening * (market.close_on_or_before(start) or 0)
    shares = opening
    for day, trades in changes.items():
        for trade in trades:
            price = trade.get("price")
            if not price or trade.get("adjustment"):
                price = market.close_on_or_before(day)
                inferred = True
            if not price:
                return None
            shares += trade["signed"]
            cost += trade["signed"] * price
    if abs(shares) < SHARE_EPSILON:
        shares = 0.0
    if shares > SHARE_EPSILON:
        # Use the latest close on or before the report end. Thinly traded
        # symbols, and the month in progress, often lack that exact session.
        end_day = _session_on_or_before(market, end)
        if end_day is None or end_day.isoformat() < close_date(start):
            return None
    return {"price_gain": round(shares * (market.close_on_or_before(end) or 0) - cost, 2),
            "estimated": inferred}
