"""Original calendar and trailing-rate forecasts, and the ledger that can verify them."""

import calendar
import json
from collections import defaultdict
from datetime import date, timedelta
from math import isfinite

from distribution_analysis import ESTIMATE_SOURCES


def _scope(ids):
    # An Owner view and an aggregate of the same accounts have the same
    # calendar. A change in membership starts a different history.
    return ",".join(map(str, sorted(set(ids))))


def _end(day):
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def _shift(month, n):
    total = int(month[:4]) * 12 + int(month[5:7]) - 1 + n
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def valid_month(value):
    try:
        return date.fromisoformat(str(value) + "-01").strftime("%Y-%m") == value
    except ValueError:
        return False


# A silent stretch counts as missing records only after this many paying
# months, and only when the account pays again within this many months.
QUIET_AFTER = 3
QUIET_LONGEST = 12
REASONS = {
    "marked": "marked as missing",
    "reinvested": "reinvestments recorded without matching dividends",
    "silent": "no dividends recorded between paying months",
}


def income_gaps(conn, ids, today):
    """{month: {profile_id: reason}} for finished months whose dividend
    records look missing or partial. Users mark ranges; two signs are found:

    reinvested  DRIP buys worth at least twice the dividends recorded across
                that month and the one before (a buy can settle a month late).
    silent      no dividends at all for up to a year after an account paid
                in each of the three months before, with payments resuming.
    """
    gaps = defaultdict(dict)
    if not ids:
        return gaps
    marks = ",".join("?" for _ in ids)
    sources = ",".join("?" for _ in ESTIMATE_SOURCES)
    last = _shift(today.strftime("%Y-%m"), -1)
    paid = defaultdict(dict)
    for pid, month, amount in conn.execute(
        f"""SELECT profile_id, substr(payment_date, 1, 7), SUM(amount) FROM dividend_payments
            WHERE profile_id IN ({marks}) AND payment_date <= ?
              AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({sources})
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
            GROUP BY 1, 2""",
        [*ids, today.isoformat(), *ESTIMATE_SOURCES],
    ):
        if valid_month(month) and amount and amount > 0:
            paid[pid][month] = amount
    reinvested = defaultdict(dict)
    for pid, month, value in conn.execute(
        f"""SELECT profile_id, substr(transaction_date, 1, 7), SUM(shares * price_per_share)
            FROM transactions WHERE profile_id IN ({marks}) AND UPPER(transaction_type) = 'BUY'
              AND shares > 0 AND price_per_share > 0 AND transaction_date <= ?
              AND (notes LIKE '%[DRIP]%' OR LOWER(COALESCE(notes, '')) LIKE '%reinvest%')
            GROUP BY 1, 2""",
        [*ids, today.isoformat()],
    ):
        if valid_month(month):
            reinvested[pid][month] = value

    for pid in ids:
        cash = paid[pid]
        drip = reinvested[pid]
        for month, value in drip.items():
            before = _shift(month, -1)
            if month <= last and cash.get(month, 0) + cash.get(before, 0) < (value + drip.get(before, 0)) / 2:
                gaps[month][pid] = "reinvested"
        if not cash:
            continue
        month, latest = min(cash), max(cash)
        while month < latest:
            if month in cash:
                month = _shift(month, 1)
                continue
            run = []
            while month < latest and month not in cash:
                run.append(month)
                month = _shift(month, 1)
            if len(run) <= QUIET_LONGEST and all(_shift(run[0], -k) in cash for k in range(1, QUIET_AFTER + 1)):
                for quiet in run:
                    gaps[quiet].setdefault(pid, "silent")

    for pid, start, end in conn.execute(
        f"SELECT profile_id, start_month, end_month FROM income_record_gaps WHERE profile_id IN ({marks})", ids
    ):
        if not (valid_month(start) and valid_month(end)):
            continue
        month = start
        while month <= min(end, last):
            gaps[month][pid] = "marked"
            month = _shift(month, 1)
    return gaps


