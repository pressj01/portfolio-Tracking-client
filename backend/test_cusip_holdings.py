"""Health of Data: holdings stored under a CUSIP, and filing one under its ticker.

A broker can export a fund by CUSIP instead of its ticker. Until the pair was
written into market_symbols by hand, that position stayed apart from the
fund's trades and payments. Health of Data now lists such holdings and files
one under the ticker the user enters, saving the pair (migration 14) so
imports store the ticker from then on.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import market_symbols
import schema_migrations
from test_slash_tickers import _DatabaseTest

CUSIP = "037833DX5"   # a valid CUSIP, standing in for a fund a broker exported by CUSIP
BOND = "912797SA6"    # a T-bill: stays by CUSIP


class CusipHoldingsTest(_DatabaseTest):
    def setUp(self):
        super().setUp()
        self._saved = (dict(market_symbols._BROKER_CUSIP_SYMBOLS), dict(market_symbols._ACCOUNTING_SYMBOL_ALIASES))
        conn = self._get_connection()
        try:
            conn.executemany(
                "INSERT INTO all_account_info (ticker, profile_id, quantity, description, current_value) VALUES (?, ?, ?, ?, ?)",
                [(CUSIP, 2, 100, "EXAMPLE INCOME ETF", 2500), (CUSIP, 3, 20, "EXAMPLE INCOME ETF", 500),
                 (BOND, 2, 10000, "US TREASURY BILL", 9900), ("SCHD", 2, 50, "SCHWAB US DIVIDEND", 1400)],
            )
            conn.execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) "
                "VALUES ('EXMP', 2, '2026-11-27', 30.0, 'schwab_transactions')"
            )
            conn.commit()
        finally:
            conn.close()

    def tearDown(self):
        market_symbols._BROKER_CUSIP_SYMBOLS.clear()
        market_symbols._BROKER_CUSIP_SYMBOLS.update(self._saved[0])
        market_symbols._ACCOUNTING_SYMBOL_ALIASES.clear()
        market_symbols._ACCOUNTING_SYMBOL_ALIASES.update(self._saved[1])
        super().tearDown()

    def test_lists_cusip_holdings_across_accounts(self):
        body = self.client.get("/api/cusip-holdings?profile_id=2").get_json()
        rows = {row["cusip"]: row for row in body["holdings"]}
        self.assertEqual(set(rows), {CUSIP, BOND})
        self.assertEqual(rows[CUSIP]["shares"], 120)
        self.assertEqual(sorted(rows[CUSIP]["accounts"]), ["Schwab Brokerage", "Schwab Roth"])
        self.assertIsNone(rows[CUSIP]["filed_under"])

    def test_files_a_cusip_under_its_ticker_and_remembers_it(self):
        with patch.object(app_module, "_symbol_prices_on_yahoo", return_value=True):
            response = self.client.post("/api/cusip-holdings?profile_id=2", json={"cusip": CUSIP, "ticker": "exmp"})
        body = response.get_json()
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual((body["ticker"], body["filed"], body["skipped"]), ("EXMP", True, []))
        self.assertEqual(
            self._rows("SELECT ticker, profile_id, quantity FROM all_account_info WHERE ticker IN (?, 'EXMP') ORDER BY profile_id", (CUSIP,)),
            [("EXMP", 2, 100.0), ("EXMP", 3, 20.0)],
        )
        self.assertEqual(self._rows("SELECT cusip, ticker FROM broker_cusip_symbols"), [(CUSIP, "EXMP")])
        # Imports store the ticker from now on.
        self.assertEqual(market_symbols.stored_symbol_for_ticker(CUSIP), "EXMP")
        # The bond is untouched, and the list now shows only it.
        rows = self.client.get("/api/cusip-holdings?profile_id=2").get_json()["holdings"]
        self.assertEqual([row["cusip"] for row in rows], [BOND])

    def test_a_saved_pair_is_loaded_at_startup(self):
        conn = self._get_connection()
        try:
            conn.execute(
                "INSERT INTO broker_cusip_symbols (cusip, ticker, created_at) VALUES (?, 'EXMP', '2026-12-22')", (CUSIP,)
            )
            conn.commit()
            market_symbols._BROKER_CUSIP_SYMBOLS.pop(CUSIP, None)
            self.assertEqual(app_module._load_broker_cusip_symbols(conn), 1)
        finally:
            conn.close()
        self.assertEqual(market_symbols.stored_symbol_for_ticker(CUSIP), "EXMP")

    def test_restoring_a_backup_from_before_a_pair_drops_it(self):
        with patch.object(app_module, "_symbol_prices_on_yahoo", return_value=True):
            self.client.post("/api/cusip-holdings?profile_id=2", json={"cusip": CUSIP, "ticker": "EXMP"})
        self.assertEqual(market_symbols.stored_symbol_for_ticker(CUSIP), "EXMP")
        # The restored database has no such pair, and holds the position by CUSIP.
        conn = self._get_connection()
        try:
            conn.execute("DELETE FROM broker_cusip_symbols")
            conn.execute("UPDATE all_account_info SET ticker = ? WHERE ticker = 'EXMP'", (CUSIP,))
            conn.commit()
            self.assertEqual(app_module._load_broker_cusip_symbols(conn), 0)
        finally:
            conn.close()
        self.assertEqual(market_symbols.stored_symbol_for_ticker(CUSIP), CUSIP)
        self.assertEqual(market_symbols.accounting_symbol_for_ticker(CUSIP), CUSIP)
        # The built-in pair is untouched.
        for cusip, ticker in market_symbols._BUILTIN_BROKER_CUSIP_SYMBOLS.items():
            self.assertEqual(market_symbols.stored_symbol_for_ticker(cusip), ticker)
        rows = {r["cusip"]: r for r in self.client.get("/api/cusip-holdings?profile_id=2").get_json()["holdings"]}
        self.assertIsNone(rows[CUSIP]["filed_under"])

    def test_rejects_bad_input(self):
        with patch.object(app_module, "_symbol_prices_on_yahoo", return_value=False):
            cases = [
                ({"cusip": "SCHD", "ticker": "SCHD"}, "not a CUSIP"),
                ({"cusip": CUSIP, "ticker": ""}, "ticker symbol"),
                ({"cusip": CUSIP, "ticker": BOND}, "ticker symbol"),
                ({"cusip": CUSIP, "ticker": "NOPE"}, "no price history"),
            ]
            for payload, message in cases:
                response = self.client.post("/api/cusip-holdings?profile_id=2", json=payload)
                self.assertEqual(response.status_code, 400, payload)
                self.assertIn(message, response.get_json()["error"])
        self.assertEqual(self._rows("SELECT COUNT(*) FROM broker_cusip_symbols"), [(0,)])

    def test_migration_is_registered(self):
        self.assertIn(14, {m.version for m in schema_migrations.MIGRATIONS})


if __name__ == "__main__":
    unittest.main()
