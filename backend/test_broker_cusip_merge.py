"""A fund a broker exports by CUSIP is one position under its ticker.

Schwab exported SEPQ's positions as 53656F169 while its trades and payments
were recorded as SEPQ, so SEPQ was listed twice (Distributions, Holdings,
Owner) and the price refresh estimated each payout again under the CUSIP.
Imports now store the ticker, and a startup merge moves what earlier imports
stored under the CUSIP.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import test_schwab_all_accounts_import as schwab
from market_symbols import broker_cusip_symbols, stored_symbol_for_ticker
from test_slash_tickers import _DatabaseTest
from transaction_import import normalize_parsed_tickers, parse_schwab_csv

CUSIP = "53656F169"


class StoredSymbolTest(unittest.TestCase):
    def test_the_cusip_is_stored_as_the_ticker(self):
        self.assertEqual(broker_cusip_symbols()[CUSIP], "SEPQ")
        for spelling in (CUSIP, " 53656f169 "):
            self.assertEqual(stored_symbol_for_ticker(spelling), "SEPQ")

    def test_a_renamed_ticker_keeps_its_own_history(self):
        # TUGN is SEPQ's former ticker: trades under it stay as recorded.
        self.assertEqual(stored_symbol_for_ticker("TUGN"), "TUGN")

    def test_a_schwab_positions_file_reads_sepq(self):
        content = schwab.build_export([
            ("Roth_IRA ...995", [
                schwab.position_row(CUSIP, 70, 24.7, 28.5),
                schwab.cash_row(0.0),
                schwab.total_row(1729.0),
            ]),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Roth-Positions.csv"
            path.write_text(content, encoding="utf-8")
            result = normalize_parsed_tickers(parse_schwab_csv(str(path), path.name))
        self.assertEqual([p["ticker"] for p in result["positions"]], ["SEPQ"])


class MergeBrokerCusipTickersTest(_DatabaseTest):
    def _seed(self, statements):
        conn = self._get_connection()
        try:
            for sql, params in statements:
                conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _holding(profile_id, ticker, quantity):
        return (
            "INSERT INTO all_account_info (ticker, profile_id, quantity, current_price, "
            "purchase_value, current_value) VALUES (?, ?, ?, 25, ?, ?)",
            (ticker, profile_id, quantity, quantity * 28, quantity * 25),
        )

    @staticmethod
    def _payment(profile_id, ticker, date, amount, source):
        return (
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) "
            "VALUES (?, ?, ?, ?, ?)",
            (ticker, profile_id, date, amount, source),
        )

    def _merge(self):
        conn = self._get_connection()
        try:
            return app_module._merge_broker_cusip_tickers(conn)
        finally:
            conn.close()

    def test_files_the_position_under_the_ticker_and_drops_the_duplicate_estimate(self):
        self._seed([
            # Schwab Roth: the position under the CUSIP, its payment under SEPQ,
            # and the refresh's second estimate of that payment under the CUSIP.
            self._holding(2, CUSIP, 100),
            self._payment(2, "SEPQ", "2026-11-27", 24.70, "schwab_transactions"),
            self._payment(2, CUSIP, "2026-12-02", 24.70, "refresh_estimate"),
            # Schwab Brokerage was exported by ticker.
            self._holding(3, "SEPQ", 50),
            # Owner's rollup copied both spellings.
            ("UPDATE profiles SET owner_active = 1 WHERE id = 1", ()),
            self._holding(1, CUSIP, 100),
            self._holding(1, "SEPQ", 50),
        ])

        self.assertEqual(self._merge(), ([(CUSIP, "SEPQ")], []))

        self.assertEqual(
            self._rows("SELECT profile_id, ticker, quantity FROM all_account_info ORDER BY profile_id"),
            [(1, "SEPQ", 150.0), (2, "SEPQ", 100.0), (3, "SEPQ", 50.0)],
        )
        self.assertEqual(
            self._rows("SELECT ticker, payment_date, source FROM dividend_payments WHERE profile_id = 2"),
            [("SEPQ", "2026-11-27", "schwab_transactions")],
        )
        self.assertEqual(
            self._rows("SELECT total_divs_received FROM all_account_info WHERE profile_id = 2"),
            [(24.70,)],
        )

    def test_a_second_run_changes_nothing(self):
        self._seed([self._holding(2, CUSIP, 100)])
        self.assertEqual(self._merge(), ([(CUSIP, "SEPQ")], []))
        self.assertEqual(self._merge(), ([], []))

    def test_an_account_holding_both_spellings_is_reported_and_left_alone(self):
        self._seed([
            self._holding(2, CUSIP, 100),
            self._holding(2, "SEPQ", 10),
            self._payment(2, CUSIP, "2026-12-02", 24.70, "refresh_estimate"),
        ])

        merged, skipped = self._merge()

        self.assertEqual(merged, [])
        self.assertEqual(len(skipped), 1)
        self.assertIn(CUSIP, skipped[0])
        self.assertEqual(
            self._rows("SELECT ticker, quantity FROM all_account_info WHERE profile_id = 2 ORDER BY ticker"),
            [(CUSIP, 100.0), ("SEPQ", 10.0)],
        )
        # Rolled back as a whole: the estimate is still there too.
        self.assertEqual(self._rows("SELECT ticker FROM dividend_payments"), [(CUSIP,)])


if __name__ == "__main__":
    unittest.main()
