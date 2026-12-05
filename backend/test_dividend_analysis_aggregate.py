"""Dividend Analysis on an aggregate reads every member account, not Owner."""

import datetime
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database


class DividendAnalysisAggregateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = self._get_connection()
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        for pid, name in ((1, "Owner"), (2, "Schwab"), (3, "Fidelity")):
            conn.execute("INSERT INTO profiles (id, name, display_order) VALUES (?, ?, ?)", (pid, name, pid))
        conn.execute("INSERT INTO aggregates (id, name) VALUES (9, 'All accounts')")
        conn.executemany(
            "INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (9, ?)", [(2,), (3,)],
        )
        conn.executemany(
            "INSERT INTO categories (id, name, profile_id, sort_order) VALUES (?, ?, ?, ?)",
            [(10, "Div", 2, 0), (11, "Growth", 2, 1), (20, "Div", 3, 0), (22, "Safe", 3, 2)],
        )
        conn.executemany(
            "INSERT INTO subcategories (id, category_id, name, profile_id) VALUES (?, ?, ?, ?)",
            [(100, 10, "Covered calls", 2), (200, 20, "Covered calls", 3), (201, 20, "BDCs", 3)],
        )
        # ticker, account, description, shares, cost, value, annual income, total received
        for ticker, pid, desc, qty, cost, value, annual, received in (
            ("JEPI", 2, "JPMorgan Equity Premium", 80, 4000, 4500, 480, 300),
            ("JEPI", 3, "JEPI (Fidelity)", 20, 1000, 1125, 96, 50),
            ("SCHD", 2, "Schwab US Dividend", 100, 2500, 2800, 100, 120),
            ("SCHD", 3, "SCHD (Fidelity)", 10, 260, 280, 10, 5),
            ("ARCC", 3, "Ares Capital", 50, 1000, 1050, 96, 40),
            ("SGOV", 3, "iShares 0-3M Treasury", 40, 4000, 4010, 200, 30),
        ):
            conn.execute(
                "INSERT INTO all_account_info (ticker, profile_id, description, quantity, purchase_value, "
                "current_value, estim_payment_per_year, approx_monthly_income, total_divs_received, "
                "div_frequency, current_price, div) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'M', ?, ?)",
                (ticker, pid, desc, qty, cost, value, annual, annual / 12, received,
                 value / qty, annual / qty / 12),
            )
        conn.executemany(
            "INSERT INTO ticker_categories (ticker, category_id, subcategory_id, profile_id) VALUES (?, ?, ?, ?)",
            [
                ("JEPI", 10, 100, 2), ("SCHD", 11, None, 2),
                ("JEPI", 20, 200, 3), ("ARCC", 20, 201, 3), ("SGOV", 22, None, 3),
                # The smaller SCHD holding is filed differently; the larger one wins.
                ("SCHD", 20, None, 3),
            ],
        )
        today = datetime.date.today()
        conn.executemany(
            "INSERT INTO monthly_payouts (year, month, amount, profile_id) VALUES (?, ?, ?, ?)",
            [(today.year, today.month, 70.0, 2), (today.year, today.month, 30.0, 3)],
        )
        conn.commit()
        conn.close()

        self._saved = (app_module.get_connection, app_module.app.testing,
                       getattr(app_module.app, "_db_initialized", False))
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()
        self._patches = [
            patch.object(app_module, "_chunked_yf_download", return_value=type("Raw", (), {"empty": True})()),
            patch.object(app_module, "get_dividend_safety_for_holdings", return_value={}),
            patch.object(app_module, "_build_cal_events", return_value=[]),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        (app_module.get_connection, app_module.app.testing, app_module.app._db_initialized) = self._saved
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _get(self, query):
        res = self.client.get(f"/api/dividend-analysis/data?{query}")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True)[:500])
        return res.get_json()

    def _rows(self, payload):
        return {row["ticker"]: row for row in payload["rows"]}

    def test_aggregate_reads_every_member_account(self):
        rows = self._rows(self._get("aggregate_id=9"))
        self.assertEqual(set(rows), {"JEPI", "SCHD", "ARCC", "SGOV"})

    def test_a_ticker_in_several_accounts_is_one_row_weighted_by_cost(self):
        jepi = self._rows(self._get("aggregate_id=9"))["JEPI"]
        self.assertAlmostEqual(jepi["quantity"], 100)
        self.assertAlmostEqual(jepi["purchase_value"], 5000)
        self.assertAlmostEqual(jepi["estim_payment_per_year"], 576)
        self.assertAlmostEqual(jepi["total_divs_received"], 350)
        # 576 / 5000, not the average of 12.0% and 9.6%.
        self.assertAlmostEqual(jepi["annual_yield_on_cost"], 0.1152)
        self.assertAlmostEqual(jepi["paid_for_itself"], 0.07)
        self.assertEqual(jepi["description"], "JPMorgan Equity Premium")

    def test_categories_combine_by_name_and_filter_the_rows(self):
        payload = self._get("aggregate_id=9")
        self.assertEqual([c["name"] for c in payload["categories"]], ["Div", "Growth", "Safe"])
        rows = self._rows(payload)
        self.assertEqual(rows["JEPI"]["category_name"], "Div")
        self.assertEqual(rows["JEPI"]["subcategory_name"], "Covered calls")
        self.assertEqual(rows["SCHD"]["category_name"], "Growth")
        self.assertEqual(rows["SGOV"]["category_name"], "Safe")

        div_id = next(c["id"] for c in payload["categories"] if c["name"] == "Div")
        div_rows = self._rows(self._get(f"aggregate_id=9&category={div_id}"))
        self.assertEqual(set(div_rows), {"JEPI", "ARCC"})

    def test_subcategory_filter_uses_the_combined_ids(self):
        payload = self._get("aggregate_id=9")
        div = next(c for c in payload["categories"] if c["name"] == "Div")
        covered = next(s["id"] for s in div["subcategories"] if s["name"] == "Covered calls")
        bdcs = next(s["id"] for s in div["subcategories"] if s["name"] == "BDCs")
        self.assertEqual(set(self._rows(self._get(f"aggregate_id=9&subcategory={covered}"))), {"JEPI"})
        self.assertEqual(set(self._rows(self._get(f"aggregate_id=9&subcategory={bdcs}"))), {"ARCC"})

    def test_this_months_payouts_add_up_across_accounts(self):
        payload = self._get("aggregate_id=9")
        self.assertAlmostEqual(payload["totals"]["actual_monthly_income"], 100.0)

    def test_a_non_payer_stays_empty_like_a_single_account(self):
        conn = self._get_connection()
        for pid, received in ((2, None), (3, None)):
            conn.execute(
                "INSERT INTO all_account_info (ticker, profile_id, description, quantity, purchase_value, "
                "current_value, total_divs_received, current_price) VALUES ('GLDX', ?, 'Gold', 5, 900, 1000, ?, 200)",
                (pid, received),
            )
        conn.execute("UPDATE all_account_info SET total_divs_received = NULL WHERE ticker = 'ARCC'")
        conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, description, quantity, purchase_value, "
            "current_value, total_divs_received, current_price) VALUES ('ARCC', 2, 'Ares Capital', 10, 200, 210, 8, 21)"
        )
        conn.commit()
        conn.close()
        single = self._rows(self._get("profile_id=2"))["GLDX"]
        combined = self._rows(self._get("aggregate_id=9"))
        self.assertIsNone(single["total_divs_received"])
        self.assertIsNone(combined["GLDX"]["total_divs_received"])
        self.assertAlmostEqual(combined["GLDX"]["purchase_value"], 1800)
        # One account with a value and one without sums to that value.
        self.assertAlmostEqual(combined["ARCC"]["total_divs_received"], 8)

    def test_a_single_account_still_reads_only_itself(self):
        payload = self._get("profile_id=2")
        rows = self._rows(payload)
        self.assertEqual(set(rows), {"JEPI", "SCHD"})
        self.assertAlmostEqual(rows["JEPI"]["purchase_value"], 4000)
        self.assertAlmostEqual(rows["JEPI"]["annual_yield_on_cost"], 0.12)
        self.assertEqual([c["name"] for c in payload["categories"]], ["Div", "Growth"])
        self.assertAlmostEqual(payload["totals"]["actual_monthly_income"], 70.0)


if __name__ == "__main__":
    unittest.main()
