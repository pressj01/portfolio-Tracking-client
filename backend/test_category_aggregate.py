"""An aggregate's Portfolio breakdown combines its member accounts' categories."""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database


class AggregateCategoriesTest(unittest.TestCase):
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
            "INSERT INTO categories (id, name, target_pct, profile_id, sort_order) VALUES (?, ?, ?, ?, ?)",
            [
                (10, "Div", 50, 2, 0), (11, "Growth", 30, 2, 1),
                (20, "Div", 50, 3, 0), (21, "Growth", 40, 3, 1), (22, "Safe", None, 3, 2),
            ],
        )
        conn.executemany(
            "INSERT INTO subcategories (id, category_id, name, profile_id) VALUES (?, ?, ?, ?)",
            [(100, 10, "Covered calls", 2), (200, 20, "Covered calls", 3), (201, 20, "BDCs", 3)],
        )
        for pid, ticker, value, income, gain in (
            (2, "JEPI", 5000, 40, 10), (2, "SCHD", 3000, 9, 5),
            (3, "JEPI", 1000, 8, 0), (3, "ARCC", 2000, 16, 2), (3, "SGOV", 4000, 15, 0), (3, "SCHD", 500, 1.5, 5),
        ):
            conn.execute(
                "INSERT INTO all_account_info (ticker, profile_id, description, quantity, current_value, "
                "approx_monthly_income, div_frequency, nav_erosion_scope, gain_or_loss_percentage) "
                "VALUES (?, ?, ?, 10, ?, ?, 'M', 'auto', ?)",
                (ticker, pid, f"{ticker} fund", value, income, gain),
            )
        conn.executemany(
            "INSERT INTO ticker_categories (ticker, category_id, subcategory_id, profile_id) VALUES (?, ?, ?, ?)",
            [
                ("JEPI", 10, 100, 2), ("SCHD", 11, None, 2),
                ("JEPI", 20, 200, 3), ("ARCC", 20, 201, 3), ("SGOV", 22, None, 3),
                # The smaller holding of SCHD is filed differently.
                ("SCHD", 20, None, 3),
            ],
        )
        conn.commit()
        conn.close()

        self._saved = (app_module.get_connection, app_module.app.testing,
                       getattr(app_module.app, "_db_initialized", False))
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        (app_module.get_connection, app_module.app.testing, app_module.app._db_initialized) = self._saved
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def test_categories_with_the_same_name_are_one(self):
        res = self.client.get("/api/categories/data?aggregate_id=9")
        self.assertEqual(res.status_code, 200, res.get_json())
        data = res.get_json()
        cats = {c["name"]: c for c in data["categories"]}
        self.assertEqual(list(cats), ["Div", "Growth", "Safe"])
        self.assertEqual(
            {name: [(t["ticker"], t["current_value"]) for t in c["tickers"]] for name, c in cats.items()},
            {
                "Div": [("ARCC", 2000.0), ("JEPI", 6000.0)],
                "Growth": [("SCHD", 3500.0)],  # filed where most of it is held
                "Safe": [("SGOV", 4000.0)],
            },
        )
        # A target stands only when every account sets the same one.
        self.assertEqual((cats["Div"]["target_pct"], cats["Growth"]["target_pct"]), (50, None))
        self.assertEqual(data["total_value"], 15500.0)
        self.assertEqual(data["unallocated"], [])

        jepi = next(t for t in cats["Div"]["tickers"] if t["ticker"] == "JEPI")
        self.assertAlmostEqual(jepi["monthly_income"], 48.0)
        self.assertAlmostEqual(jepi["gain_or_loss_percentage"], 10 * 5000 / 6000)
        # Sub-categories with the same path are one, and assignments follow.
        subs = {s["name"]: s["id"] for s in cats["Div"]["subcategories"]}
        self.assertEqual(sorted(subs), ["BDCs", "Covered calls"])
        self.assertEqual(jepi["subcategory_id"], subs["Covered calls"])

    def test_editing_a_holding_maps_a_combined_sub_category_to_its_account(self):
        conn = self._get_connection()
        try:
            # Fidelity's own "Covered calls" stands in for the combined one (Schwab's id).
            self.assertEqual(app_module._holding_payload_subcategory_id(conn, 3, 20, {"subcategory_id": 100}), 200)
            self.assertEqual(app_module._holding_payload_subcategory_id(conn, 2, 10, {"subcategory_id": 100}), 100)
            self.assertIsNone(app_module._holding_payload_subcategory_id(conn, 2, 10, {"subcategory_id": 201}))
        finally:
            conn.close()

    def test_reading_an_aggregate_writes_nothing(self):
        self.client.get("/api/categories/data?aggregate_id=9")
        conn = self._get_connection()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM categories WHERE profile_id = 1").fetchone()[0], 0)
            self.assertIsNone(conn.execute(
                "SELECT 1 FROM settings WHERE key LIKE 'categories_seeded_%'"
            ).fetchone())
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
