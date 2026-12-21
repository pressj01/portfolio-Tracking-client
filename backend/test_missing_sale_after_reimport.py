"""Deleting a ticker's history and re-importing it without the sale.

The report: a position closed at the broker had its whole history deleted in
Transaction History -- the broker-imported sale included -- and only the
older buys and dividends were imported again. The account doesn't hold the
ticker, so no holding came back; the ledger has no sale, so no realized gain
did either. Transaction History still called every row "Closed position", and
the position showed up nowhere else.

Deleting leaves nothing behind (no lot allocations, no holding row), so the
rebuilt state is exactly what the ledger and the broker say. What was wrong is
calling unsold shares the account doesn't hold "closed": they are now flagged
as missing their sale, in Transaction History and in the import's response,
and adding the sale closes the position with its realized gain.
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


SNAPSHOT_DATE = "2026-10-01"
BROKER_ACCOUNT = 2
MANUAL_ACCOUNT = 3

# (date, side, shares, price, notes). Made-up ticker and figures.
OLD_BUYS = [
    ("2019-03-04", "BUY", 50, 40.0, ""),
    ("2019-06-21", "BUY", 0.6, 41.5, "[DRIP] Reinvest Shares"),
    ("2019-09-20", "BUY", 0.7, 42.25, "[DRIP] Reinvest Shares"),
]
BROKER_ROWS = [
    ("2020-03-20", "BUY", 0.8, 38.0, "[DRIP] Reinvest Shares"),
    ("2021-02-01", "SELL", 52.1, 47.0, ""),
]
OLD_DIVIDENDS = [("2019-06-21", 24.9), ("2019-09-20", 29.58)]
UNSOLD = 50 + 0.6 + 0.7


class MissingSaleAfterReimportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        database.ensure_tables_exist(conn)
        app_module._ensure_basis_columns(conn)
        conn.execute("DELETE FROM profiles")
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, positions_managed) VALUES "
            "(1, 'Owner', '', 0), (2, 'Joint', 'schwab', 1), (3, 'Manual', '', 0)"
        )
        # The broker account's latest positions file: one ticker still held.
        conn.execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, base_quantity, price_paid, purchase_value, "
            "current_price, current_value, import_date, broker_snapshot_date, broker_snapshot_at) "
            "VALUES ('HELDX', 2, 100, 100, 26, 2600, 27, 2700, ?, ?, ?)",
            (SNAPSHOT_DATE, SNAPSHOT_DATE, f"{SNAPSHOT_DATE} 20:00:00"),
        )
        # Both accounts: the full history, sale included -- a closed position.
        for pid in (BROKER_ACCOUNT, MANUAL_ACCOUNT):
            for day, side, shares, price, notes in [*OLD_BUYS, *BROKER_ROWS]:
                self._insert_txn(conn, "ZZDV", pid, side, day, shares, price, notes)
            # A second closed position that is never touched.
            self._insert_txn(conn, "ZZUT", pid, "BUY", "2019-01-02", 10, 30.0, "")
            self._insert_txn(conn, "ZZUT", pid, "SELL", "2020-01-02", 10, 33.0, "")
        conn.commit()
        conn.close()

        self._orig = {
            name: getattr(app_module, name)
            for name in (
                "get_connection", "populate_holdings", "populate_dividends",
                "populate_income_tracking", "_snapshot_nav_after_profile_update",
            )
        }
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        self._orig_db_path = config.DB_PATH
        config.DB_PATH = self.db_path
        app_module.get_connection = self._get_connection
        app_module.populate_holdings = lambda profile_id=None: None
        app_module.populate_dividends = lambda profile_id=None: None
        app_module.populate_income_tracking = lambda profile_id=None: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()
        # Settle realized gains the way an import would have.
        conn = self._get_connection()
        for pid in (BROKER_ACCOUNT, MANUAL_ACCOUNT):
            for ticker in ("ZZDV", "ZZUT"):
                app_module._refresh_transaction_realized_gains(ticker, pid, conn)
        conn.commit()
        conn.close()

    def tearDown(self):
        for name, value in self._orig.items():
            setattr(app_module, name, value)
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        config.DB_PATH = self._orig_db_path
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    @staticmethod
    def _insert_txn(conn, ticker, pid, side, day, shares, price, notes=""):
        conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, "
            "shares, price_per_share, fees, notes, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)",
            (ticker, pid, side, day, shares, price, notes, f"{SNAPSHOT_DATE} 19:00:00"),
        )

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _scalar(self, sql, params=()):
        conn = self._get_connection()
        try:
            return conn.execute(sql, params).fetchone()[0]
        finally:
            conn.close()

    def _holding(self, ticker, profile_id):
        conn = self._get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM all_account_info WHERE ticker = ? AND profile_id = ?",
                (ticker, profile_id),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def _history(self, profile_id):
        response = self.client.get(f"/api/transactions/history?profile_id={profile_id}")
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def _delete_whole_history(self, ticker, profile_id):
        history = self._history(profile_id)
        rows = [event for event in history["events"] if event["ticker"] == ticker]
        response = self.client.post(
            f"/api/transactions/bulk-delete?profile_id={profile_id}",
            json={
                "transactions": [
                    {"id": e["transaction_id"], "profile_id": e["profile_id"]}
                    for e in rows if e["record_type"] == "equity"
                ],
                "dividends": [
                    {"id": e["dividend_payment_id"], "profile_id": e["profile_id"]}
                    for e in rows if e["record_type"] == "dividend"
                ],
            },
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def _import_old_buys(self, profile_id):
        lines = ["Date,Ex Date,Coverage Start,Coverage End,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes"]
        for day, side, shares, price, notes in OLD_BUYS:
            lines.append(f"{day},,2019-01-01,2019-12-31,{side},ZZDV,{shares},{price},0,,{notes}")
        for day, amount in OLD_DIVIDENDS:
            lines.append(f"{day},{day},2019-01-01,2019-12-31,DIVIDEND,ZZDV,,,,{amount},Reinvest Dividend")
        content = "\n".join(lines) + "\n"
        response = self.client.post(
            f"/api/import/transactions?profile_id={profile_id}",
            data={
                "format": "generic_transactions",
                "file": (io.BytesIO(content.encode()), "old-buys.csv"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()

    def _ticker_events(self, history, ticker):
        return [event for event in history["events"] if event["ticker"] == ticker]

    def test_full_history_with_its_sale_is_a_closed_position(self):
        history = self._history(BROKER_ACCOUNT)
        events = self._ticker_events(history, "ZZDV")
        self.assertTrue(events)
        self.assertTrue(all(e["closed_position"] and not e["missing_sale"] for e in events))
        self.assertEqual(history["missing_sales"], [])

    def test_delete_all_then_reimport_without_sale_is_flagged_not_called_closed(self):
        deleted = self._delete_whole_history("ZZDV", BROKER_ACCOUNT)
        self.assertEqual(deleted["deleted_transactions"], len(OLD_BUYS) + len(BROKER_ROWS))

        # Deleting leaves no state behind for the re-import to attach to.
        self.assertEqual(self._scalar(
            "SELECT COUNT(*) FROM transactions WHERE ticker = 'ZZDV' AND profile_id = ?",
            (BROKER_ACCOUNT,),
        ), 0)
        self.assertEqual(self._scalar(
            "SELECT COUNT(*) FROM transaction_lot_allocations a "
            "LEFT JOIN transactions t ON t.id = a.sell_txn_id WHERE t.id IS NULL"
        ), 0)
        self.assertIsNone(self._holding("ZZDV", BROKER_ACCOUNT))

        result = self._import_old_buys(BROKER_ACCOUNT)
        self.assertEqual(result["inserted_buys"], len(OLD_BUYS))
        self.assertEqual(len(result["missing_sales"]), 1)
        missing = result["missing_sales"][0]
        self.assertEqual((missing["profile_id"], missing["ticker"]), (BROKER_ACCOUNT, "ZZDV"))
        self.assertAlmostEqual(missing["shares"], UNSOLD, places=6)
        self.assertIn("ZZDV", result["message"])
        self.assertIn("never sold", result["message"])

        # The positions file says the account doesn't hold it; the import
        # must not invent a holding from a ledger that is missing its sale.
        self.assertIsNone(self._holding("ZZDV", BROKER_ACCOUNT))

        history = self._history(BROKER_ACCOUNT)
        events = self._ticker_events(history, "ZZDV")
        self.assertEqual(len(events), len(OLD_BUYS) + len(OLD_DIVIDENDS))
        for event in events:
            self.assertTrue(event["missing_sale"], event)
            self.assertFalse(event["closed_position"], event)
        self.assertEqual(history["summary"]["missing_sale_events"], len(events))
        self.assertEqual(len(history["missing_sales"]), 1)
        self.assertEqual(history["missing_sales"][0]["account"], "Joint")
        self.assertAlmostEqual(history["missing_sales"][0]["shares"], UNSOLD, places=6)

        # The untouched closed position is still just closed.
        for event in self._ticker_events(history, "ZZUT"):
            self.assertTrue(event["closed_position"])
            self.assertFalse(event["missing_sale"])

    def test_adding_the_sale_closes_it_with_a_realized_gain(self):
        self._delete_whole_history("ZZDV", BROKER_ACCOUNT)
        self._import_old_buys(BROKER_ACCOUNT)

        response = self.client.post(
            f"/api/holdings/ZZDV/transactions?profile_id={BROKER_ACCOUNT}",
            json={
                "transaction_type": "SELL", "transaction_date": "2021-02-01",
                "shares": UNSOLD, "price_per_share": 47.0,
            },
        )
        self.assertIn(response.status_code, (200, 201), response.get_json())

        history = self._history(BROKER_ACCOUNT)
        self.assertEqual(history["missing_sales"], [])
        events = self._ticker_events(history, "ZZDV")
        self.assertTrue(all(e["closed_position"] and not e["missing_sale"] for e in events))
        sale = [e for e in events if e["transaction_type"] == "SELL"]
        self.assertEqual(len(sale), 1)
        cost = sum(shares * price for _, _, shares, price, _ in OLD_BUYS)
        self.assertAlmostEqual(sale[0]["realized_gain"], UNSOLD * 47.0 - cost, places=2)
        self.assertIsNone(self._holding("ZZDV", BROKER_ACCOUNT))

    def test_manual_account_reimport_rebuilds_an_open_holding(self):
        self._delete_whole_history("ZZDV", MANUAL_ACCOUNT)
        result = self._import_old_buys(MANUAL_ACCOUNT)

        # No broker file: the ledger is the position, so it is simply open.
        self.assertEqual(result["missing_sales"], [])
        holding = self._holding("ZZDV", MANUAL_ACCOUNT)
        self.assertIsNotNone(holding)
        self.assertAlmostEqual(holding["quantity"], UNSOLD, places=6)
        history = self._history(MANUAL_ACCOUNT)
        events = self._ticker_events(history, "ZZDV")
        self.assertTrue(events)
        self.assertTrue(all(not e["closed_position"] and not e["missing_sale"] for e in events))
        self.assertEqual(history["missing_sales"], [])


class MissingSaleDetectionTest(unittest.TestCase):
    """The round-trip rule on its own: what counts as a missing sale."""

    @staticmethod
    def _events(rows, ticker="ZZDV", profile_id=2):
        return [
            {"profile_id": profile_id, "ticker": ticker, "transaction_type": side,
             "transaction_date": day, "shares": shares}
            for day, side, shares in rows
        ]

    def test_drip_rounding_dust_after_a_sale_is_still_closed(self):
        events = self._events([
            ("2020-01-01", "BUY", 10.0),
            ("2020-04-01", "BUY", 0.254),
            ("2021-01-01", "SELL", 10.25),
        ])
        missing = app_module._mark_closed_position_events(events, [], set())
        self.assertEqual(missing, [])
        self.assertTrue(all(e["closed_position"] and not e["missing_sale"] for e in events))

    def test_sale_bigger_than_the_ledger_is_a_missing_opening_not_a_missing_sale(self):
        events = self._events([
            ("2020-04-01", "BUY", 1.0),
            ("2021-01-01", "SELL", 30.0),
        ])
        missing = app_module._mark_closed_position_events(events, [], set())
        self.assertEqual(missing, [])
        self.assertTrue(all(not e["missing_sale"] for e in events))

    def test_held_ticker_with_unsold_shares_is_open(self):
        events = self._events([("2020-01-01", "BUY", 10.0)])
        missing = app_module._mark_closed_position_events(events, [], {(2, "ZZDV")})
        self.assertEqual(missing, [])
        self.assertFalse(events[0]["closed_position"])
        self.assertFalse(events[0]["missing_sale"])

    def test_sold_out_then_rebought_and_not_held_flags_only_the_last_trip(self):
        events = self._events([
            ("2019-01-01", "BUY", 5.0),
            ("2019-06-01", "SELL", 5.0),
            ("2020-01-01", "BUY", 3.0),
        ])
        dividends = [
            {"profile_id": 2, "ticker": "ZZDV", "transaction_date": "2019-03-01"},
            {"profile_id": 2, "ticker": "ZZDV", "transaction_date": "2020-03-01"},
        ]
        missing = app_module._mark_closed_position_events(events, dividends, set())
        self.assertEqual(missing, [{"profile_id": 2, "ticker": "ZZDV", "shares": 3.0}])
        self.assertEqual([e["missing_sale"] for e in events], [False, False, True])
        self.assertEqual([e["closed_position"] for e in events], [True, True, False])
        self.assertEqual([d["missing_sale"] for d in dividends], [False, True])


class RenamedTickerLotTest(unittest.TestCase):
    """Trades under a former ticker or a CUSIP belong to the holding under the new symbol."""

    def test_old_ticker_trades_are_not_a_missing_sale(self):
        from unittest.mock import patch
        import market_symbols
        events = [
            {"profile_id": 2, "ticker": "OLDX", "transaction_type": "BUY", "shares": 10, "transaction_date": "2026-01-05"},
            {"profile_id": 2, "ticker": "NEWX", "transaction_type": "BUY", "shares": 5, "transaction_date": "2026-09-05"},
        ]
        dividends = [{"profile_id": 2, "ticker": "OLDX", "transaction_date": "2026-03-01"}]
        with patch.dict(market_symbols._ACCOUNTING_SYMBOL_ALIASES, {"OLDX": "NEWX", "037833100": "NEWX"}):
            missing = app_module._mark_closed_position_events([dict(e) for e in events], dividends, {(2, "037833100")})
            self.assertEqual(missing, [])
            self.assertFalse(dividends[0]["closed_position"])
            missing = app_module._mark_closed_position_events([dict(e) for e in events], [], set())
            self.assertEqual(missing, [{"profile_id": 2, "ticker": "NEWX", "shares": 15.0}])


if __name__ == "__main__":
    unittest.main()
