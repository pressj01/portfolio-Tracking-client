"""Security Research uses Holding-table dividend frequency when the ticker is held."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database
from routes import ticker_chart


class SecurityResearchHoldingFrequencyTest(unittest.TestCase):
    def setUp(self):
        temp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        temp_file.close()
        self.db_path = temp_file.name

        conn = self._get_connection()
        database.ensure_tables_exist(conn)
        conn.execute("INSERT OR REPLACE INTO profiles (id, name) VALUES (1, 'Main')")
        conn.execute("INSERT OR REPLACE INTO profiles (id, name) VALUES (2, 'Other')")
        conn.execute("INSERT INTO aggregates (id, name) VALUES (10, 'Both')")
        conn.executemany(
            "INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (10, ?)",
            [(1,), (2,)],
        )
        conn.execute(
            """INSERT INTO all_account_info (
                   ticker, profile_id, description, quantity, price_paid, current_price,
                   purchase_value, current_value, div, div_frequency, div_frequency_locked
               ) VALUES ('DRMY', 1, 'DRMY Income ETF', 100, 28.73, 28.73, 2873, 2873, 0.10, 'W', 1)"""
        )
        conn.execute(
            """INSERT INTO all_account_info (
                   ticker, profile_id, description, quantity, price_paid, current_price,
                   purchase_value, current_value, div, div_frequency, div_frequency_locked
               ) VALUES ('CHPY', 1, 'CHPY Income ETF', 50, 40.00, 40.00, 2000, 2000, 0.20, 'W', 0)"""
        )
        conn.execute(
            """INSERT INTO all_account_info (
                   ticker, profile_id, description, quantity, price_paid, current_price,
                   purchase_value, current_value, div, div_frequency, div_frequency_locked
               ) VALUES ('BST', 2, 'BST Fund', 10, 44.69, 44.69, 446.9, 446.9, 0.25, 'M', 0)"""
        )
        conn.commit()
        conn.close()

        self._original_get_connection = app_module.get_connection
        app_module.get_connection = self._get_connection

    def tearDown(self):
        app_module.get_connection = self._original_get_connection
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def test_held_weekly_ticker_keeps_holding_frequency(self):
        with app_module.app.test_request_context("/api/security-research/etf/DRMY?profile_id=1"):
            holding = ticker_chart._holding_table_dividend_fields("DRMY")
            response = ticker_chart._apply_holding_table_dividends(
                {"dividend_frequency": "Annual", "distribution_frequency": "Annual"},
                "DRMY",
            )

        self.assertEqual(holding["dividend_frequency"], "Weekly")
        self.assertEqual(response["dividend_frequency"], "Weekly")
        self.assertEqual(response["distribution_frequency"], "Weekly")
        self.assertEqual(response["holding_frequency"], "Weekly")
        self.assertTrue(response["held"])

    def test_unheld_ticker_keeps_research_frequency(self):
        with app_module.app.test_request_context("/api/security-research/etf/QQQI?profile_id=1"):
            holding = ticker_chart._holding_table_dividend_fields("QQQI")
            response = ticker_chart._apply_holding_table_dividends(
                {"dividend_frequency": "Monthly"},
                "QQQI",
            )

        self.assertIsNone(holding)
        self.assertEqual(response["dividend_frequency"], "Monthly")
        self.assertNotIn("held", response)

    def test_other_profile_holding_does_not_override_current_profile(self):
        with app_module.app.test_request_context("/api/security-research/etf/BST?profile_id=1"):
            holding = ticker_chart._holding_table_dividend_fields("BST")
            response = ticker_chart._apply_holding_table_dividends(
                {"dividend_frequency": "Quarterly"},
                "BST",
            )

        self.assertIsNone(holding)
        self.assertEqual(response["dividend_frequency"], "Quarterly")

    def test_locked_holding_frequency_wins_over_a_larger_unlocked_row(self):
        conn = self._get_connection()
        try:
            conn.execute(
                """INSERT INTO all_account_info (
                       ticker, profile_id, description, quantity, price_paid, current_price,
                       purchase_value, current_value, div, div_frequency, div_frequency_locked
                   ) VALUES ('DRMY', 2, 'DRMY other account', 500, 28.73, 28.73, 14365, 14365, 0.10, 'M', 0)"""
            )
            conn.commit()
        finally:
            conn.close()

        with app_module.app.test_request_context("/api/security-research/etf/DRMY?aggregate_id=10"):
            holding = ticker_chart._holding_table_dividend_fields("DRMY")

        self.assertEqual(holding["dividend_frequency"], "Weekly")


if __name__ == "__main__":
    unittest.main()
