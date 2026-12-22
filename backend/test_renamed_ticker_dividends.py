"""A renamed fund's history counted once, and YTD dividends from the ledger.

After TUGN became SEPQ, a Schwab export reported the June-July trades and
payments again under SEPQ and they were stored twice. Imports now match
across a fund's tickers; migration 13 removes the copies already stored.
Separately, the price refresh overwrote year-to-date dividends with a market
estimate (a Roth IRA's SEPQ showed $0 against $184.81 paid); holdings whose
payments are recorded now take it from the ledger.
"""

import datetime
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
import schema_migrations

YEAR = datetime.date.today().year


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    database.ensure_tables_exist(conn)
    return conn


def _pay(conn, ticker, pid, date, amount, source="schwab_transactions"):
    conn.execute(
        "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?, ?, ?, ?, ?)",
        (ticker, pid, date, amount, source),
    )


def _buy(conn, ticker, pid, date, shares, price, dedupe):
    conn.execute(
        "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, "
        "price_per_share, fees, dedupe_hash) VALUES (?, ?, 'BUY', ?, ?, ?, 0, ?)",
        (ticker, pid, date, shares, price, dedupe),
    )


class MigrationTest(unittest.TestCase):
    def test_copies_under_the_old_ticker_go_and_the_rest_stays(self):
        conn = _db()
        _pay(conn, "TUGN", 9, "2026-06-26", 34.37)
        _pay(conn, "SEPQ", 9, "2026-06-26", 34.37)
        _pay(conn, "TUGN", 9, "2026-05-29", 30.00)   # before the rename: no twin, kept
        _pay(conn, "WPAY", 9, "2026-06-26", 12.00)   # another rename, no twin, kept
        _buy(conn, "TUGN", 9, "2026-06-18", 125, 28.58, "a")
        _buy(conn, "TUGN", 9, "2026-06-18", 125, 28.58, "b")  # two identical fills...
        _buy(conn, "SEPQ", 9, "2026-06-18", 125, 28.58, "c")  # ...one reported again
        _buy(conn, "SEPQ", 6, "2026-06-18", 125, 28.58, "d")  # another account's own trade

        schema_migrations._renamed_ticker_duplicates(conn)

        self.assertEqual(
            [tuple(r) for r in conn.execute("SELECT ticker, payment_date FROM dividend_payments ORDER BY ticker, payment_date")],
            [("SEPQ", "2026-06-26"), ("TUGN", "2026-05-29"), ("WPAY", "2026-06-26")],
        )
        self.assertEqual(
            [tuple(r) for r in conn.execute("SELECT profile_id, ticker FROM transactions ORDER BY profile_id, ticker")],
            [(6, "SEPQ"), (9, "SEPQ"), (9, "TUGN")],
        )

    def test_a_broker_payment_is_kept_over_an_estimate_under_either_ticker(self):
        conn = _db()
        _pay(conn, "TUGN", 9, "2026-06-26", 34.37)                         # broker, old ticker
        _pay(conn, "SEPQ", 9, "2026-06-26", 34.37, "refresh_estimate")     # estimate, new ticker
        _pay(conn, "TUGN", 6, "2026-07-24", 61.44, "refresh_estimate")     # estimate, old ticker
        _pay(conn, "SEPQ", 6, "2026-07-24", 61.44)                         # broker, new ticker
        schema_migrations._renamed_ticker_duplicates(conn)
        self.assertEqual(
            [tuple(r) for r in conn.execute("SELECT profile_id, ticker, source FROM dividend_payments ORDER BY profile_id")],
            [(6, "SEPQ", "schwab_transactions"), (9, "TUGN", "schwab_transactions")],
        )

    def test_it_is_registered(self):
        self.assertIn(13, {m.version for m in schema_migrations.MIGRATIONS})


