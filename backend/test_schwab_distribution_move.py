"""Schwab distributions stored as account activity move into dividend history."""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database


class SchwabDistributionMoveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        self.db_path = tmp.name
        conn = self.connect()
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        conn.execute("INSERT INTO profiles (id, name, include_in_owner, display_order) VALUES (1, 'Owner', 0, 1)")
        conn.execute("INSERT INTO profiles (id, name, include_in_owner, display_order) VALUES (2, 'Brokerage', 1, 2)")
        for ticker, qty, bought, cost in (("STRC", 150, "2026-05-04", 15000), ("CSWC", 100, "2025-01-15", 2000)):
            conn.execute(
                # This month's income is the price refresh's estimate.
                "INSERT INTO all_account_info (ticker, profile_id, quantity, div_frequency, purchase_date, purchase_value, "
                "current_month_income) VALUES (?, 2, ?, 'M', ?, ?, 118.0)",
                (ticker, qty, bought, cost),
            )
        for ticker, day, amount, source, notes in (
            ("CSWC", "2026-09-25", 120.0, "schwab_transactions", "Cash Dividend"),
            # A later import that already included the special dividend.
            ("CSWC", "2026-06-26", 150.0, "schwab_transactions", "Cash Dividend; Special Dividend"),
            ("STRC", "2026-10-30", 70.0, "refresh_estimate", ""),
        ):
            conn.execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                "VALUES (?, 2, ?, ?, ?, ?)",
                (ticker, day, amount, source, notes),
            )
        for index, (ticker, day, amount, raw_type, source, kind) in enumerate((
            ("STRC", "2026-10-30", 75.0, "Return Of Capital", "schwab_transactions", "DISTRIBUTION"),
            ("STRC", "2026-11-11", 75.0, "Return Of Capital", "schwab_transactions", "DISTRIBUTION"),
            ("STRC", "2026-11-11", 4.5, "Return Of Capital", "schwab_transactions", "DISTRIBUTION"),
            ("CSWC", "2026-09-25", 30.0, "Special Dividend", "schwab_transactions", "DISTRIBUTION"),
            ("CSWC", "2026-06-26", 30.0, "Special Dividend", "schwab_transactions", "DISTRIBUTION"),
            # Left alone: another broker's distribution, and a Schwab deposit.
            ("XYZ", "2026-08-15", 5.0, "Return Of Capital", "etrade_transactions", "DISTRIBUTION"),
            (None, "2026-08-01", 500.0, "MoneyLink Transfer", "schwab_transactions", "DEPOSIT"),
        )):
            conn.execute(
                "INSERT INTO account_activity (profile_id, activity_date, activity_type, direction, "
                "performance_treatment, amount, currency, ticker, raw_type, source_format, dedupe_hash) "
                "VALUES (2, ?, ?, 'IN', 'INCOME', ?, 'USD', ?, ?, ?, ?)",
                (day, kind, amount, ticker, raw_type, source, f"row-{index}"),
            )
        conn.commit()
        conn.close()

    def tearDown(self):
        Path(self.db_path).unlink(missing_ok=True)

    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def move(self):
        calls = []
        conn = self.connect()
        try:
            moved = app_module._move_schwab_distribution_activity(conn, before_write=lambda: calls.append(1))
        finally:
            conn.close()
        return moved, len(calls)

    def payments(self):
        conn = self.connect()
        try:
            return [
                tuple(row) for row in conn.execute(
                    "SELECT ticker, payment_date, amount, source, notes FROM dividend_payments "
                    "WHERE profile_id = 2 ORDER BY ticker, payment_date"
                )
            ]
        finally:
            conn.close()

    def test_moves_once_without_counting_anything_twice(self):
        moved, backups = self.move()
        self.assertEqual(moved, {2: {"STRC", "CSWC"}})
        self.assertEqual(backups, 1)
        expected = [
            ("CSWC", "2026-06-26", 150.0, "schwab_transactions", "Cash Dividend; Special Dividend"),
            ("CSWC", "2026-09-25", 150.0, "schwab_transactions", "Cash Dividend; Special Dividend"),
            ("STRC", "2026-10-30", 75.0, "schwab_transactions", "Return Of Capital"),
            ("STRC", "2026-11-11", 79.5, "schwab_transactions", "Return Of Capital"),
        ]
        self.assertEqual(self.payments(), expected)

        conn = self.connect()
        try:
            left = [tuple(row) for row in conn.execute(
                "SELECT activity_type, ticker, source_format FROM account_activity ORDER BY id"
            )]
            totals = dict(conn.execute(
                "SELECT ticker, total_divs_received FROM all_account_info WHERE profile_id = 2"
            ).fetchall())
            estimates = {row[0] for row in conn.execute(
                "SELECT current_month_income FROM all_account_info WHERE profile_id = 2"
            )}
        finally:
            conn.close()
        self.assertEqual(left, [("DISTRIBUTION", "XYZ", "etrade_transactions"), ("DEPOSIT", None, "schwab_transactions")])
        self.assertAlmostEqual(totals["STRC"], 154.5)
        self.assertAlmostEqual(totals["CSWC"], 300.0)
        self.assertEqual(estimates, {118.0})  # left for the price refresh

        # Nothing left to move: no backup, no change.
        self.assertEqual(self.move(), ({}, 0))
        self.assertEqual(self.payments(), expected)


if __name__ == "__main__":
    unittest.main()
