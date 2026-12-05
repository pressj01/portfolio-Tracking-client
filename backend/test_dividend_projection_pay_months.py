"""Dividend Analysis projects a quarterly payer into the months it pays."""

import datetime
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database


def _months_ago(today, n):
    """The 15th of the month n months before today's."""
    index = today.year * 12 + today.month - 1 - n
    return datetime.date(index // 12, index % 12 + 1, 15)


class ProjectionPayMonthsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = self._get_connection()
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        conn.execute("INSERT INTO profiles (id, name, display_order) VALUES (2, 'Brokerage', 1)")
        conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, description, quantity, purchase_value, "
            "current_value, estim_payment_per_year, approx_monthly_income, total_divs_received, "
            "div_frequency, current_price, div) "
            "VALUES ('QTLY', 2, 'Quarterly payer', 100, 10000, 10000, 1200, 100, 600, 'Q', 100, 3)"
        )
        conn.commit()
        conn.close()

        self.today = datetime.date.today()
        self._saved = (app_module.get_connection, app_module.app.testing,
                       getattr(app_module.app, "_db_initialized", False))
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()
        self._patches = [
            patch.object(app_module, "_chunked_yf_download", return_value=type("Raw", (), {"empty": True})()),
            patch.object(app_module, "get_dividend_safety_for_holdings", return_value={}),
            patch.object(app_module, "_build_cal_events", return_value=[]),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        (app_module.get_connection, app_module.app.testing, app_module.app._db_initialized) = self._saved
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _pay(self, when, source="schwab_transactions", amount=300):
        conn = self._get_connection()
        conn.execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) "
            "VALUES ('QTLY', 2, ?, ?, ?)",
            (when.isoformat(), amount, source),
        )
        conn.commit()
        conn.close()

    def _projection(self):
        res = self.client.get("/api/dividend-analysis/data?profile_id=2")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True)[:500])
        bar = json.loads(res.get_json()["charts"]["projected_monthly"])["data"][0]
        return dict(zip(bar["x"], bar["y"]))

    def _expected_paying_months(self, last_paid):
        return {
            datetime.date(2000, (last_paid.month - 1 + k * 3) % 12 + 1, 1).strftime("%b")
            for k in range(4)
        }

    def test_the_last_payment_sets_the_quarterly_months(self):
        last_paid = _months_ago(self.today, 2)
        self._pay(_months_ago(self.today, 5))
        self._pay(last_paid)
        projection = self._projection()
        paying = self._expected_paying_months(last_paid)
        self.assertEqual({m for m, v in projection.items() if v > 0}, paying)
        for month in paying:
            self.assertAlmostEqual(projection[month], 300)
        self.assertAlmostEqual(sum(projection.values()), 1200)

    def test_an_imported_schedule_wins(self):
        self._pay(_months_ago(self.today, 2))
        conn = self._get_connection()
        conn.executemany(
            "INSERT INTO monthly_payout_tickers (ticker, pay_month, profile_id) VALUES ('QTLY', ?, 2)",
            [(1,), (4,), (7,), (10,)],
        )
        conn.commit()
        conn.close()
        projection = self._projection()
        self.assertEqual({m for m, v in projection.items() if v > 0}, {"Jan", "Apr", "Jul", "Oct"})

    def test_estimates_and_old_payments_are_not_a_schedule(self):
        self._pay(_months_ago(self.today, 1), source="refresh_estimate")
        self._pay(_months_ago(self.today, 16))
        projection = self._projection()
        self.assertEqual(len(projection), 12)
        for value in projection.values():
            self.assertAlmostEqual(value, 100)


if __name__ == "__main__":
    unittest.main()
