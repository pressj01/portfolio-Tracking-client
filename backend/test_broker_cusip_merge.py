"""A fund a broker exports by CUSIP is one position under its ticker.

A broker exported a fund's positions by CUSIP while its trades and payments
were recorded under the ticker, so the fund was listed twice (Distributions,
Holdings, Owner) and the price refresh estimated each payout again under the
CUSIP. Imports now store the ticker, and a startup merge moves what earlier
imports stored under the CUSIP.

Made-up pair: CUSIP below (a valid check digit, borrowed from the bond tests)
stands for fund NEWT, formerly OLDT; patched into market_symbols here.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import market_symbols
import test_schwab_all_accounts_import as schwab
from market_symbols import broker_cusip_symbols, stored_symbol_for_ticker
from test_slash_tickers import _DatabaseTest
from transaction_import import normalize_parsed_tickers, parse_schwab_csv

CUSIP = "037833DX5"


def _patch_pairs(case):
    for target, values in (
        (market_symbols._BROKER_CUSIP_SYMBOLS, {CUSIP: "NEWT"}),
        (market_symbols._ACCOUNTING_SYMBOL_ALIASES, {CUSIP: "NEWT", "OLDT": "NEWT"}),
    ):
        patcher = patch.dict(target, values)
        patcher.start()
        case.addCleanup(patcher.stop)


class StoredSymbolTest(unittest.TestCase):
    def setUp(self):
        _patch_pairs(self)

    def test_the_cusip_is_stored_as_the_ticker(self):
        self.assertEqual(broker_cusip_symbols()[CUSIP], "NEWT")
        for spelling in (CUSIP, f" {CUSIP.lower()} "):
            self.assertEqual(stored_symbol_for_ticker(spelling), "NEWT")

    def test_a_renamed_ticker_keeps_its_own_history(self):
        # OLDT is NEWT's former ticker: trades under it stay as recorded.
        self.assertEqual(stored_symbol_for_ticker("OLDT"), "OLDT")

    def test_a_schwab_positions_file_reads_the_ticker(self):
        content = schwab.build_export([
            ("Account ...001", [
                schwab.position_row(CUSIP, 100, 20.0, 25.0),
                schwab.cash_row(0.0),
                schwab.total_row(2000.0),
            ]),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Positions.csv"
            path.write_text(content, encoding="utf-8")
            result = normalize_parsed_tickers(parse_schwab_csv(str(path), path.name))
        self.assertEqual([p["ticker"] for p in result["positions"]], ["NEWT"])


class MergeBrokerCusipTickersTest(_DatabaseTest):
    def setUp(self):
        super().setUp()
        _patch_pairs(self)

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
            (ticker, profile_id, quantity, quantity * 20, quantity * 25),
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
            # One account: the position under the CUSIP, its payment under the
            # ticker, and the refresh's second estimate of it under the CUSIP.
            self._holding(2, CUSIP, 100),
            self._payment(2, "NEWT", "2026-11-27", 20.00, "broker_transactions"),
            self._payment(2, CUSIP, "2026-12-02", 20.00, "refresh_estimate"),
            # Another account was exported by ticker.
            self._holding(3, "NEWT", 50),
            # Owner's rollup copied both spellings.
            ("UPDATE profiles SET owner_active = 1 WHERE id = 1", ()),
            self._holding(1, CUSIP, 100),
            self._holding(1, "NEWT", 50),
        ])

        self.assertEqual(self._merge(), ([(CUSIP, "NEWT")], []))

        self.assertEqual(
            self._rows("SELECT profile_id, ticker, quantity FROM all_account_info ORDER BY profile_id"),
            [(1, "NEWT", 150.0), (2, "NEWT", 100.0), (3, "NEWT", 50.0)],
        )
        self.assertEqual(
            self._rows("SELECT ticker, payment_date, source FROM dividend_payments WHERE profile_id = 2"),
            [("NEWT", "2026-11-27", "broker_transactions")],
        )
        self.assertEqual(
            self._rows("SELECT total_divs_received FROM all_account_info WHERE profile_id = 2"),
            [(20.00,)],
        )

    def test_a_second_run_changes_nothing(self):
        self._seed([self._holding(2, CUSIP, 100)])
        self.assertEqual(self._merge(), ([(CUSIP, "NEWT")], []))
        self.assertEqual(self._merge(), ([], []))

    def test_an_account_holding_both_spellings_is_reported_and_left_alone(self):
        self._seed([
            self._holding(2, CUSIP, 100),
            self._holding(2, "NEWT", 10),
            self._payment(2, CUSIP, "2026-12-02", 20.00, "refresh_estimate"),
        ])

        merged, skipped = self._merge()

        self.assertEqual(merged, [])
        self.assertEqual(len(skipped), 1)
        self.assertIn(CUSIP, skipped[0])
        self.assertEqual(
            self._rows("SELECT ticker, quantity FROM all_account_info WHERE profile_id = 2 ORDER BY ticker"),
            [(CUSIP, 100.0), ("NEWT", 10.0)],
        )
        # Rolled back as a whole: the estimate is still there too.
        self.assertEqual(self._rows("SELECT ticker FROM dividend_payments"), [(CUSIP,)])


if __name__ == "__main__":
    unittest.main()