class RecordedYtdTest(unittest.TestCase):
    def test_ledger_payments_under_every_ticker_plus_estimates(self):
        conn = _db()
        _pay(conn, "SEPQ", 9, f"{YEAR}-06-26", 34.37)
        _pay(conn, "TUGN", 9, f"{YEAR}-05-29", 30.00)
        _pay(conn, "SEPQ", 9, f"{YEAR}-12-02", 12.50, "refresh_estimate")
        _pay(conn, "SEPQ", 9, f"{YEAR - 1}-12-29", 40.00)
        _pay(conn, "SCHD", 9, f"{YEAR}-12-02", 9.00, "refresh_estimate")  # estimates only
        ytd = app_module._recorded_ytd_dividends(conn, [(9, "SEPQ"), (9, "SCHD"), (9, "JEPI")])
        self.assertEqual(ytd, {(9, "SEPQ"): 76.87})

    def test_an_estimate_of_a_recorded_payment_is_not_counted_again(self):
        conn = _db()
        conn.execute("INSERT INTO all_account_info (ticker, profile_id, quantity, div_frequency) VALUES ('SEPQ', 9, 50, 'M')")
        _pay(conn, "TUGN", 9, f"{YEAR}-06-26", 34.37)
        _pay(conn, "SEPQ", 9, f"{YEAR}-06-27", 35.00, "refresh_estimate")  # the same distribution
        _pay(conn, "SEPQ", 9, f"{YEAR}-07-28", 35.00, "refresh_estimate")  # the next one, not yet imported
        ytd = app_module._recorded_ytd_dividends(conn, [(9, "SEPQ")])
        self.assertEqual(ytd, {(9, "SEPQ"): 69.37})


class ImportTest(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.db_path = handle.name
        conn = sqlite3.connect(self.db_path)
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
            "VALUES (1, 'Owner', '', 1, 1), (2, 'Roth IRA', 'schwab', 1, 2)"
        )
        conn.execute("INSERT INTO all_account_info (ticker, profile_id, quantity) VALUES ('SEPQ', 2, 126.2485)")
        conn.commit()
        conn.close()
        self._saved = (app_module.get_connection, app_module._create_import_backup,
                       app_module.app.testing, getattr(app_module.app, "_db_initialized", False), config.DB_PATH)
        config.DB_PATH = self.db_path
        app_module.get_connection = self._connect
        app_module._create_import_backup = lambda profile_id=None: None
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        (app_module.get_connection, app_module._create_import_backup,
         app_module.app.testing, app_module.app._db_initialized, config.DB_PATH) = self._saved
        Path(self.db_path).unlink(missing_ok=True)

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _import(self, symbol):
        content = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            f"06/18/2026,Buy,{symbol},STF TACTICAL GROWTH & INCOME ETF,125,$28.58,,-$3572.50",
            f"06/26/2026,Cash Dividend,{symbol},STF TACTICAL GROWTH & INCOME ETF,,,,$34.37",
        ]).encode("utf-8")
        response = self.client.post("/api/import/transactions?profile_id=2", data={
            "file": (io.BytesIO(content), "Roth_Transactions.csv"), "format": "schwab_transactions",
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 200, response.get_json())

    def _rows(self, sql):
        conn = self._connect()
        try:
            return [tuple(r) for r in conn.execute(sql)]
        finally:
            conn.close()

    def test_history_reported_again_under_the_new_ticker_is_not_stored_twice(self):
        self._import("TUGN")
        self._import("SEPQ")
        self.assertEqual(self._rows("SELECT ticker FROM transactions WHERE profile_id = 2"), [("TUGN",)])
        self.assertEqual(self._rows("SELECT ticker, amount FROM dividend_payments WHERE profile_id = 2"), [("TUGN", 34.37)])
        # ...and the position counts that payment as its own.
        self.assertEqual(
            self._rows("SELECT total_divs_received FROM all_account_info WHERE profile_id = 2 AND ticker = 'SEPQ'"),
            [(34.37,)],
        )


if __name__ == "__main__":
    unittest.main()
