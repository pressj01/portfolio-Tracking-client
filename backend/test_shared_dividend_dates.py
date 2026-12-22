"""Every account holding a fund shows the fund's latest dividend dates.

A price refresh only rewrites the accounts it refreshes, so accounts refreshed
less often kept older ex-dates: one fund showed three different ex-dates in
different accounts. The refresh now carries the latest dates to the others.

Made-up symbols and dates throughout.
"""

import datetime
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database

TODAY = datetime.date(2026, 12, 22)


def _db(rows):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    database.ensure_tables_exist(conn)
    for pid, ticker, ex, pay, freq, extra in rows:
        conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, ex_div_date, div_pay_date, div_frequency, "
            "div_frequency_locked, div_dates_manual_until) VALUES (?, ?, 10, ?, ?, ?, ?, ?)",
            (ticker, pid, ex, pay, freq, extra.get("locked", 0), extra.get("manual_until")),
        )
    return conn


def _dates(conn, ticker):
    return {
        row["profile_id"]: (row["ex_div_date"], row["div_pay_date"], row["div_frequency"])
        for row in conn.execute(
            "SELECT profile_id, ex_div_date, div_pay_date, div_frequency FROM all_account_info WHERE ticker = ?",
            (ticker,),
        )
    }


class ShareLatestDividendDatesTest(unittest.TestCase):
    def test_older_and_missing_dates_take_the_latest(self):
        conn = _db([
            (2, "AAAA", "01/15/27", "01/20/27", "M", {}),
            (3, "AAAA", "12/15/26", "12/19/26", "M", {}),
            (4, "AAAA", "09/15/26", "09/19/26", "Q", {}),
            (5, "AAAA", None, None, None, {}),
        ])
        updated = app_module._share_latest_dividend_dates(conn, TODAY)
        self.assertEqual(updated, {3, 4, 5})
        # Dates only: the frequency drives each holding's income estimates,
        # which only that account's refresh recomputes.
        self.assertEqual(_dates(conn, "AAAA"), {
            2: ("01/15/27", "01/20/27", "M"),
            3: ("01/15/27", "01/20/27", "M"),
            4: ("01/15/27", "01/20/27", "Q"),
            5: ("01/15/27", "01/20/27", None),
        })
        # The replaced schedules are kept for imports that arrive later.
        self.assertEqual(
            [tuple(r) for r in conn.execute(
                "SELECT profile_id, ex_div_date, pay_date, frequency, source FROM dividend_schedule_history "
                "WHERE ticker = 'AAAA' ORDER BY profile_id")],
            [(3, "12/15/26", "12/19/26", "M", "shared"), (4, "09/15/26", "09/19/26", "Q", "shared")],
        )

    def test_hand_entered_dates_are_kept(self):
        conn = _db([
            (2, "BBBB", "01/15/27", "01/20/27", "Q", {}),
            (3, "BBBB", "11/13/26", "11/17/26", "M", {}),
            # Typed by hand and still in force: neither changed nor copied,
            # though its date is the latest.
            (4, "BBBB", "02/05/27", "02/09/27", "M", {"manual_until": "2027-02-09"}),
        ])
        app_module._share_latest_dividend_dates(conn, TODAY)
        self.assertEqual(_dates(conn, "BBBB"), {
            2: ("01/15/27", "01/20/27", "Q"),
            3: ("01/15/27", "01/20/27", "M"),
            4: ("02/05/27", "02/09/27", "M"),
        })

    def test_a_fund_in_one_account_or_without_dates_is_left_alone(self):
        conn = _db([
            (2, "CCCC", "12/01/26", "12/04/26", "Q", {}),
            (2, "XYZ", None, None, None, {}),
            (3, "XYZ", None, None, None, {}),
        ])
        self.assertEqual(app_module._share_latest_dividend_dates(conn, TODAY), set())


if __name__ == "__main__":
    unittest.main()
