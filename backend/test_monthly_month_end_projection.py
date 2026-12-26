"""A monthly payer's projected date stays in its own month.

Projected monthly dates roll a weekend forward to the next business day. For
a month-end payer that left the month: Jan 31 2027 (a Sunday) became Feb 1, so
January's projection dropped it, and February's own cycle never picked it up.
The payment vanished. The cash-flow calendar then showed nothing for months
whose last day is a weekend (test_cash_flow failed from Dec 26 2026).

Each month was also stepped on from the month before, so a 31st paid on the
28th from March onward. Dates here are fixed, so the test does not depend on
today's date.
"""

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module  # noqa: E402
import database  # noqa: E402


def _holding(ticker):
    return {"ticker": ticker, "quantity": 10, "freq": "M", "div_frequency": "M",
            "payment_income": 10, "annual_income": 120}


def _event(ticker, pay_date):
    return {"ticker": ticker, "pay_date": pay_date, "pay_estimated": False, "amount_estimated": False,
            "amount": 1, "payment_income": 10, "freq": "M", "date": "2026-12-10"}


class MonthEndProjectionTest(unittest.TestCase):
    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        conn = self.connect()
        database.ensure_tables_exist(conn)
        conn.commit()
        conn.close()
        patcher = mock.patch.object(app_module, "get_connection", self.connect)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def dates(self, ticker, pay_date, month):
        rows = app_module._project_dividend_payments_for_month(
            [_holding(ticker)], [_event(ticker, pay_date)], month)
        return [row["calendar_pay_date"] for row in rows if row["ticker"] == ticker]

    def test_month_end_on_a_weekend_pays_on_the_last_business_day(self):
        self.assertEqual(self.dates("ABC", "2026-12-31", "2027-01"), ["2027-01-29"])  # Jan 31 is a Sunday
        self.assertEqual(self.dates("ABC", "2026-12-31", "2027-02"), ["2027-02-26"])  # Feb 28 is a Sunday

    def test_a_31st_does_not_drift_after_february(self):
        self.assertEqual(self.dates("ABC", "2026-12-31", "2027-03"), ["2027-03-31"])
        self.assertEqual(self.dates("ABC", "2026-12-31", "2027-05"), ["2027-05-31"])

    def test_mid_month_weekend_still_rolls_forward(self):
        self.assertEqual(self.dates("DEF", "2026-12-15", "2027-05"), ["2027-05-17"])  # May 15 is a Saturday

    def test_the_known_month_keeps_its_confirmed_date(self):
        self.assertEqual(self.dates("ABC", "2026-12-31", "2026-12"), ["2026-12-31"])


if __name__ == "__main__":
    unittest.main()
