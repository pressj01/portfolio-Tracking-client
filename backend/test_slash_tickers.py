"""Share classes a broker writes with a slash (Schwab's BRK/B).

A slash cannot travel in the per-ticker URLs, so a holding stored as BRK/B
could not be edited, renamed, deleted or researched. Imports now store
Schwab's BRK/B as Fidelity's BRKB, so one stock is one symbol across those
accounts, and any other slash as a hyphen (BF/B -> BF-B); spellings without a
slash are kept. A startup repair renames what earlier imports stored with a
slash.
"""

import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import config
import database
import test_schwab_all_accounts_import as schwab
from market_symbols import stored_symbol_for_ticker, yahoo_symbol_for_ticker
from transaction_identity import equity_dedupe_hash, insert_equity_transaction
from transaction_import import normalize_parsed_tickers, parse_schwab_csv


class StoredSymbolTest(unittest.TestCase):
    def test_schwabs_berkshire_is_stored_as_fidelity_writes_it(self):
        for ticker in (" brk/b ", "BRK/B", "BRKB"):
            self.assertEqual(stored_symbol_for_ticker(ticker), "BRKB", ticker)
        self.assertEqual(stored_symbol_for_ticker("BRK/A"), "BRKA")
        # ...and is still asked of Yahoo the way Yahoo spells it.
        self.assertEqual(yahoo_symbol_for_ticker("BRKB"), "BRK-B")

    def test_berkshire_spellings_without_a_slash_are_kept(self):
        # Databases already hold these, and the duplicate check keys a trade by
        # its ticker: respelling them would re-add trades from an earlier file.
        for ticker in ("BRK.B", "BRK-B", "BRK B", "BRK-A", "BRK.A"):
            self.assertEqual(stored_symbol_for_ticker(ticker), ticker)

    def test_dotted_and_spaced_share_classes_are_priced_under_yahoos_hyphen(self):
        # Stored as written (above), but asked of Yahoo the way Yahoo spells it.
        cases = {
            "BRK.B": "BRK-B", "brk.a": "BRK-A", "BRK B": "BRK-B",
            "BF.B": "BF-B", "HEI.A": "HEI-A", "LEN.B": "LEN-B",
        }
        for ticker, expected in cases.items():
            self.assertEqual(yahoo_symbol_for_ticker(ticker), expected, ticker)

    def test_exchange_suffixes_are_not_taken_for_share_classes(self):
        for ticker in ("PGDC.V", "VOD.L", "SHOP.TO", "7203.T", "BTC-USD", "BRK-B", "CIM-PRB"):
            expected = "CIM-PB" if ticker == "CIM-PRB" else ticker
            self.assertEqual(yahoo_symbol_for_ticker(ticker), expected, ticker)

    def test_any_other_slash_becomes_yahoos_hyphen(self):
        self.assertEqual(stored_symbol_for_ticker("BF/B"), "BF-B")
        self.assertEqual(stored_symbol_for_ticker("LEN/B"), "LEN-B")

    def test_other_spellings_are_left_alone(self):
        for ticker in ("BF-B", "PGDC.V", "CIM-PRB", "SPYI", "BRK"):
            self.assertEqual(stored_symbol_for_ticker(ticker), ticker)


