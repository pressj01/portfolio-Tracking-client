"""Distributions the user marked as one-time, so they are never projected forward.

special_distributions.py catches a one-off payment on its own, but only
against a run of regular payments to compare it with. A fund whose only
payment on record is a large year-end distribution (BEGS paid $10.98 a share
in December 2025 and nothing else) has no such run: it reads as an annual
payer, and every forward figure annualized that single payment into a
~60% "yield".

The user settles it on the Holdings screen. The flag belongs to the fund, not
an account: one row per ticker here, kept apart from all_account_info so a
sale, re-import or new account never drops it.

While a ticker is flagged:
- its forward income (estimated annual and monthly income, yield on cost,
  current yield) is 0 in every account. A trigger on
  all_account_info enforces it, so the many refresh and import paths that
  write those columns cannot put the projection back, and every screen that
  reads them (Dashboard, Dividend Analysis, Holdings, projections, grades)
  agrees;
- the dividend calendar and upcoming-income lists no longer project another
  payment after the flagged one; a newly declared distribution still shows;
- income already received (this month's, YTD, total received, payment
  records) is untouched: the money was paid. current_month_income is what was
  paid so far this month, so it is not forward income.
"""

import datetime
import re

TABLE = "one_time_distributions"

# Columns that project income forward. Received income (including
# current_month_income, this month's payments so far) is never touched.
FORWARD_INCOME_COLUMNS = (
    "estim_payment_per_year",
    "approx_monthly_income",
    "annual_yield_on_cost",
    "current_annual_yield",
)

_FLAGGED = (
    f"EXISTS (SELECT 1 FROM {TABLE} o WHERE o.ticker = UPPER(NEW.ticker))"
)
_HAS_FORWARD_INCOME = " OR ".join(
    f"IFNULL(NEW.{col}, 0) != 0" for col in FORWARD_INCOME_COLUMNS
)
_ZERO_FORWARD_INCOME = ", ".join(f"{col} = 0" for col in FORWARD_INCOME_COLUMNS)


def _zeroed_columns(trigger_sql):
    """The columns a stored trigger's UPDATE ... SET clause zeroes."""
    match = re.search(r"\bSET\s+(.*?)\s+WHERE\b", trigger_sql, re.IGNORECASE | re.DOTALL)
    if not match:
        return set()
    return {part.split("=")[0].strip() for part in match.group(1).split(",")}


def ensure_schema(conn):
    """Create the flag table and the triggers that hold flagged income at 0."""
    # Read pages call this too: when everything exists, only read, so they
    # never wait on SQLite's single writer.
    existing = {
        row[0]: row[1] or "" for row in conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE name = ? OR name LIKE ?",
            (TABLE, "trg_one_time_distribution_after_%"),
        )
    }
    triggers = [f"trg_one_time_distribution_after_{e}" for e in ("insert", "update")]
    # A trigger from an older release zeroed a different set of columns (the
    # first one also wiped current_month_income, money already received).
    stale = [
        name for name in triggers
        if name in existing and _zeroed_columns(existing[name]) != set(FORWARD_INCOME_COLUMNS)
    ]
    if TABLE in existing and not stale and all(name in existing for name in triggers):
        return
    for name in stale:
        conn.execute(f"DROP TRIGGER IF EXISTS {name}")
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {TABLE} (
            ticker     TEXT PRIMARY KEY,
            ex_date    TEXT,
            amount     REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(all_account_info)")}
    if not set(FORWARD_INCOME_COLUMNS) <= cols:
        return  # an older schema still being migrated; the next startup adds them
    for event in ("INSERT", "UPDATE"):
        conn.execute(f"""
            CREATE TRIGGER IF NOT EXISTS trg_one_time_distribution_after_{event.lower()}
            AFTER {event} ON all_account_info
            WHEN ({_HAS_FORWARD_INCOME}) AND {_FLAGGED}
            BEGIN
                UPDATE all_account_info SET {_ZERO_FORWARD_INCOME}
                 WHERE rowid = NEW.rowid;
            END
        """)


def flagged(conn):
    """{ticker: {"ex_date": ISO date or None, "amount": float or None}}."""
    try:
        rows = conn.execute(f"SELECT ticker, ex_date, amount FROM {TABLE}").fetchall()
    except Exception:
        return {}
    return {
        str(row[0]).upper(): {"ex_date": row[1], "amount": row[2]}
        for row in rows
    }


def set_flag(conn, ticker, one_time, ex_date=None, amount=None):
    """Mark or clear a ticker. Marking zeroes its forward income at once."""
    ticker = str(ticker or "").strip().upper()
    ensure_schema(conn)
    if one_time:
        conn.execute(
            f"""INSERT INTO {TABLE} (ticker, ex_date, amount, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(ticker) DO UPDATE SET
                    ex_date = excluded.ex_date, amount = excluded.amount""",
            (ticker, ex_date, amount, datetime.datetime.now().isoformat(timespec="seconds")),
        )
        conn.execute(
            f"UPDATE all_account_info SET {_ZERO_FORWARD_INCOME} WHERE UPPER(ticker) = ?",
            (ticker,),
        )
    else:
        conn.execute(f"DELETE FROM {TABLE} WHERE ticker = ?", (ticker,))


def drop_projected_events(events, flags):
    """Calendar events without projections of a flagged ticker's next payment.

    A projection is any event after the flagged payment whose amount is an
    estimate. A distribution the fund has actually declared since (its amount
    is not estimated) stays, as does the flagged payment itself.
    """
    if not flags:
        return events
    kept = []
    for event in events:
        flag = flags.get(str(event.get("ticker") or "").upper())
        if flag is not None:
            event_date = str(event.get("date") or "")[:10]
            after = not flag.get("ex_date") or event_date > str(flag["ex_date"])[:10]
            if after and event.get("amount_estimated", True):
                continue
        kept.append(event)
    return kept
