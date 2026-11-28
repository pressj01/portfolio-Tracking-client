"""Find gaps in a portfolio's imported transaction and dividend records.

Broker exports cover a date range, and a missed export leaves a hole nothing
else reports: the holdings still come from the positions file, so the account
looks complete while a year of dividends and sales is absent. This reads what
is on file and lists:

* months with no transactions and no broker dividends at all, between the
  first record and the last complete month;
* for each held dividend payer, stretches between two broker payments longer
  than its frequency allows, payments overdue since the last one, and payers
  with no broker payment on file at all;
* estimated payments a price refresh recorded that no broker import has
  replaced yet;
* distributions a broker import stored as account activity rather than as
  dividends (Schwab's "Return Of Capital", for example), which count as paid
  here but are missing from dividend history.

Only broker payments count as on file; estimates are listed separately.
"""

import datetime

# Days between payments for each stored frequency code, on the same day
# lengths as app.py's other frequency maps. Daily payers ("D") are left out:
# a missed day is not a records gap worth listing.
FREQUENCY_DAYS = {
    "W": 7.0, "52": 7.0, "BW": 14.0, "SM": 15.22, "M": 30.44, "Q": 91.25, "SA": 182.5, "A": 365.0,
}
# A stretch longer than this many periods between payments is a gap: monthly
# payers wander a few days either side of the month, so 1.6 periods allows a
# late payment while still catching one that never arrived.
GAP_PERIODS = 1.6
# Brokers post a payment a few days late, and imports run behind that.
IMPORT_GRACE_DAYS = 10
# Fewer shares than this is a closed position (fractional DRIP leftovers).
_CLOSED_SHARES = 0.001


class _ShareHistory:
    """Shares held on any date, replayed backwards from today's count.

    A position sold out and bought back owes no dividends in between, and a
    stretch without payments there is not a gap. Replaying from the broker's
    current count keeps this right even when history starts after the
    position was opened.
    """

    def __init__(self, current, trades):
        self.current = float(current or 0)
        self.trades = sorted(trades)  # (date, signed shares)

    def shares_on(self, day):
        return self.current - sum(delta for when, delta in self.trades if when > day)

    def held_on(self, day):
        shares = self.shares_on(day)
        # A negative count means the history is incomplete; assume held.
        return shares > _CLOSED_SHARES or shares < -_CLOSED_SHARES

    def held_since(self):
        """When the current run of ownership began, or None if before history."""
        shares = self.current - sum(delta for _when, delta in self.trades)
        since = None
        for when, delta in self.trades:
            was_closed = abs(shares) <= _CLOSED_SHARES
            shares += delta
            if was_closed and shares > _CLOSED_SHARES:
                since = when
        return since


def _as_date(value):
    try:
        return datetime.date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _month_start(day):
    return day.replace(day=1)


def _next_month(day):
    return (day.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)


def _month_runs(months):
    """Group sorted month-start dates into consecutive (first, last) runs."""
    runs = []
    for month in months:
        if runs and _next_month(runs[-1][1]) == month:
            runs[-1][1] = month
        else:
            runs.append([month, month])
    return [(first, last) for first, last in runs]


def _months_between(first, last):
    return (last.year - first.year) * 12 + last.month - first.month + 1


