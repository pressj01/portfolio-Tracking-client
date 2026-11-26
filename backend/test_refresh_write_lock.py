"""A price refresh must not hold a database write open across Yahoo calls.

When a holding came back unpriced and Yahoo reported it under a new symbol,
the refresh updated its description right away. That UPDATE opened a write
transaction on the refresh's connection, and every Yahoo lookup still to come
kept it open: for minutes, every other write in the app waited on it and then
failed with "Database is busy".
"""

import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import test_extended_hours_prices as harness

RENAMED = {"OLDA": "NEWA", "OLDB": "NEWB"}
NAMES = {"NEWA": "New Fund A", "NEWB": "New Fund B"}


class _FakeTicker:
    def __init__(self, symbol):
        self.symbol = symbol
        if symbol in RENAMED:
            self.info = {"symbol": RENAMED[symbol]}
        elif symbol in NAMES:
            self.info = {"symbol": symbol, "longName": NAMES[symbol]}
        else:
            self.info = {"symbol": symbol}


class RefreshWriteLockTest(harness._Base):
    def setUp(self):
        super().setUp()
        conn = self._get_connection()
        try:
            for ticker in ("UTF", "OLDA", "OLDB"):
                conn.execute(
                    """INSERT INTO all_account_info
                       (ticker, profile_id, description, quantity, price_paid, current_price,
                        purchase_value, current_value, purchase_date, base_quantity, import_date,
                        div, div_frequency, reinvest)
                       VALUES (?, 2, ?, 10, 20, 24.0, 200, 240, '2026-01-02', 10,
                               '2026-01-02', 0, 'M', 'N')""",
                    (ticker, ticker),
                )
            conn.commit()
        finally:
            conn.close()

    def _write_lock_free(self):
        probe = sqlite3.connect(self.db_path, timeout=0)
        try:
            probe.execute("BEGIN IMMEDIATE")
            probe.rollback()
            return True
        except sqlite3.OperationalError:
            return False
        finally:
            probe.close()

    def test_no_write_is_held_while_yahoo_is_asked_about_renamed_symbols(self):
        dates = pd.to_datetime(["2026-10-12", "2026-10-13"])
        batch = pd.concat({
            "Close": pd.DataFrame({"UTF": [24.11, 24.008]}, index=dates),
            "Dividends": pd.DataFrame({"UTF": [0.0, 0.0]}, index=dates),
        }, axis=1)

        def download(tickers, *args, **kwargs):
            symbols = tickers.split() if isinstance(tickers, str) else list(tickers)
            return batch if "UTF" in symbols else pd.DataFrame()

        lock_free_at_lookup = []

        def yf_ticker(symbol, *args, **kwargs):
            lock_free_at_lookup.append((symbol, self._write_lock_free()))
            return _FakeTicker(symbol)

        report = {"sessions": (harness.PRIOR, harness.LATEST), "repriced": [], "stale": {}}
        with patch.object(app_module, "_chunked_yf_download", side_effect=download), \
                patch.object(app_module, "_yf_ticker", side_effect=yf_ticker), \
                patch.object(app_module, "_align_refresh_sessions", return_value=report), \
                patch.object(app_module.yahoo_gateway, "call", side_effect=RuntimeError("offline")), \
                patch.object(app_module.yahoo_gateway, "recall", return_value=None), \
                patch.object(app_module.yahoo_gateway, "remember"):
            res = self.client.post("/api/refresh?profile_id=2")

        self.assertEqual(res.status_code, 200, res.get_json())
        looked_up = {symbol for symbol, _free in lock_free_at_lookup}
        self.assertTrue({"OLDA", "OLDB", "NEWA", "NEWB"} <= looked_up, lock_free_at_lookup)
        self.assertEqual(
            [entry for entry in lock_free_at_lookup if not entry[1]], [],
            "a Yahoo lookup ran while the refresh held the database write lock",
        )
        # The descriptions still land, with the refresh's other writes.
        conn = self._get_connection()
        try:
            rows = dict(conn.execute(
                "SELECT ticker, description FROM all_account_info WHERE profile_id = 2"
            ).fetchall())
        finally:
            conn.close()
        self.assertEqual(rows["OLDA"], "New Fund A")
        self.assertEqual(rows["OLDB"], "New Fund B")
        self.assertEqual(rows["UTF"], "UTF")


if __name__ == "__main__":
    unittest.main()
