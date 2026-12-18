"""Per-share payouts rebuilt from the user's recorded payments.

Market data (Yahoo/Tiingo) can take days or weeks to publish a distribution,
especially for a newly launched fund. A payment the user has imported is
evidence that it happened, so analysis that works from market history can
fill those gaps: cash received / shares held before the ex-date.
"""

from datetime import date, datetime, timedelta
from statistics import median

from distribution_analysis import ESTIMATE_SOURCES

# A recorded payout within this many days of a published one is the same
# payment (weekly funds pay seven days apart).
SAME_PAYMENT_DAYS = 3
# Cash/share above this share of the pre-ex close points to a share count the
# ledger has wrong, not a real payout.
LARGEST_PLAUSIBLE = 0.25


def _day(value):
    text = str(value or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%m/%d/%y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _weekday_before(day):
    day -= timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def recorded_payouts(conn, ticker, profile_ids, today=None):
    """[{date: ex-date, amount: cash per share, pay_date}] from confirmed payments.

    The ex-date comes from the payment itself, else from the schedule a refresh
    saved for that pay date, else the weekday before payment. Each account's
    cash is divided by the shares its trade ledger shows before the ex-date;
    the median across accounts resists one account's incomplete ledger.
    """
    today = today or date.today()
    ticker = str(ticker or "").strip().upper()
    ids = [int(pid) for pid in profile_ids or []]
    if not ticker or not ids:
        return []
    marks = ",".join("?" for _ in ids)
    sources = ",".join("?" for _ in ESTIMATE_SOURCES)
    payments = conn.execute(
        f"""SELECT profile_id, payment_date, SUM(amount), MAX(ex_date) FROM dividend_payments
            WHERE UPPER(TRIM(ticker)) = ? AND profile_id IN ({marks}) AND amount > 0
              AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({sources})
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
            GROUP BY profile_id, payment_date""",
        [ticker, *ids, *ESTIMATE_SOURCES],
    ).fetchall()
    if not payments:
        return []
    schedule = {}
    for pay, ex in conn.execute(
        f"""SELECT pay_date, ex_div_date FROM dividend_schedule_history
            WHERE UPPER(TRIM(ticker)) = ? AND profile_id IN ({marks})""", [ticker, *ids]
    ):
        pay_day, ex_day = _day(pay), _day(ex)
        if pay_day and ex_day and ex_day <= pay_day:
            schedule[pay_day] = ex_day
    trades = {}
    for pid, day, kind, shares in conn.execute(
        f"""SELECT profile_id, transaction_date, UPPER(transaction_type), shares FROM transactions
            WHERE UPPER(TRIM(ticker)) = ? AND profile_id IN ({marks}) AND shares > 0
              AND UPPER(transaction_type) IN ('BUY', 'SELL')""", [ticker, *ids]
    ):
        trade_day = _day(day)
        if trade_day:
            trades.setdefault(pid, []).append((trade_day, shares if kind == "BUY" else -shares))

    by_ex = {}
    for pid, pay, amount, ex in payments:
        pay_day = _day(pay)
        if not pay_day or pay_day > today:
            continue
        ex_day = _day(ex) or schedule.get(pay_day) or _weekday_before(pay_day)
        held = sum(change for day, change in trades.get(pid, []) if day < ex_day)
        if held > 1e-6:
            entry = by_ex.setdefault(ex_day, {"pay_date": pay_day, "per_share": []})
            entry["per_share"].append(amount / held)
    return [{"date": ex_day.isoformat(), "amount": round(median(entry["per_share"]), 6),
             "pay_date": entry["pay_date"].isoformat()}
            for ex_day, entry in sorted(by_ex.items())]


def with_recorded_payouts(market, recorded):
    """A copy of ``market`` with recorded payouts the provider has not published.

    Only payouts after the price history starts, after any split (recorded cash
    is on the shares of the day) and with a plausible size are added. The
    provider's own figures always win when both exist.
    """
    if not market or not recorded or not market.get("prices"):
        return market
    prices = sorted((_day(p.get("date")), p.get("close")) for p in market["prices"] if _day(p.get("date")))
    published = [_day(d.get("date")) for d in market.get("distributions") or []]
    splits = [_day(s.get("date")) for s in market.get("splits") or []]
    after = max([d for d in splits if d] or [date.min])
    added = []
    for payout in recorded:
        ex_day = _day(payout.get("date"))
        if not ex_day or ex_day <= after or not prices or ex_day <= prices[0][0]:
            continue
        if any(d and abs((d - ex_day).days) <= SAME_PAYMENT_DAYS for d in published):
            continue
        before = [close for day, close in prices if day < ex_day and close]
        if not before or payout["amount"] > before[-1] * LARGEST_PLAUSIBLE:
            continue
        added.append({"date": ex_day.isoformat(), "amount": payout["amount"], "source": "recorded"})
    if not added:
        return market
    merged = dict(market)
    merged["distributions"] = sorted([*(market.get("distributions") or []), *added], key=lambda d: d["date"])
    merged["recorded_distributions"] = added
    return merged
