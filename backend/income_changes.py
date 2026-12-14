"""Explain the change in monthly distribution income between two day ends."""

from collections import defaultdict
from datetime import date
from math import fsum

from distribution_analysis import analyze_distribution_market
from drip_ledger import Market, load_holdings_and_trades, to_todays_units
from model_distributions import STALE_PAYER_DAYS


EPSILON = 1e-7


def portfolio_positions(conn, ids, start, today):
    """Include closed positions, even ones sold *after* a historical end date."""
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    tickers = [r[0] for r in conn.execute(
        f"""SELECT UPPER(TRIM(ticker)) FROM all_account_info
            WHERE profile_id IN ({marks}) AND quantity > 0
            UNION SELECT UPPER(TRIM(ticker)) FROM transactions
            WHERE profile_id IN ({marks}) AND UPPER(transaction_type) = 'SELL'
              AND transaction_date > ? AND transaction_date <= ?""",
        [*ids, *ids, start.isoformat(), today.isoformat()],
    ) if r[0]]
    holdings, trades = load_holdings_and_trades(conn, ids, tickers, today)
    positions = defaultdict(list)
    for key in sorted(holdings.keys() | trades.keys()):
        positions[key[1]].append({**holdings.get(key, {}), "trades": trades.get(key, [])})
    return positions


def _share_changes(accounts, market, start, end):
    """Resolve split units and missing opening lots separately for each account."""
    opening = 0.0
    changes = defaultdict(list)
    inferred = False
    for account in accounts:
        quantity = float(account.get("quantity") or 0)
        trades = to_todays_units(account.get("trades", []), quantity, market)
        # A snapshot can predate the trade ledger. When the saved purchase date
        # explains the missing opening shares, place them on that day. Never
        # assign a previous, closed lot to the current lot's purchase date.
        gap = quantity - fsum(t["signed"] for t in trades)
        if gap > EPSILON and not account.get("model"):
            try:
                purchased = date.fromisoformat(str(account.get("purchase_date"))[:10])
            except ValueError:
                purchased = None
            if purchased and purchased > start and (not trades or purchased <= trades[0]["day"]):
                trades = [{"day": purchased, "signed": gap, "inferred": True}, *trades]
            inferred = True

        # Undo all later trades, including those after the requested end.
        # Check each day before aggregating so a second account cannot mask
        # an impossible negative holding in the first one.
        by_day = defaultdict(list)
        for trade in trades:
            if trade["day"] > start:
                by_day[trade["day"]].append(trade)
        for day in sorted(by_day, reverse=True):
            quantity -= fsum(t["signed"] for t in by_day[day])
            if quantity < -EPSILON:
                raise ValueError("Trade history implies negative shares. Check transactions and current holdings.")
            if day <= end:
                changes[day].extend(by_day[day])
        opening += max(0, quantity)
    return opening, changes, inferred


def analyze_ticker(ticker, accounts, market, start, end, today, frequency=None):
    """Reprice the shares held before each ex-date, then apply that day's trades.

    This ordering assigns the interaction between a rate change and a purchase
    exactly once. Each event changes either shares or rate, never both.
    """
    analysis = analyze_distribution_market(market, today, frequency)
    if analysis["status"] != "ok":
        return {"ticker": ticker, "status": analysis["status"], "message": analysis["message"]}
    # Only split ratios are needed for the trade replay.
    splits = Market({"splits": market.get("splits")})
    try:
        opening, trades, inferred = _share_changes(accounts, splits, start, end)
    except ValueError as exc:
        return {"ticker": ticker, "status": "unavailable", "message": str(exc)}
    if opening < EPSILON and not trades:
        return None

    payouts = {date.fromisoformat(p["date"]): p for p in analysis["events"]
               if not p["special"] and p["date"] <= end.isoformat()}
    if not payouts:
        return {"ticker": ticker, "status": "no_payouts", "message": "No regular payout by the end date."}
    if any(not p["payments_per_year"] for p in payouts.values()):
        return {"ticker": ticker, "status": "unavailable", "message": "Payment frequency is unknown."}
    if opening > EPSILON and analysis["history_start"] > start.isoformat() and not accounts[0].get("model"):
        return {"ticker": ticker, "status": "unavailable", "message": "Market history starts after the opening date."}

    def rate_on(day):
        if day is None:
            return 0.0
        payout = payouts[day]
        return payout["amount"] * payout["payments_per_year"] / 12

    previous = max((d for d in payouts if d <= start), default=None)
    rate = initial_rate = rate_on(previous)
    shares = opening
    impacts = defaultdict(float)
    events = []

    def record(day, kind, units, before, after, estimated=False):
        impact = units * (after - before)
        # A trade before the first payout still changes the share balance.
        if abs(impact) < 1e-10 and kind in ("raises", "cuts"):
            return
        impacts[kind] += impact
        events.append({"date": day.isoformat(), "kind": kind, "shares": units,
                       "before": before, "after": after, "impact": impact, "estimated": estimated})

    for day in sorted({d for d in payouts if d > start} | trades.keys() | {end}):
        if previous and (day - previous).days > STALE_PAYER_DAYS and (shares > EPSILON or day in trades):
            return {"ticker": ticker, "status": "unavailable", "message": "Regular payout history has a gap over 400 days."}
        if day in payouts:
            new_rate = rate_on(day)
            record(day, "raises" if new_rate > rate else "cuts", shares, rate, new_rate)
            rate, previous = new_rate, day
        for trade in trades.get(day, []):
            units = trade["signed"]
            if trade.get("adjustment"):
                kind = "adjustments"
            elif trade.get("drip"):
                kind = "drip"
            else:
                kind = "buys" if units > 0 else "sales"
            record(day, kind, units, 0, rate, trade.get("inferred", False))
            shares += units
        if abs(shares) < EPSILON:
            shares = 0.0
    if not any(impacts.values()) and not (opening * initial_rate or shares * rate):
        return None
    return {
        "ticker": ticker, "status": "ok", "inferred": inferred,
        "start_shares": opening, "end_shares": shares,
        "start_rate": initial_rate, "end_rate": rate,
        "start_income": opening * initial_rate, "end_income": shares * rate,
        "net": shares * rate - opening * initial_rate,
        "impacts": dict(impacts), "events": events,
    }