def gap_ranges(gaps, names):
    """Collapse consecutive months with the same account and reason."""
    ranges = []
    for month in sorted(gaps):
        for pid, reason in sorted(gaps[month].items()):
            match = next((r for r in ranges if r["profile_id"] == pid and r["reason"] == reason
                          and _shift(r["end_month"], 1) == month), None)
            if match:
                match["end_month"] = month
            else:
                ranges.append({"profile_id": pid, "account": names.get(pid, str(pid)), "reason": reason,
                               "start_month": month, "end_month": month})
    return ranges


def missing_months(conn, ids, today):
    tomorrow = today + timedelta(days=1)
    next_month = _end(today) + timedelta(days=1)
    wanted = {d.strftime("%Y-%m") for d in (tomorrow, next_month)}
    saved = conn.execute(
        "SELECT month FROM income_forecasts WHERE account_ids = ? AND month >= ?",
        (_scope(ids), min(wanted)),
    )
    return wanted.difference(row[0] for row in saved)


def missing_trailing(conn, ids, today):
    """Saved months that still need a trailing-rate snapshot, while they can be scored."""
    if not ids:
        return set()
    pending = set()
    for month, trailing in conn.execute(
        "SELECT month, trailing FROM income_forecasts WHERE account_ids = ?",
        (_scope(ids),),
    ):
        if trailing is None and valid_month(month) and _end(date.fromisoformat(month + "-01")) >= today:
            pending.add(month)
    return pending


def trailing_rates(holdings):
    """Each ticker's trailing-year monthly income, in cents.

    This is the old Dashboard estimate: annual income / 12. It is a typical
    month, not a list of pay dates, so a quarterly fund contributes every month.
    """
    amounts = defaultdict(int)
    for holding in holdings or []:
        ticker = str(holding.get("ticker") or "").strip().upper()
        try:
            monthly = float(holding.get("annual_income") or 0) / 12
        except (TypeError, ValueError):
            continue
        if ticker and isfinite(monthly) and monthly > 0:
            amounts[ticker] += round(monthly * 100)
    return [[ticker, cents] for ticker, cents in sorted(amounts.items()) if cents > 0]


def capture(conn, ids, today, projections, holdings=None):
    """First nonempty forecast wins, even when two views load concurrently.

    When holdings are supplied, the same capture also freezes the trailing-year
    monthly rate. A month saved before that rate was stored can still receive
    it until the month ends; the first trailing snapshot then wins.
    """
    if not ids:
        return
    pending = missing_months(conn, ids, today)
    months = defaultdict(list)
    for row in projections or []:
        day = row["calendar_pay_date"]
        ticker = row["ticker"].strip().upper()
        amount = float(row.get("payment_income") or 0)
        if (day[:7] in pending and day > today.isoformat() and ticker
                and not row.get("calendar_recorded") and isfinite(amount) and amount > 0):
            months[day[:7]].append([ticker, day, round(amount * 100)])
    snapshot = json.dumps(trailing_rates(holdings)) if holdings is not None else None
    captured = today.isoformat()
    for month, payments in months.items():
        conn.execute(
            """INSERT INTO income_forecasts
                   (account_ids, month, captured_on, payments, trailing, trailing_captured_on)
               VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(account_ids, month) DO NOTHING""",
            (_scope(ids), month, captured, json.dumps(sorted(payments)), snapshot,
             captured if snapshot is not None else None),
        )
    if snapshot is None:
        return
    for month in missing_trailing(conn, ids, today):
        conn.execute(
            """UPDATE income_forecasts
               SET trailing = ?, trailing_captured_on = ?
               WHERE account_ids = ? AND month = ? AND trailing IS NULL""",
            (snapshot, captured, _scope(ids), month),
        )


