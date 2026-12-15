import datetime
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as app_module
import database

# Last complete month is November 2026, so the comparison is
# Dec 2025 – Nov 2026 against Dec 2024 – Nov 2025.
TODAY = datetime.date(2026, 12, 15)


def _months(first, count):
    year, month = first
    for _ in range(count):
        yield f"{year:04d}-{month:02d}"
        month += 1
        if month > 12:
            year, month = year + 1, 1


class IncomeTrendTest(unittest.TestCase):
    """Income vs last year on the Dashboard."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = self._connect()
        database.ensure_tables_exist(conn)
        conn.executemany(
            "INSERT OR REPLACE INTO profiles (id, name, include_in_owner) VALUES (?, ?, ?)",
            [(1, "Owner", 0), (6, "Broker A", 1), (7, "Broker B", 1), (12, "Other", 0)],
        )
        conn.execute("UPDATE profiles SET owner_active = 1 WHERE id = 1")
        rows = []
        # Broker A: imported from Nov 2024 through Sep 2026. $10 a month in
        # the earlier year, $12 a month in the recent one.
        rows.append(("AAA", 6, "2024-11-20", 10.0, "schwab", None, None))
        for month in _months((2024, 12), 12):
            rows.append(("AAA", 6, f"{month}-20", 10.0, "schwab", None, None))
        for month in _months((2025, 12), 10):
            rows.append(("AAA", 6, f"{month}-20", 12.0, "schwab", None, None))
        rows += [
            # Refresh estimates after the last import fill Oct and Nov.
            ("AAA", 6, "2026-10-20", 12.0, "refresh_estimate", None, None),
            ("AAA", 6, "2026-11-20", 12.0, "refresh_estimate", None, None),
            # An estimate inside the imported span is not cash; ignored.
            ("BBB", 6, "2026-06-05", 99.0, "refresh_estimate", None, None),
            # This month is not complete yet; ignored.
            ("AAA", 6, "2026-12-05", 99.0, "refresh_estimate", None, None),
            # Broker B's history starts mid-way through the earlier year.
            ("CCC", 7, "2025-06-20", 50.0, "fidelity", "2025-06-01", "2026-11-30"),
            ("CCC", 7, "2026-06-20", 50.0, "fidelity", "2025-06-01", "2026-11-30"),
            # Not an Owner account.
            ("DDD", 12, "2025-01-20", 500.0, "schwab", None, None),
        ]
        conn.executemany(
            """INSERT OR REPLACE INTO dividend_payments
               (ticker, profile_id, payment_date, amount, source,
                coverage_start_date, coverage_end_date)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        Path(self.db_path).unlink(missing_ok=True)

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _trend(self, is_aggregate, profile_ids):
        conn = self._connect()
        try:
            return app_module._income_trend(conn, is_aggregate, profile_ids, today=TODAY)
        finally:
            conn.close()

    def test_owner_compares_complete_months_of_fully_imported_accounts(self):
        trend = self._trend(False, [1])
        self.assertTrue(trend["available"])
        self.assertEqual(trend["current_start"], "2025-12-01")
        self.assertEqual(trend["current_end"], "2026-11-30")
        self.assertEqual(trend["prior_start"], "2024-12-01")
        self.assertEqual(trend["prior_end"], "2025-11-30")
        self.assertEqual(trend["prior_total"], 120.0)
        self.assertEqual(trend["current_total"], 144.0)
        self.assertEqual(trend["change"], 24.0)
        self.assertAlmostEqual(trend["change_pct"], 0.2)
        self.assertEqual(trend["estimated_total"], 24.0)
        self.assertEqual(trend["accounts_compared"], 1)
        self.assertEqual(
            trend["excluded_accounts"],
            [{"profile_id": 7, "name": "Broker B", "history_starts": "2025-06-01"}],
        )

    def test_each_month_pairs_with_the_same_month_a_year_earlier(self):
        months = self._trend(False, [1])["months"]
        self.assertEqual(len(months), 12)
        self.assertEqual(months[0]["month"], "2025-12")
        self.assertEqual(months[0]["prior_month"], "2024-12")
        self.assertEqual(months[-1]["month"], "2026-11")
        self.assertEqual(months[-1]["current"], 12.0)
        self.assertEqual(months[-1]["current_estimated"], 12.0)
        self.assertEqual(months[-1]["prior"], 10.0)

    def test_account_without_a_full_earlier_year_is_unavailable(self):
        trend = self._trend(False, [7])
        self.assertFalse(trend["available"])
        self.assertIn("2024-12-01", trend["reason"])
        self.assertIsNone(trend["change"])
        self.assertIsNone(trend["change_pct"])

    def test_route_is_registered(self):
        rules = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        self.assertIn("/api/income-trend", rules)


if __name__ == "__main__":
    unittest.main()
