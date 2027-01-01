import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database


class OwnerCategorySyncTest(unittest.TestCase):
    """Covers Sync from Accounts on Owner's Categories screen: Owner picks up
    the categories and sub-categories its included accounts use, their
    value-weighted targets, and where each holding is assigned."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        database.ensure_tables_exist(conn)
        conn.execute(
            "INSERT OR REPLACE INTO profiles (id, name, include_in_owner, owner_active) "
            "VALUES (1, 'Owner', 1, 1)"
        )
        for pid, name, included in [(2, "Brokerage", 1), (3, "IRA", 1), (4, "Kids", 0)]:
            conn.execute(
                "INSERT INTO profiles (id, name, include_in_owner) VALUES (?, ?, ?)",
                (pid, name, included),
            )
        holdings = [
            (2, "GLD", 4000), (2, "SCHD", 2000),  # Brokerage: $6,000
            (3, "GLD", 1000), (3, "JEPI", 3000),  # IRA: $4,000
            (4, "BTC", 9000),                     # Kids: not in Owner
        ]
        for pid, ticker, value in holdings:
            conn.execute(
                "INSERT INTO all_account_info "
                "(ticker, profile_id, description, classification_type, quantity, current_value, "
                " approx_monthly_income, div_frequency, nav_erosion_scope, gain_or_loss_percentage) "
                "VALUES (?, ?, ?, 'ETF', 10, ?, 0, 'M', 'auto', 0)",
                (ticker, pid, f"{ticker} fund", value),
            )

        # Brokerage: Metals 40% (Gold 75% › Miners 50%, Silver 25%), Anchors 60%.
        self._cat(conn, 20, 2, "Metals", 40, 0)
        self._cat(conn, 21, 2, "Anchors", 60, 1)
        self._sub(conn, 200, 2, 20, None, "Gold", 75, 0)
        self._sub(conn, 201, 2, 20, 200, "Miners", 50, 0)
        self._sub(conn, 202, 2, 20, None, "Silver", 25, 1)
        self._assign(conn, 2, "GLD", 20, 200)
        self._assign(conn, 2, "SCHD", 21)

        # IRA: "metals" (other case) 10% with Gold 100%, Income 90%. Its GLD
        # sits straight in Metals, which disagrees with the bigger Brokerage.
        self._cat(conn, 30, 3, "metals ", 10, 1)
        self._cat(conn, 31, 3, "Income", 90, 0)
        self._sub(conn, 300, 3, 30, None, "Gold", 100, 0)
        self._assign(conn, 3, "GLD", 30)
        self._assign(conn, 3, "JEPI", 31)

        # Kids is not included in Owner, so none of this should reach it.
        self._cat(conn, 40, 4, "Crypto", 100, 0)
        self._assign(conn, 4, "BTC", 40)

        # Owner already has Anchors (its own target) and a Legacy bucket no
        # account uses; SCHD is in Legacy there.
        self._cat(conn, 10, 1, "Anchors", 5, 0)
        self._cat(conn, 11, 1, "Legacy", 7, 1)
        self._assign(conn, 1, "SCHD", 11)
        self._assign(conn, 1, "OLD", 11)
        conn.commit()
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        app_module.get_connection = self._orig_get_connection
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    @staticmethod
    def _cat(conn, cat_id, pid, name, target, sort_order):
        conn.execute(
            "INSERT INTO categories (id, name, target_pct, profile_id, sort_order) VALUES (?, ?, ?, ?, ?)",
            (cat_id, name, target, pid, sort_order),
        )

    @staticmethod
    def _sub(conn, sub_id, pid, cat_id, parent_id, name, target, sort_order):
        conn.execute(
            "INSERT INTO subcategories (id, category_id, parent_id, name, target_pct, profile_id, sort_order) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sub_id, cat_id, parent_id, name, target, pid, sort_order),
        )

    @staticmethod
    def _assign(conn, pid, ticker, cat_id, sub_id=None):
        conn.execute(
            "INSERT INTO ticker_categories (ticker, category_id, subcategory_id, profile_id) VALUES (?, ?, ?, ?)",
            (ticker, cat_id, sub_id, pid),
        )

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _sync(self, profile_id=1, **body):
        return self.client.post(
            f"/api/categories/sync-from-accounts?profile_id={profile_id}", json=body
        )

    def _owner_categories(self):
        conn = self._get_connection()
        try:
            return {
                r["name"]: r["target_pct"]
                for r in conn.execute(
                    "SELECT name, target_pct FROM categories WHERE profile_id = 1 ORDER BY sort_order"
                ).fetchall()
            }
        finally:
            conn.close()

    def _owner_paths(self):
        """{"Metals›Gold›Miners": target} for Owner's sub-categories."""
        conn = self._get_connection()
        try:
            cats = {r["id"]: r["name"] for r in conn.execute(
                "SELECT id, name FROM categories WHERE profile_id = 1").fetchall()}
            subs = {r["id"]: dict(r) for r in conn.execute(
                "SELECT id, category_id, parent_id, name, target_pct FROM subcategories "
                "WHERE profile_id = 1").fetchall()}
        finally:
            conn.close()

        def path(sub):
            parts = [sub["name"]]
            while sub["parent_id"] is not None:
                sub = subs[sub["parent_id"]]
                parts.append(sub["name"])
            return "›".join([cats[sub["category_id"]], *reversed(parts)])

        return {path(s): s["target_pct"] for s in subs.values()}

    def _owner_assignments(self):
        conn = self._get_connection()
        try:
            rows = conn.execute(
                """SELECT tc.ticker, c.name AS category, s.name AS sub
                   FROM ticker_categories tc
                   JOIN categories c ON c.id = tc.category_id
                   LEFT JOIN subcategories s ON s.id = tc.subcategory_id
                   WHERE tc.profile_id = 1"""
            ).fetchall()
            return {r["ticker"]: (r["category"], r["sub"]) for r in rows}
        finally:
            conn.close()

    def test_adds_missing_categories_and_nested_subcategories(self):
        res = self._sync()
        self.assertEqual(res.status_code, 200, res.get_json())
        body = res.get_json()
        self.assertEqual(body["categories_created"], 2)   # Metals, Income
        self.assertEqual(body["subcategories_created"], 3)  # Gold, Miners, Silver
        self.assertEqual(
            sorted(self._owner_categories()), ["Anchors", "Income", "Legacy", "Metals"]
        )
        self.assertEqual(
            sorted(self._owner_paths()), ["Metals›Gold", "Metals›Gold›Miners", "Metals›Silver"]
        )

    def test_names_match_without_regard_to_case_or_spaces(self):
        self._sync()
        names = list(self._owner_categories())
        self.assertEqual(names.count("Metals"), 1)
        self.assertNotIn("metals", [n.strip() for n in names if n != "Metals"])

    def test_excluded_accounts_are_ignored(self):
        self._sync()
        self.assertNotIn("Crypto", self._owner_categories())
        self.assertNotIn("BTC", self._owner_assignments())

    def test_category_targets_are_value_weighted(self):
        self._sync()
        cats = self._owner_categories()
        # Metals: ($6,000 × 40% + $4,000 × 10%) / $10,000
        self.assertAlmostEqual(cats["Metals"], 28.0)
        # Anchors only in Brokerage: $6,000 × 60% / $10,000 replaces Owner's 5%
        self.assertAlmostEqual(cats["Anchors"], 36.0)
        self.assertAlmostEqual(cats["Income"], 36.0)
        # No account uses Legacy, so Owner keeps its own target.
        self.assertAlmostEqual(cats["Legacy"], 7.0)

    def test_subcategory_targets_are_a_share_of_their_parent(self):
        self._sync()
        paths = self._owner_paths()
        # Gold dollars: 6000×.40×.75 + 4000×.10×1.00 = 2200 of Metals' 2800
        self.assertAlmostEqual(paths["Metals›Gold"], 78.57)
        self.assertAlmostEqual(paths["Metals›Silver"], 21.43)
        # Miners: 2200 → 6000×.40×.75×.50 = 900 of Gold's 2200
        self.assertAlmostEqual(paths["Metals›Gold›Miners"], 40.91)

    def test_holdings_follow_the_account_holding_the_most(self):
        res = self._sync()
        body = res.get_json()
        assigned = self._owner_assignments()
        self.assertEqual(assigned["GLD"], ("Metals", "Gold"))   # Brokerage holds $4,000 vs $1,000
        self.assertEqual(assigned["SCHD"], ("Anchors", None))   # moved out of Legacy
        self.assertEqual(assigned["JEPI"], ("Income", None))
        self.assertEqual(assigned["OLD"], ("Legacy", None))     # no account has it: untouched
        self.assertEqual(body["assignments_changed"], 3)
        self.assertEqual([c["ticker"] for c in body["conflicts"]], ["GLD"])
        self.assertEqual(body["conflicts"][0]["from_account"], "Brokerage")
        self.assertEqual(body["conflicts"][0]["others"], ["Metals (IRA)"])

    def test_dry_run_reports_without_saving(self):
        before = (self._owner_categories(), self._owner_paths(), self._owner_assignments())
        res = self._sync(dry_run=True)
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body["dry_run"])
        self.assertEqual(body["categories_created"], 2)
        self.assertEqual(body["assignments_changed"], 3)
        self.assertTrue(body["message"].startswith("Syncing from 2 accounts will add 2 categories"))
        after = (self._owner_categories(), self._owner_paths(), self._owner_assignments())
        self.assertEqual(before, after)

    def test_second_sync_changes_nothing(self):
        self._sync()
        body = self._sync().get_json()
        self.assertEqual(
            [body[k] for k in ("categories_created", "subcategories_created",
                               "targets_updated", "assignments_changed")],
            [0, 0, 0, 0],
        )
        self.assertEqual(body["message"], "Owner's categories already match its 2 accounts.")

    def test_only_available_on_owner(self):
        res = self._sync(profile_id=2)
        self.assertEqual(res.status_code, 400)
        self.assertIn("Owner", res.get_json()["error"])

    def test_needs_an_included_account(self):
        conn = self._get_connection()
        conn.execute("UPDATE profiles SET include_in_owner = 0 WHERE id != 1")
        conn.commit()
        conn.close()
        res = self._sync()
        self.assertEqual(res.status_code, 400)
        self.assertIn("No accounts", res.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