class NormalizeParsedTickersTest(unittest.TestCase):
    def test_reaches_every_shape_a_parser_returns(self):
        parsed = {
            "positions": [{"ticker": "BRK/B", "description": "A/B TESTING FUND"},
                          {"ticker": "BRK.B"}],
            "accounts": [{"positions": [{"ticker": "BF/B"}], "transactions": [{"ticker": "SPYI"}]}],
            "investments": [{"key": "X", "ticker": "LEN/B", "suggested_ticker": "LEN/B"}],
            "tickers": ["BRK/B", "QQQI"],
            "positions_missing": [{"ticker": None}],
        }
        normalize_parsed_tickers(parsed)
        self.assertEqual(parsed["positions"][0], {"ticker": "BRKB", "description": "A/B TESTING FUND"})
        self.assertEqual(parsed["positions"][1]["ticker"], "BRK.B")
        self.assertEqual(parsed["accounts"][0]["positions"][0]["ticker"], "BF-B")
        self.assertEqual(parsed["accounts"][0]["transactions"][0]["ticker"], "SPYI")
        self.assertEqual(parsed["investments"][0]["ticker"], "LEN-B")
        self.assertEqual(parsed["investments"][0]["suggested_ticker"], "LEN-B")
        self.assertEqual(parsed["tickers"], ["BRKB", "QQQI"])
        self.assertIsNone(parsed["positions_missing"][0]["ticker"])

    def test_a_schwab_positions_file_reads_brkb(self):
        content = schwab.build_export([
            ("Roth_IRA ...995", [
                schwab.position_row("BRK/B", 30, 150.0, 500.0),
                schwab.cash_row(0.0),
                schwab.total_row(15000.0),
            ]),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Roth-Positions.csv"
            path.write_text(content, encoding="utf-8")
            result = normalize_parsed_tickers(parse_schwab_csv(str(path), path.name))
        self.assertEqual([p["ticker"] for p in result["positions"]], ["BRKB"])


class _DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        for pid, name in [(1, "Owner"), (2, "Schwab Roth"), (3, "Schwab Brokerage")]:
            conn.execute(
                "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
                "VALUES (?, ?, 'schwab', 1, ?)",
                (pid, name, pid),
            )
        conn.commit()
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        self._orig_db_path = config.DB_PATH
        config.DB_PATH = self.db_path
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()
        self.nav_date = app_module.datetime.date.today().isoformat()

    def tearDown(self):
        app_module.get_connection = self._orig_get_connection
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        config.DB_PATH = self._orig_db_path
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _rows(self, sql, params=()):
        conn = self._get_connection()
        try:
            return [tuple(row) for row in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()


class SchwabImportTest(_DatabaseTest):
    def _post(self, endpoint):
        content = schwab.build_export([
            ("Roth_IRA ...995", [
                schwab.position_row("BRK/B", 30, 150.0, 500.0),
                schwab.position_row("SPYI", 10, 50.0, 54.0),
                schwab.cash_row(0.0),
                schwab.total_row(15540.0),
            ]),
        ])
        return self.client.post(
            f"{endpoint}?profile_id=2",
            data={
                "file": (io.BytesIO(content.encode("utf-8")), "Roth-Positions.csv"),
                "format": "schwab",
                "nav_date": self.nav_date,
            },
            content_type="multipart/form-data",
        )

    def test_preview_and_import_store_brk_b(self):
        preview = self._post("/api/import/transactions/preview")
        self.assertEqual(preview.status_code, 200, preview.get_json())
        self.assertIn("BRKB", [p["ticker"] for p in preview.get_json()["positions"]])

        imported = self._post("/api/import/transactions")
        self.assertEqual(imported.status_code, 200, imported.get_json())
        self.assertEqual(
            self._rows("SELECT ticker FROM all_account_info WHERE profile_id = 2 ORDER BY ticker"),
            [("BRKB",), ("SPYI",)],
        )

        # The point of the change: the holding is now reachable by URL.
        res = self.client.get("/api/holdings/BRKB/has_transactions?profile_id=2")
        self.assertEqual(res.status_code, 200)


class RepairSlashTickersTest(_DatabaseTest):
    def _seed(self, statements):
        conn = self._get_connection()
        try:
            for sql, params in statements:
                conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    def _holding(self, profile_id, ticker, quantity):
        return (
            "INSERT INTO all_account_info (ticker, profile_id, quantity) VALUES (?, ?, ?)",
            (ticker, profile_id, quantity),
        )

    def _buy(self, profile_id, ticker, date, shares, price, occurrence=1):
        return (
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, "
            "shares, price_per_share, fees, dedupe_hash) VALUES (?, ?, 'BUY', ?, ?, ?, 0, ?)",
            (ticker, profile_id, date, shares, price,
             equity_dedupe_hash(profile_id, ticker, "BUY", date, shares, price, occurrence=occurrence)),
        )

    def _repair(self):
        conn = self._get_connection()
        try:
            return app_module._repair_slash_tickers(conn)
        finally:
            conn.close()

    def test_renames_the_holding_and_its_history(self):
        self._seed([
            self._holding(2, "BRK/B", 30),
            self._buy(2, "BRK/B", "2024-02-01", 30, 150.0),
            self._holding(2, "SPYI", 10),
        ])
        renamed, skipped = self._repair()

        self.assertEqual((renamed, skipped), ([("BRK/B", "BRKB")], []))
        self.assertEqual(
            self._rows("SELECT ticker, quantity FROM all_account_info WHERE profile_id = 2 ORDER BY ticker"),
            [("BRKB", 30.0), ("SPYI", 10.0)],
        )
        self.assertEqual(self._rows("SELECT ticker FROM transactions"), [("BRKB",)])
        res = self.client.get("/api/holdings/BRKB/has_transactions?profile_id=2")
        self.assertEqual(res.status_code, 200)

    def test_rekeys_the_history_so_a_reimport_matches_it(self):
        self._seed([
            self._holding(2, "BRK/B", 30),
            self._buy(2, "BRK/B", "2024-02-01", 15, 150.0),
            self._buy(2, "BRK/B", "2024-02-01", 15, 150.0, occurrence=2),
        ])
        self._repair()
        expected = [
            equity_dedupe_hash(2, "BRKB", "BUY", "2024-02-01", 15, 150.0, occurrence=n)
            for n in (1, 2)
        ]
        self.assertEqual(
            [row[0] for row in self._rows("SELECT dedupe_hash FROM transactions ORDER BY id")],
            expected,
        )

    def test_rekeys_account_activity_too(self):
        values = app_module._account_activity_values(
            2, {"date": "2024-03-01", "amount": 12.5, "ticker": "BRK/B", "quantity": None},
        )
        identity = app_module._account_activity_identity_json(values)
        self._seed([
            self._holding(2, "BRK/B", 30),
            (
                "INSERT INTO account_activity (profile_id, activity_date, activity_type, direction, "
                "performance_treatment, amount, base_amount, currency, ticker, dedupe_hash) "
                "VALUES (2, '2024-03-01', 'OTHER', 'IN', 'REVIEW', 12.5, 12.5, 'USD', 'BRK/B', ?)",
                (app_module._account_activity_dedupe_hash(identity, 1),),
            ),
        ])
        self._repair()

        renamed = app_module._account_activity_identity_json({**values, "ticker": "BRKB"})
        self.assertEqual(
            self._rows("SELECT ticker, dedupe_hash FROM account_activity"),
            [("BRKB", app_module._account_activity_dedupe_hash(renamed, 1))],
        )

    def test_reaches_a_portfolio_where_the_position_was_sold(self):
        self._seed([
            self._holding(2, "BRK/B", 30),
            self._buy(3, "BRK/B", "2023-06-01", 5, 320.0),
        ])
        self._repair()
        self.assertEqual(
            self._rows("SELECT profile_id, ticker FROM transactions"), [(3, "BRKB")],
        )

    def test_leaves_a_symbol_whose_new_spelling_is_already_held(self):
        self._seed([
            self._holding(2, "BRK/B", 30),
            self._holding(2, "BRKB", 10),
        ])
        renamed, skipped = self._repair()

        self.assertEqual(renamed, [])
        self.assertEqual(len(skipped), 1)
        self.assertIn("BRKB already has a holding", skipped[0])
        self.assertEqual(
            self._rows("SELECT ticker FROM all_account_info WHERE profile_id = 2 ORDER BY ticker"),
            [("BRK/B",), ("BRKB",)],
        )

    def test_nothing_to_do_without_a_slash(self):
        # A hyphen spelling works, so a holding someone named BRK-B is theirs
        # to keep; only an unusable slash is renamed for them.
        self._seed([self._holding(2, "BRKB", 5), self._holding(3, "BRK-B", 5)])
        self.assertEqual(self._repair(), ([], []))


class ExistingSpellingReimportTest(_DatabaseTest):
    """A trade an earlier import stored as BRK-B is still found by a re-import."""

    HISTORY = (
        "Run Date,Action,Symbol,Description,Type,Price ($),Quantity,Commission ($),Fees ($),Amount ($)\n"
        "03/14/2024,YOU BOUGHT BERKSHIRE HATHAWAY INC CLASS B (BRK-B) (Cash),BRK-B,"
        "BERKSHIRE HATHAWAY INC CLASS B,Cash,400,10,,,-4000\n"
    )

    def test_reimporting_a_brk_b_trade_adds_nothing(self):
        conn = self._get_connection()
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
            "VALUES (4, 'Fidelity Brokerage', 'fidelity', 1, 4)"
        )
        insert_equity_transaction(
            conn, "BRK-B", 4, "BUY", "2024-03-14", 10.0, 400.0,
            notes="BERKSHIRE HATHAWAY INC CLASS B",
        )
        conn.commit()
        conn.close()

        res = self.client.post(
            "/api/import/transactions?profile_id=4",
            data={
                "file": (io.BytesIO(self.HISTORY.encode("utf-8")), "History.csv"),
                "format": "fidelity_transactions",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(
            self._rows("SELECT ticker, shares FROM transactions WHERE profile_id = 4"),
            [("BRK-B", 10.0)],
        )


if __name__ == "__main__":
    unittest.main()
