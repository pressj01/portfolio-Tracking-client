"""The Month view and upcoming income do not project a one-time fund's next payment.

The calendar's event list already dropped projections for a fund marked
one-time, but the Month view projects each holding's cycle on its own, and the
agenda (upcoming income) is built from it, so BEGS still showed a December
payment a year after its one-time distribution.
"""

import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as app_module  # noqa: E402
import one_time_distributions as otd  # noqa: E402
from config import get_connection  # noqa: E402


def _begs(**extra):
    holding = {
        "ticker": "BEGS",
        "description": "One-time distribution fund",
        "date": "2025-12-16",
        "pay_date": "2025-12-31",
        "amount": 10.98,
        "freq": "A",
        "quantity": 100.0,
        "current_price": 18.0,
        "annual_income": 1098.0,
        "payment_income": 1098.0,
        "payment_history": ["2025-12-31"],
        "payment_cash_by_date": {"2025-12-31": 1098.0},
    }
    holding.update(extra)
    return holding


def _event(holding, **extra):
    event = dict(holding, pay_estimated=True, amount_estimated=True)
    event.update(extra)
    return event


class OneTimeMonthProjectionTests(unittest.TestCase):
    def setUp(self):
        conn = get_connection()
        try:
            otd.set_flag(conn, "BEGS", True, "2025-12-16", 10.98)
            conn.commit()
        finally:
            conn.close()

    def tearDown(self):
        conn = get_connection()
        try:
            otd.set_flag(conn, "BEGS", False)
            conn.commit()
        finally:
            conn.close()

    def _tickers(self, rows):
        return [(r["ticker"], r["calendar_pay_date"]) for r in rows]

    def test_no_payment_projected_a_year_later(self):
        holding = _begs()
        rows = app_module._project_dividend_payments_for_month(
            [holding], [_event(holding)], "2026-12"
        )
        self.assertEqual(self._tickers(rows), [])

    def test_the_paid_one_time_distribution_still_shows(self):
        holding = _begs()
        rows = app_module._project_dividend_payments_for_month(
            [holding], [_event(holding)], "2025-12"
        )
        self.assertEqual(self._tickers(rows), [("BEGS", "2025-12-31")])
        self.assertTrue(rows[0]["calendar_recorded"])

    def test_a_newly_declared_distribution_still_shows(self):
        holding = _begs()
        declared = _event(
            holding, date="2026-12-15", pay_date="2026-12-29",
            pay_estimated=False, amount_estimated=False,
        )
        rows = app_module._project_dividend_payments_for_month(
            [holding], [declared], "2026-12"
        )
        self.assertEqual(self._tickers(rows), [("BEGS", "2026-12-29")])

    def test_upcoming_income_does_not_list_a_projected_payment(self):
        holding = _begs()
        agenda = app_module._dividend_agenda_payments(
            [holding], [], today=datetime.date(2026, 12, 5)
        )
        self.assertEqual([r["ticker"] for r in agenda], [])

    def test_unflagged_fund_is_still_projected(self):
        self.tearDown()  # clear the flag; tearDown clearing it again is harmless
        holding = _begs()
        rows = app_module._project_dividend_payments_for_month(
            [holding], [_event(holding)], "2026-12"
        )
        self.assertEqual([r["ticker"] for r in rows], ["BEGS"])


if __name__ == "__main__":
    unittest.main()
