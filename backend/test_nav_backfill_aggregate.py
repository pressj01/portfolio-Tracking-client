"""Backfill History and Repair Chart on an aggregate replay each member account."""

import datetime
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import config
import database

PRICES = {"AAA": 10.0, "BBB": 20.0}


def fake_download(symbols, **_kwargs):
    days = pd.bdate_range("2026-11-02", "2026-11-20")
    data = {}
    for symbol in symbols.split():
        # Yahoo has no history for some money-market funds.
        data[("Close", symbol)] = [PRICES.get(symbol, float("nan"))] * len(days)
        data[("Stock Splits", symbol)] = [0.0] * len(days)
    return pd.DataFrame(data, index=days)


class AggregateNavBackfillTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        self.db_path = tmp.name
        conn = self.connect()
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        for pid, name in ((1, "Owner"), (2, "Broker A"), (3, "Broker B"), (4, "Empty")):
            conn.execute(
                "INSERT INTO profiles (id, name, include_in_owner, display_order, positions_managed) "
                "VALUES (?, ?, 0, ?, ?)",
                (pid, name, pid, int(pid != 1)),
            )
        conn.execute("INSERT INTO aggregates (id, name) VALUES (9, 'All accounts')")
        conn.execute("INSERT INTO aggregates (id, name) VALUES (10, 'With an empty account')")
        conn.executemany(
            "INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (?, ?)",
            [(9, 2), (9, 3), (10, 2), (10, 4)],
        )
        conn.executemany(
            "INSERT INTO all_account_info (ticker, profile_id, quantity) VALUES (?, ?, ?)",
            [("AAA", 2, 10), ("BBB", 3, 5), ("AAA", 4, 1)],
        )
        # Broker A held 6 shares before buying 4 more; Broker B opened on Nov 9.
        conn.executemany(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share) "
            "VALUES (?, ?, 'BUY', ?, ?, 10)",
            [("AAA", 2, "2026-11-05", 4), ("BBB", 3, "2026-11-09", 5)],
        )
        conn.executemany(
            "INSERT INTO portfolio_nav (profile_id, nav_date, total_value, source) VALUES (?, '2026-11-20', ?, 'close')",
            [(2, 101.0), (3, 102.0)],
        )
        conn.commit()
        conn.close()

        self._saved = (
            app_module.get_connection, app_module._chunked_yf_download, app_module._create_import_backup,
            app_module.app.testing, getattr(app_module.app, "_db_initialized", False), config.DB_PATH,
        )
        config.DB_PATH = self.db_path
        app_module.get_connection = self.connect
        app_module._chunked_yf_download = fake_download
        app_module._create_import_backup = lambda profile_id=None: None
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        (
            app_module.get_connection, app_module._chunked_yf_download, app_module._create_import_backup,
            app_module.app.testing, app_module.app._db_initialized, config.DB_PATH,
        ) = self._saved
        Path(self.db_path).unlink(missing_ok=True)

    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def nav(self, pid):
        conn = self.connect()
        try:
            return {
                row["nav_date"]: (row["total_value"], row["source"])
                for row in conn.execute(
                    "SELECT nav_date, total_value, source FROM portfolio_nav WHERE profile_id = ?", (pid,)
                )
            }
        finally:
            conn.close()

    def test_backfill_fills_each_member_and_reports_where_the_combined_chart_starts(self):
        res = self.client.post("/api/nav/backfill?aggregate_id=9")
        self.assertEqual(res.status_code, 200, res.get_json())
        body = res.get_json()
        # 14 trading days Nov 2-19 for Broker A; 9 from Nov 9 for Broker B.
        self.assertEqual(body["rows_added"], 23)
        self.assertEqual(body["start_date"], "2026-11-09")
        self.assertIn("2026-11-09", body["message"])
        self.assertIn("Broker B starts last", body["message"])
        self.assertEqual(body["skipped"], [])

        a, b = self.nav(2), self.nav(3)
        self.assertEqual(a["2026-11-04"], (60.0, "backfill"))   # 6 shares before the buy
        self.assertEqual(a["2026-11-05"], (100.0, "backfill"))
        self.assertEqual(a["2026-11-20"], (101.0, "close"))     # recorded day untouched
        self.assertNotIn("2026-11-06", b)
        self.assertEqual(b["2026-11-09"], (100.0, "backfill"))
        self.assertEqual(self.nav(1), {})                       # Owner is not written

        history = self.client.get("/api/nav/history?aggregate_id=9").get_json()
        self.assertEqual(len(history), 10)                      # Nov 9-20, both accounts

    def test_a_member_that_cannot_be_replayed_is_reported_not_fatal(self):
        res = self.client.post("/api/nav/backfill?aggregate_id=10")
        self.assertEqual(res.status_code, 200, res.get_json())
        body = res.get_json()
        self.assertEqual(body["rows_added"], 14)
        self.assertEqual(body["skipped"], ["Empty: No transactions found to backfill from."])
        self.assertIn("Skipped Empty", body["message"])

    def test_a_single_account_with_nothing_to_replay_explains_why(self):
        res = self.client.post("/api/nav/backfill?profile_id=1")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.get_json()["error"], "No transactions found to backfill from.")

    def test_an_unpriced_money_market_fund_counts_at_a_dollar_a_share(self):
        conn = self.connect()
        conn.execute(
            "INSERT INTO profiles (id, name, include_in_owner, display_order, positions_managed) "
            "VALUES (5, '401k', 0, 5, 1)"
        )
        conn.executemany(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, description) VALUES (?, 5, ?, ?)",
            [("AAA", 10, "Index fund"), ("MMKXX", 1000, "GOVT MONEY MARKET")],
        )
        # An exchange moved $900 into the money market on Nov 11.
        conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share) "
            "VALUES ('MMKXX', 5, 'BUY', '2026-11-11', 900, 1)"
        )
        conn.commit()
        conn.close()
        res = self.client.post("/api/nav/backfill?profile_id=5")
        self.assertEqual(res.status_code, 200, res.get_json())
        nav = self.nav(5)
        self.assertEqual(nav["2026-11-10"], (200.0, "backfill"))
        self.assertEqual(nav["2026-11-12"], (1100.0, "backfill"))

    def test_a_fund_yahoo_cannot_price_is_valued_at_its_own_trade_prices(self):
        # A 401(k) plan's internal fund has no public ticker.
        conn = self.connect()
        conn.execute(
            "INSERT INTO profiles (id, name, include_in_owner, display_order, positions_managed) "
            "VALUES (6, 'Plan', 0, 6, 1)"
        )
        conn.execute("INSERT INTO all_account_info (ticker, profile_id, quantity) VALUES ('AAA', 6, 10)")
        conn.executemany(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share) "
            "VALUES ('PLANFUND', 6, ?, ?, ?, ?)",
            [("BUY", "2026-11-03", 101, 26.0), ("SELL", "2026-11-10", 1, 27.0), ("SELL", "2026-11-16", 100, 28.0)],
        )
        conn.commit()
        conn.close()
        res = self.client.post("/api/nav/backfill?profile_id=6")
        self.assertEqual(res.status_code, 200, res.get_json())
        nav = {day: value for day, (value, _source) in self.nav(6).items()}
        self.assertEqual(nav["2026-11-02"], 100.0)   # before the fund was bought
        # 101 units 6/7 of the way from the Nov 3 price ($26) to Nov 10's ($27).
        self.assertEqual(nav["2026-11-09"], round(100 + 101 * (26 + 6 / 7), 2))
        # 100 units 2/6 of the way from $27 (Nov 10) to $28 (Nov 16).
        self.assertEqual(nav["2026-11-12"], round(100 + 100 * (27 + 1.0 * 2 / 6), 2))
        self.assertEqual(nav["2026-11-16"], 100.0)   # exchanged out

    def test_a_held_unpriced_fund_heads_toward_its_current_price(self):
        txns = [("INTF", "BUY", "2026-11-02", 10, 20.0)]
        days = pd.bdate_range("2026-11-02", "2026-11-12")
        prices = app_module._trade_price_series(
            txns, "INTF", days, latest_price=30.0, today=datetime.date(2026, 11, 12),
        )
        self.assertEqual((prices[0], prices[-1]), (20.0, 30.0))
        # Nov 6 is 4 of the 10 days from the Nov 2 trade to today.
        self.assertAlmostEqual(prices[list(days).index(pd.Timestamp("2026-11-06"))], 24.0)
        # Without a current price the last trade price holds.
        self.assertEqual(app_module._trade_price_series(txns, "INTF", days)[-1], 20.0)

    def test_owner_combining_accounts_is_backfilled_from_them(self):
        conn = self.connect()
        conn.execute("UPDATE profiles SET owner_active = 1 WHERE id = 1")
        conn.execute("UPDATE profiles SET include_in_owner = 1 WHERE id IN (2, 3)")
        conn.execute("INSERT INTO portfolio_nav (profile_id, nav_date, total_value, source) VALUES (1, '2026-11-20', 203, 'close')")
        conn.commit()
        conn.close()
        res = self.client.post("/api/nav/backfill?profile_id=1")
        self.assertEqual(res.status_code, 200, res.get_json())
        owner = self.nav(1)
        # Each day both accounts have a value gets their sum; the recorded day stays.
        self.assertEqual(owner["2026-11-09"], (200.0, "backfill"))
        self.assertEqual(owner["2026-11-20"], (203.0, "close"))
        self.assertNotIn("2026-11-06", owner)  # Broker B had not opened yet

    def test_repair_keeps_untagged_points_on_a_broker_account(self):
        conn = self.connect()
        conn.execute("INSERT INTO portfolio_nav (profile_id, nav_date, total_value) VALUES (2, '2026-11-06', 555)")
        conn.commit()
        conn.close()
        self.client.post("/api/nav/backfill?profile_id=2")
        res = self.client.post("/api/nav/repair?profile_id=2")
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(self.nav(2)["2026-11-06"], (555.0, None))
        self.assertEqual(self.nav(2)["2026-11-05"], (100.0, "backfill"))

    def test_repair_rebuilds_each_member_and_keeps_recorded_days(self):
        self.client.post("/api/nav/backfill?aggregate_id=9")
        conn = self.connect()
        conn.execute("UPDATE portfolio_nav SET total_value = 999 WHERE profile_id = 3 AND nav_date = '2026-11-10'")
        conn.commit()
        conn.close()

        res = self.client.post("/api/nav/repair?aggregate_id=9")
        self.assertEqual(res.status_code, 200, res.get_json())
        body = res.get_json()
        self.assertEqual((body["deleted"], body["rows_added"]), (23, 23))
        self.assertIn("Repaired chart for 2 accounts", body["message"])
        self.assertEqual(self.nav(3)["2026-11-10"], (100.0, "backfill"))
        self.assertEqual(self.nav(3)["2026-11-20"], (102.0, "close"))


if __name__ == "__main__":
    unittest.main()
