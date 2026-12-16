"""Original calendar forecasts and the ledger entries that can verify them."""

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


def missing_months(conn, ids, today):
    tomorrow = today + timedelta(days=1)
    next_month = _end(today) + timedelta(days=1)
    wanted = {d.strftime("%Y-%m") for d in (tomorrow, next_month)}
    saved = conn.execute(
        "SELECT month FROM income_forecasts WHERE account_ids = ? AND month >= ?",
        (_scope(ids), min(wanted)),
    )
    return wanted.difference(row[0] for row in saved)


def capture(conn, ids, today, projections):
    """First nonempty forecast wins, even when two views load concurrently."""
    pending = missing_months(conn, ids, today)
    if not pending or not ids:
        return
    months = defaultdict(list)
    for row in projections:
        day = row["calendar_pay_date"]
        ticker = row["ticker"].strip().upper()
        amount = float(row.get("payment_income") or 0)
        if (day[:7] in pending and day > today.isoformat() and ticker
                and not row.get("calendar_recorded") and isfinite(amount) and amount > 0):
            months[day[:7]].append([ticker, day, round(amount * 100)])
    for month, payments in months.items():
        conn.execute(
            """INSERT INTO income_forecasts (account_ids, month, captured_on, payments)
               VALUES (?, ?, ?, ?) ON CONFLICT(account_ids, month) DO NOTHING""",
            (_scope(ids), month, today.isoformat(), json.dumps(sorted(payments))),
        )


def report(conn, ids, today, covers_window):
    snapshots = conn.execute(
        """SELECT month, captured_on, payments FROM income_forecasts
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
    saved = {month: (captured, payments) for month, captured, payments in snapshots}
    for month in sorted(saved.keys() | actuals.keys(), reverse=True):
        captured, payments = saved.get(month, (None, "[]"))
        month_start = date.fromisoformat(month + "-01")
        start = max(month_start, date.fromisoformat(captured) + timedelta(days=1)) if captured else month_start
        end = _end(month_start)
        gaps = []
        if captured and today > end:
            gaps = [names.get(pid, str(pid)) for pid in ids
                    if not covers_window(coverage[pid], start, end)]
        status = ("untracked" if not captured else "upcoming" if today < start else "open" if today <= end
                  else "incomplete" if gaps else "complete")
        rows = defaultdict(lambda: {"expected": [], "received": []})
        for ticker, day, cents in json.loads(payments):
            rows[ticker]["expected"].append([day, cents])
        for ticker, day, cents in actuals[month]:
            if day >= start.isoformat():
                rows[ticker]["received"].append([day, cents])
        for ticker, row in rows.items():
            row.update(ticker=ticker, provider=providers.get(ticker),
                       trades=[t for t in trades[ticker] if captured < t[0] <= end.isoformat()] if captured else [])
        result["months"].append({
            "month": month, "captured": captured, "start": start.isoformat(), "end": end.isoformat(),
            "partial": start != month_start, "status": status, "gaps": gaps, "rows": list(rows.values()),
        })
    return result