def report(conn, ids, today, covers_window):
    snapshots = conn.execute(
        """SELECT month, captured_on, payments, trailing, trailing_captured_on
           FROM income_forecasts
           WHERE account_ids = ? ORDER BY month DESC""", (_scope(ids),)
    ).fetchall()
    result = {"as_of": today.isoformat(), "months": []}
    if not ids:
        return result

    marks = ",".join("?" for _ in ids)
    sources = ",".join("?" for _ in ESTIMATE_SOURCES)
    first = snapshots[-1][1] if snapshots else today.isoformat()
    coverage = defaultdict(list)
    actuals = defaultdict(list)
    for pid, start, end in conn.execute(
        f"""SELECT profile_id, start_date, end_date FROM account_activity_coverage
            WHERE profile_id IN ({marks}) AND end_date > ?""", [*ids, first]
    ):
        coverage[pid].append((start, end))
    for pid, ticker, day, amount, start, end in conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)), payment_date, amount,
                   coverage_start_date, coverage_end_date FROM dividend_payments
            WHERE profile_id IN ({marks}) AND payment_date <= ?
              AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({sources})
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
            ORDER BY payment_date""",
        [*ids, today.isoformat(), *ESTIMATE_SOURCES],
    ):
        try:
            day = date.fromisoformat(day[:10]).isoformat()
        except (TypeError, ValueError):
            continue
        if day < "1900-01-01":
            continue
        if start and end and end > first:
            coverage[pid].append((start, end))
        actuals[day[:7]].append((ticker, day, round(amount * 100)))
    trades = defaultdict(list)
    for ticker, day, kind, shares in conn.execute(
        f"""SELECT UPPER(TRIM(ticker)), transaction_date, UPPER(transaction_type), shares
            FROM transactions WHERE profile_id IN ({marks}) AND transaction_date > ?
              AND transaction_date <= ? AND UPPER(transaction_type) IN ('BUY','SELL')
            ORDER BY transaction_date""", [*ids, first, today.isoformat()]
    ):
        trades[ticker].append([day, kind, shares])

    names = dict(conn.execute(f"SELECT id, name FROM profiles WHERE id IN ({marks})", ids))
    providers = dict(conn.execute("""
        SELECT UPPER(TRIM(f.symbol)), MIN(p.provider)
        FROM etf_provider_funds f JOIN etf_providers p ON p.id = f.provider_id
        GROUP BY 1 HAVING COUNT(DISTINCT p.id) = 1
    """))
    saved = {month: (captured, payments, trailing, trailing_on)
             for month, captured, payments, trailing, trailing_on in snapshots}
    missing = income_gaps(conn, ids, today)
    for month in sorted(saved.keys() | actuals.keys(), reverse=True):
        captured, payments, trailing, trailing_on = saved.get(month, (None, "[]", None, None))
        month_start = date.fromisoformat(month + "-01")
        start = max(month_start, date.fromisoformat(captured) + timedelta(days=1)) if captured else month_start
        end = _end(month_start)
        gaps = []
        if captured and today > end:
            gaps = [names.get(pid, str(pid)) for pid in ids
                    if not covers_window(coverage[pid], start, end)]
        # A month with missing dividend records can be neither scored nor
        # used to estimate a later month.
        income = [{"account": names.get(pid, str(pid)), "reason": REASONS[reason]}
                  for pid, reason in sorted(missing.get(month, {}).items())] if today > end else []
        gaps += [g["account"] for g in income if g["account"] not in gaps]
        status = ("incomplete" if income else "untracked" if not captured else "upcoming" if today < start
                  else "open" if today <= end else "incomplete" if gaps else "complete")
        rows = defaultdict(lambda: {"expected": [], "received": []})
        for ticker, day, cents in json.loads(payments):
            rows[ticker]["expected"].append([day, cents])
        trailing_rates_saved = None
        if trailing is not None:
            trailing_rates_saved = {ticker: cents for ticker, cents in json.loads(trailing)}
            for ticker, cents in trailing_rates_saved.items():
                rows[ticker]["trailing"] = cents
        for ticker, day, cents in actuals[month]:
            if day >= start.isoformat():
                rows[ticker]["received"].append([day, cents])
        for ticker, row in rows.items():
            row.update(ticker=ticker, provider=providers.get(ticker),
                       trades=[t for t in trades[ticker] if captured < t[0] <= end.isoformat()] if captured else [])
            if trailing_rates_saved is not None:
                row.setdefault("trailing", 0)
        result["months"].append({
            "month": month, "captured": captured, "start": start.isoformat(), "end": end.isoformat(),
            "partial": start != month_start, "status": status, "gaps": gaps, "income_gaps": income,
            "trailing_captured": trailing_on, "rows": list(rows.values()),
        })
    return result