def check_portfolio(conn, profile_id, today, estimate_sources):
    """Gaps in one portfolio's records, as plain dicts ready for JSON."""
    estimate_sources = {str(s).lower() for s in estimate_sources}
    txn_dates = [
        day for day in (
            _as_date(row[0]) for row in conn.execute(
                "SELECT transaction_date FROM transactions WHERE profile_id = ?", (profile_id,),
            )
        ) if day
    ]
    actual, estimates = {}, []
    for ticker, paid_on, amount, source in conn.execute(
        "SELECT ticker, payment_date, amount, source FROM dividend_payments WHERE profile_id = ?",
        (profile_id,),
    ):
        day = _as_date(paid_on)
        if not day:
            continue
        if str(source or "").lower() in estimate_sources:
            estimates.append({"ticker": ticker, "payment_date": day.isoformat(),
                              "amount": round(float(amount or 0), 2)})
        elif (amount or 0) > 0:
            paid = actual.setdefault(str(ticker or "").upper(), {})
            paid[day] = paid.get(day, 0.0) + float(amount)

    dividend_count = sum(len(days) for days in actual.values())

    # Cash distributions an import kept as account activity. The money arrived,
    # so they close gaps, but dividend history does not include them.
    other = {}
    for ticker, paid_on, amount, kind in conn.execute(
        """SELECT ticker, activity_date, amount, raw_type FROM account_activity
            WHERE profile_id = ? AND activity_type = 'DISTRIBUTION'
              AND ticker IS NOT NULL AND ticker != '' AND amount > 0""",
        (profile_id,),
    ):
        day = _as_date(paid_on)
        if not day:
            continue
        symbol = str(ticker).upper()
        paid = actual.setdefault(symbol, {})
        paid[day] = paid.get(day, 0.0) + float(amount)
        entry = other.setdefault(symbol, {"ticker": symbol, "payments": 0, "total": 0.0, "kinds": set(),
                                          "first": day, "last": day})
        entry["payments"] += 1
        entry["total"] += float(amount)
        entry["kinds"].add(str(kind or "Distribution"))
        entry["first"], entry["last"] = min(entry["first"], day), max(entry["last"], day)

    result = {
        "profile_id": profile_id,
        "transactions": len(txn_dates),
        "dividends": dividend_count,
        "first_record": None,
        "last_record": None,
        "no_history": False,
        "empty_months": [],
        "dividend_gaps": [],
        "overdue": [],
        "never_paid": [],
        "estimates": sorted(estimates, key=lambda e: (e["payment_date"], e["ticker"])),
        "other_distributions": [
            {**entry, "total": round(entry["total"], 2), "kinds": sorted(entry["kinds"]),
             "first": entry["first"].isoformat(), "last": entry["last"].isoformat()}
            for entry in sorted(other.values(), key=lambda e: e["ticker"])
        ],
    }
    every_day = txn_dates + [day for days in actual.values() for day in days]
    if not every_day:
        result["no_history"] = True
        result["issues"] = len(result["estimates"])
        return result
    result["first_record"] = min(every_day).isoformat()
    result["last_record"] = max(every_day).isoformat()

    holdings = conn.execute(
        """SELECT ticker, div_frequency, div, estim_payment_per_year, purchase_date, quantity
             FROM all_account_info WHERE profile_id = ? AND quantity > 0""",
        (profile_id,),
    ).fetchall()
    trades = {}
    for ticker, kind, when, shares in conn.execute(
        """SELECT ticker, transaction_type, transaction_date, shares FROM transactions
            WHERE profile_id = ? AND transaction_type IN ('BUY', 'SELL')""",
        (profile_id,),
    ):
        day = _as_date(when)
        if day:
            sign = 1 if kind == "BUY" else -1
            trades.setdefault(str(ticker or "").upper(), []).append((day, sign * abs(float(shares or 0))))
    for ticker, frequency, per_share, yearly, purchased, quantity in holdings:
        ticker = str(ticker or "").upper()
        code = str(frequency or "").strip().upper()
        period = FREQUENCY_DAYS.get(code)
        if not period:
            continue
        paid = actual.get(ticker, {})
        pays = sorted(paid)
        paying = (per_share or 0) > 0 or (yearly or 0) > 0
        allowed = period * GAP_PERIODS
        history = _ShareHistory(quantity, trades.get(ticker, ()))
        per_share_paid = {}
        for day in pays:
            shares = history.shares_on(day)
            if shares > _CLOSED_SHARES:
                per_share_paid[day] = paid[day] / shares
        usual = sorted(per_share_paid.values())[len(per_share_paid) // 2] if per_share_paid else None
        opened = history.held_since() or _as_date(purchased)
        if not pays:
            if paying and (opened is None or (today - opened).days > allowed + IMPORT_GRACE_DAYS):
                result["never_paid"].append({"ticker": ticker, "frequency": code,
                                             "held_since": opened.isoformat() if opened else None})
            continue
        for index, (before, after) in enumerate(zip(pays, pays[1:])):
            days = (after - before).days
            # Judge a stretch by the cadence the payer had then: CSWC paid
            # quarterly before switching to monthly, so its older quarterly
            # spacing is no gap. This only ever relaxes the check, so a payer
            # that now pays more often (STRC went daily) is not held to it.
            earlier = [(pays[i] - pays[i - 1]).days for i in range(max(1, index - 2), index + 1)]
            cadence = max(period, sorted(earlier)[len(earlier) // 2]) if len(earlier) >= 2 else period
            if days <= cadence * GAP_PERIODS:
                continue
            # A payment several times the usual size covers the whole stretch:
            # CSWC paid quarterly at three times its later monthly amount.
            spans = days / cadence
            closing = per_share_paid.get(after)
            if usual and closing and abs(closing / usual - spans) <= spans * 0.25:
                continue
            # Payments due between the two, counting only dates the position
            # was held; the last one stops short of the payment that arrived.
            due, step = [], 1
            while step * cadence <= days - cadence * 0.4:
                when = before + datetime.timedelta(days=round(step * cadence))
                if history.held_on(when):
                    due.append(when)
                step += 1
            if due:
                result["dividend_gaps"].append({
                    "ticker": ticker,
                    "frequency": code,
                    "last_before": before.isoformat(),
                    "next_after": after.isoformat(),
                    "missed": len(due),
                })
        since = max(pays[-1], opened) if opened else pays[-1]
        if paying and (today - since).days > allowed + IMPORT_GRACE_DAYS:
            result["overdue"].append({
                "ticker": ticker,
                "frequency": code,
                "last_payment": pays[-1].isoformat(),
                "expected_by": (pays[-1] + datetime.timedelta(days=round(period))).isoformat(),
            })

    # Months with nothing at all on file, through the last complete month.
    record_months = {_month_start(day) for day in every_day}
    month, last_complete = _month_start(min(every_day)), _month_start(_month_start(today) - datetime.timedelta(days=1))
    empty = []
    while month <= last_complete:
        if month not in record_months:
            empty.append(month)
        month = _next_month(month)
    for first, last in _month_runs(empty):
        end = _next_month(last)
        # A dividend gap spanning these months is the evidence that something
        # was paid and never imported; otherwise the account may just have
        # been quiet.
        overlapping = sorted({
            gap["ticker"] for gap in result["dividend_gaps"]
            if _as_date(gap["last_before"]) < end and _as_date(gap["next_after"]) >= first
        })
        result["empty_months"].append({
            "from": first.strftime("%Y-%m"),
            "to": last.strftime("%Y-%m"),
            "months": _months_between(first, last),
            "likely_missing": bool(overlapping),
            "tickers_with_gaps": overlapping,
        })

    result["dividend_gaps"].sort(key=lambda g: (g["last_before"], g["ticker"]))
    result["overdue"].sort(key=lambda g: (g["last_payment"], g["ticker"]))
    result["never_paid"].sort(key=lambda g: g["ticker"])
    result["issues"] = (
        sum(1 for run in result["empty_months"] if run["likely_missing"])
        + len(result["dividend_gaps"]) + len(result["overdue"])
        + len(result["never_paid"]) + len(result["estimates"])
        + len(result["other_distributions"])
    )
    return result
