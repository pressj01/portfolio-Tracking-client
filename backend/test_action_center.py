import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import database


class ActionCenterCompletionApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = self._get_connection()
        database.ensure_tables_exist(conn)
        conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (1, 'Owner')")
        conn.execute("UPDATE profiles SET owner_active = 1 WHERE id = 1")
        conn.execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, description, quantity, current_value, div,
                estim_payment_per_year, approx_monthly_income)
               VALUES ('META', 1, 'Metadata test holding', 10, 1000, 1, 12, 1)"""
        )
        conn.commit()
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        self._orig_cef = app_module._cef_row_map
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        app_module._cef_row_map = lambda: {}
        self.client = app_module.app.test_client()

    def tearDown(self):
        app_module.get_connection = self._orig_get_connection
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        app_module._cef_row_map = self._orig_cef
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def test_dashboard_signals_are_scoped_and_independent_of_item_limit(self):
        import distribution_health
        conn = self._get_connection()
        distribution_health.record_statuses(conn, [
            {"ticker": "META", "status": "watch"}, {"ticker": "OTHER", "status": "covered"}
        ], "2026-01-01")
        distribution_health.record_statuses(conn, [{"ticker": "META", "status": "covered"}], "2026-02-01")
        conn.commit()
        conn.close()
        events = [
            dict(ticker="META", date="2026-02-01", amount=1, amount_estimated=False),
            dict(ticker="META", date="2026-03-01", amount=2, amount_estimated=True),
        ]
        with patch.object(app_module, "_build_cal_events", return_value=events):
            data = self.client.get("/api/action-center?profile_id=1&visit=1&limit=1").get_json()
        self.assertLessEqual(len(data["items"]), 1)
        self.assertEqual(list(data["visit"]["payouts"]), ["META:2026-02-01"])
        self.assertEqual(data["visit"]["health"], {
            "META": {"ticker": "META", "status": "covered", "day": "2026-02-01"}})

    def test_dashboard_signals_preserve_missing_sources_and_all_limits(self):
        from routes.accrual import _visit_signals
        rows = [(6, -6, "Income", 14, 20, 100)]
        rules = [dict(metric="weight", id=2, threshold=10, hit_tickers=["META"])]
        signals = _visit_signals(None, [], None, rows, None, rules)
        self.assertIsNone(signals["payouts"])
        self.assertIsNone(signals["options"])
        self.assertEqual(signals["limits"]["category:Income"]["direction"], "under")
        self.assertEqual(signals["limits"]["rule:2:META"]["target"], 10)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _action_center(self):
        response = self.client.get("/api/action-center?profile_id=1")
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_thesis_nav_and_offline_checks_are_independent(self):
        from routes import portfolio_summary, payment_ledger
        data = dict(kind="Replacement", original="ABC", chosen="META", decided="2025-01-02",
                    review="2025-04-01", cents=100000, rationale="Income", expectations="Yield",
                    thesis=dict(erosion=True, lag_max=5, benchmark="spy", coverage_min=100, cut_max=10))
        key = self.client.post("/api/decisions?profile_id=1", json=data).get_json()["id"]
        nav = dict(results=[dict(ticker="META", finding=dict(tone="neg", label="Verified erosion"))])
        endpoint = "/api/decisions/theses?profile_id=1"
        with patch.object(portfolio_summary, "_cached_nav_assessment", return_value=nav), \
                patch.object(payment_ledger, "_distribution_full_market_history", side_effect=TimeoutError):
            result = self.client.get(endpoint).get_json()["reports"][0]
            self.assertEqual(result["status"], "Broken")
            self.assertEqual([c["status"] for c in result["checks"]],
                             ["Broken", "Unavailable", "Unavailable", "Unavailable"])
        response = self.client.put(f"/api/decisions/{key}?profile_id=1", json=dict(data, thesis=None))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(endpoint).get_json()["reports"], [])

    def test_thesis_histories_are_fetched_once_each_in_parallel(self):
        import threading
        from routes import payment_ledger
        conn = self._get_connection()
        conn.execute("""INSERT INTO all_account_info (ticker, profile_id, description, quantity, current_value)
                        VALUES ('OTHR', 1, 'Second holding', 5, 500)""")
        conn.commit()
        conn.close()
        base = dict(kind="Purchase", decided="2025-01-02", review="2025-04-01", cents=100000,
                    rationale="Income", expectations="Yield")
        for chosen, thesis in (("META", dict(lag_max=5, benchmark="SPY", cut_max=10)),
                               ("OTHR", dict(coverage_min=100)),
                               ("GONE", dict(cut_max=10))):
            self.client.post("/api/decisions?profile_id=1", json=dict(base, chosen=chosen, thesis=thesis))
        asked, running, peak, lock = [], [0], [0], threading.Lock()

        def history(symbol):
            with lock:
                asked.append(symbol)
                running[0] += 1
                peak[0] = max(peak[0], running[0])
            time.sleep(0.05)
            with lock:
                running[0] -= 1
            return None

        with patch.object(payment_ledger, "_distribution_full_market_history", side_effect=history):
            reports = self.client.get("/api/decisions/theses?profile_id=1").get_json()["reports"]
        self.assertEqual(sorted(asked), ["META", "OTHR", "SPY"])
        self.assertGreater(peak[0], 1)
        self.assertEqual({r["ticker"]: r["status"] for r in reports},
                         {"META": "Unavailable", "OTHR": "Unavailable", "GONE": "Not held"})

    def test_thesis_alert_follows_decision_scope_and_holding(self):
        data = dict(kind="Purchase", chosen="META", decided="2025-01-02", review="2025-04-01",
                    cents=100000, rationale="Income", expectations="Yield", thesis=dict(yield_min=8))
        key = self.client.post("/api/decisions?profile_id=1", json=data).get_json()["id"]
        reports = "/api/decisions/theses?profile_id="
        self.assertEqual(self.client.get(reports + "2").get_json()["reports"], [])
        self.assertEqual(self.client.get(reports + "1").get_json()["reports"][0]["status"], "Broken")
        alerts = [r for r in self._action_center()["items"] if r["kind"] == "thesis"]
        self.assertEqual([r["route"] for r in alerts], [f"/decision-journal?entry={key}"])
        conn = self._get_connection()
        conn.execute("UPDATE all_account_info SET quantity=0 WHERE ticker='META'")
        conn.commit()
        conn.close()
        self.assertEqual(self.client.get(reports + "1").get_json()["reports"][0]["status"], "Not held")
        self.assertFalse(any(r["kind"] == "thesis" for r in self._action_center()["items"]))

    def test_financial_impact_and_scoped_deferrals_expire_and_restore(self):
        action = "complete-dividend-metadata"
        def defer(when):
            return self.client.post("/api/action-center/defer?profile_id=1", json={"id": action, "when": when})
        before = self._action_center()
        alert = next(r for r in before["items"] if r["id"] == action)
        self.assertEqual(alert["impact"], 1000)
        self.assertEqual(alert["tickers"], ["META"])
        self.assertEqual(defer("8").status_code, 400)
        self.assertEqual(defer("7").status_code, 200)
        after = self._action_center()
        self.assertNotIn(action, [r["id"] for r in after["items"]])
        self.assertEqual(after["deferred_items"][0]["resume_on"], (date.today()+timedelta(days=7)).isoformat())
        conn = self._get_connection()
        conn.execute("UPDATE action_deferrals SET resume_on=?", (date.today().isoformat(),))
        conn.commit()
        conn.close()
        self.assertIn(action, [r["id"] for r in self._action_center()["items"]])
        defer("later")
        self.assertIsNone(self._action_center()["deferred_items"][0]["resume_on"])
        defer("restore")
        self.assertFalse(self._action_center()["deferred_items"])

    def test_completed_item_moves_out_of_active_list_and_can_be_restored(self):
        before = self._action_center()
        item = next(
            item for item in before["items"]
            if item["id"] == "complete-dividend-metadata"
        )
        self.assertTrue(item["can_complete"])

        complete = self.client.post(
            "/api/action-center/completions?profile_id=1",
            json={"action_id": item["id"]},
        )
        self.assertEqual(complete.status_code, 200)

        completed = self._action_center()
        self.assertNotIn(item["id"], [row["id"] for row in completed["items"]])
        restored_item = next(
            row for row in completed["completed_items"]
            if row["id"] == item["id"]
        )
        self.assertTrue(restored_item["completed"])
        self.assertEqual(completed["summary"]["completed_count"], 1)

        restore = self.client.delete(
            f"/api/action-center/completions/{item['id']}?profile_id=1"
        )
        self.assertEqual(restore.status_code, 200)

        after_restore = self._action_center()
        self.assertIn(item["id"], [row["id"] for row in after_restore["items"]])
        self.assertEqual(after_restore["summary"]["completed_count"], 0)

    def test_completion_requires_a_valid_action_id(self):
        response = self.client.post(
            "/api/action-center/completions?profile_id=1",
            json={"action_id": "not valid"},
        )
        self.assertEqual(response.status_code, 400)

    def _ids(self, payload):
        return [item["id"] for item in payload["items"]]

    def test_refresh_item_runs_a_refresh_action_not_a_holdings_link_only(self):
        payload = self._action_center()
        item = next(item for item in payload["items"] if item["id"] == "refresh-market-data")
        self.assertEqual(item["action"], "refresh")
        self.assertEqual(item["cta"], "Refresh Prices & Divs")
        self.assertFalse(item.get("can_complete"))

    def test_unallocated_holdings_cannot_be_marked_complete(self):
        conn = self._get_connection()
        conn.execute(
            "UPDATE all_account_info SET current_value = 5000 WHERE ticker = 'META' AND profile_id = 1"
        )
        conn.commit()
        conn.close()
        payload = self._action_center()
        item = next(item for item in payload["items"] if item["id"] == "assign-unallocated-holdings")
        self.assertFalse(item.get("can_complete"))
        self.assertEqual(item["route"], "/categories")

        complete = self.client.post(
            "/api/action-center/completions?profile_id=1",
            json={"action_id": item["id"]},
        )
        self.assertEqual(complete.status_code, 200)
        # Completing via the API must not hide a live allocation hole.
        after = self._action_center()
        self.assertIn("assign-unallocated-holdings", self._ids(after))

    def test_stale_broker_import_item_names_the_account(self):
        old = (date.today() - timedelta(days=45)).isoformat()
        conn = self._get_connection()
        conn.execute("UPDATE profiles SET positions_managed = 1, name = 'Schwab IRA' WHERE id = 1")
        conn.execute(
            "UPDATE all_account_info SET reinvest = 'Y', import_date = ?, quantity = 10 "
            "WHERE ticker = 'META' AND profile_id = 1",
            (old,),
        )
        conn.commit()
        conn.close()
        payload = self._action_center()
        item = next(item for item in payload["items"] if item["id"] == "stale-broker-import")
        self.assertEqual(item["priority"], "warning")
        self.assertIn("Schwab IRA", item["title"])
        self.assertEqual(item["route"], "/import")
        self.assertFalse(item.get("can_complete"))

    def test_option_expiration_and_roll_items(self):
        soon = (date.today() + timedelta(days=10)).isoformat()
        past = (date.today() - timedelta(days=3)).isoformat()
        conn = self._get_connection()
        conn.execute(
            """INSERT INTO option_trades
               (id, profile_id, underlying, strategy_type, purpose, status, opened_at)
               VALUES (11, 1, 'SPY', 'Short Put', 'Income', 'OPEN', ?)""",
            ((date.today() - timedelta(days=20)).isoformat(),),
        )
        conn.execute(
            """INSERT INTO option_trade_legs
               (trade_id, option_type, position_side, expiration, strike, contracts, status)
               VALUES (11, 'PUT', 'SHORT', ?, 500, 1, 'OPEN')""",
            (soon,),
        )
        conn.execute(
            """INSERT INTO option_trades
               (id, profile_id, underlying, strategy_type, purpose, status, opened_at)
               VALUES (12, 1, 'QQQ', 'Short Put', 'Income', 'OPEN', ?)""",
            ((date.today() - timedelta(days=40)).isoformat(),),
        )
        conn.execute(
            """INSERT INTO option_trade_legs
               (trade_id, option_type, position_side, expiration, strike, contracts, status)
               VALUES (12, 'PUT', 'SHORT', ?, 400, 1, 'OPEN')""",
            (past,),
        )
        conn.commit()
        conn.close()
        payload = self._action_center()
        ids = self._ids(payload)
        self.assertIn("option-rolls-due", ids)
        self.assertIn("option-expired-open", ids)
        rolls = next(item for item in payload["items"] if item["id"] == "option-rolls-due")
        self.assertEqual(rolls["route"], "/option-trades")
        self.assertIn("SPY", rolls["detail"])

    def test_option_roll_ignores_an_already_closed_expired_leg(self):
        soon = (date.today() + timedelta(days=10)).isoformat()
        past = (date.today() - timedelta(days=3)).isoformat()
        opened = (date.today() - timedelta(days=40)).isoformat()
        conn = self._get_connection()
        conn.execute(
            """INSERT INTO option_trades
               (id, profile_id, underlying, strategy_type, purpose, status, opened_at)
               VALUES (13, 1, 'IWM', 'Diagonal', 'Income', 'OPEN', ?)""",
            (opened,),
        )
        closed_leg = conn.execute(
            """INSERT INTO option_trade_legs
               (trade_id, option_type, position_side, expiration, strike, contracts, status)
               VALUES (13, 'CALL', 'LONG', ?, 200, 1, 'CLOSED')""",
            (past,),
        ).lastrowid
        open_leg = conn.execute(
            """INSERT INTO option_trade_legs
               (trade_id, option_type, position_side, expiration, strike, contracts, status)
               VALUES (13, 'CALL', 'SHORT', ?, 210, 1, 'OPEN')""",
            (soon,),
        ).lastrowid
        conn.executemany(
            """INSERT INTO option_executions
               (trade_id, leg_id, action, executed_at, contracts, price, fees, source)
               VALUES (13, ?, ?, ?, 1, 1, 0, 'manual')""",
            [
                (closed_leg, "BTO", opened),
                (closed_leg, "STC", past),
                (open_leg, "STO", opened),
            ],
        )
        conn.commit()
        conn.close()

        payload = self._action_center()
        ids = self._ids(payload)
        self.assertNotIn("option-expired-open", ids)
        rolls = next(item for item in payload["items"] if item["id"] == "option-rolls-due")
        self.assertIn(f"IWM {soon}", rolls["detail"])

    def test_unconfirmed_estimated_dividends_surface_after_pay_date(self):
        past = (date.today() - timedelta(days=2)).isoformat()
        conn = self._get_connection()
        conn.execute(
            """INSERT INTO dividend_payments
               (ticker, profile_id, payment_date, amount, source)
               VALUES ('META', 1, ?, 12.5, 'refresh_estimate')""",
            (past,),
        )
        conn.commit()
        conn.close()
        payload = self._action_center()
        item = next(item for item in payload["items"] if item["id"] == "estimated-dividends-unconfirmed")
        self.assertEqual(item["kind"], "dividend")
        self.assertEqual(item["route"], "/dividend-ledger")
        self.assertIn("META", item["detail"])
        self.assertFalse(item.get("can_complete"))

    def _insert_payments(self, rows):
        conn = self._get_connection()
        conn.executemany(
            """INSERT INTO dividend_payments
               (ticker, profile_id, payment_date, amount, source)
               VALUES (?, 1, ?, ?, ?)""",
            rows,
        )
        conn.commit()
        conn.close()

    def test_estimate_inside_imported_history_is_not_awaiting_confirmation(self):
        # The account's imports run across the projected date (real payments
        # before and after it) yet never paid it: the position was gone.
        pay = date.today() - timedelta(days=60)
        self._insert_payments([
            ("AAA", (pay - timedelta(days=5)).isoformat(), 10.0, "schwab_transactions"),
            ("AAA", (pay + timedelta(days=9)).isoformat(), 10.0, "schwab_transactions"),
            ("ZZZ", pay.isoformat(), 4.25, "refresh_estimate"),
        ])
        payload = self._action_center()
        self.assertNotIn("estimated-dividends-unconfirmed", self._ids(payload))

    def test_estimate_past_the_end_of_imported_history_still_surfaces(self):
        # Nothing has been imported since the projected date, so the deposit
        # may simply not be imported yet.
        pay = date.today() - timedelta(days=4)
        self._insert_payments([
            ("AAA", (pay - timedelta(days=5)).isoformat(), 10.0, "schwab_transactions"),
            ("ZZZ", pay.isoformat(), 4.25, "refresh_estimate"),
        ])
        payload = self._action_center()
        item = next(item for item in payload["items"] if item["id"] == "estimated-dividends-unconfirmed")
        self.assertIn("ZZZ", item["detail"])

    def test_estimate_before_the_start_of_imported_history_still_surfaces(self):
        # Imports only begin after the projected date, so they don't show
        # whether it was paid.
        pay = date.today() - timedelta(days=60)
        self._insert_payments([
            ("AAA", (pay + timedelta(days=9)).isoformat(), 10.0, "schwab_transactions"),
            ("ZZZ", pay.isoformat(), 4.25, "refresh_estimate"),
        ])
        payload = self._action_center()
        item = next(item for item in payload["items"] if item["id"] == "estimated-dividends-unconfirmed")
        self.assertIn("ZZZ", item["detail"])

    def test_owner_view_includes_estimates_from_linked_refresh_accounts(self):
        past = (date.today() - timedelta(days=2)).isoformat()
        conn = self._get_connection()
        conn.execute(
            """INSERT INTO profiles (id, name, include_in_owner)
               VALUES (2, 'Linked IRA', 1)"""
        )
        conn.execute(
            """INSERT INTO dividend_payments
               (ticker, profile_id, payment_date, amount, source)
               VALUES ('SCHD', 2, ?, 25, 'refresh_estimate')""",
            (past,),
        )
        conn.commit()
        conn.close()

        payload = self._action_center()
        item = next(item for item in payload["items"] if item["id"] == "estimated-dividends-unconfirmed")
        self.assertIn("SCHD", item["detail"])

    def test_cef_discount_and_etf_closure_items(self):
        conn = self._get_connection()
        conn.execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, description, quantity, current_value, classification_type)
               VALUES ('ADX', 1, 'Adams Diversified', 20, 2000, 'CEF')"""
        )
        conn.execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, description, quantity, current_value, classification_type)
               VALUES ('ZZAC1', 1, 'Tiny ETF', 15, 800, 'ETF')"""
        )
        conn.execute(
            "INSERT INTO etf_providers (provider, total_assets, num_funds, avg_expense) "
            "VALUES ('ActionCenterTest', 0, 1, 0)"
        )
        provider_id = conn.execute(
            "SELECT id FROM etf_providers WHERE provider = 'ActionCenterTest'"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO etf_provider_funds (provider_id, symbol, fund_name, assets, exp_ratio) "
            "VALUES (?, 'ZZAC1', 'Tiny ETF', 8000000, 0.99)",
            (provider_id,),
        )
        conn.commit()
        conn.close()
        with patch.object(app_module, "_cef_row_map", return_value={
            "ADX": {"ticker": "ADX", "premium_discount": -14.2, "nav": 22.0},
        }):
            payload = self._action_center()
        ids = self._ids(payload)
        self.assertIn("cef-discount-review", ids)
        self.assertIn("etf-closure-risk", ids)
        cef = next(item for item in payload["items"] if item["id"] == "cef-discount-review")
        self.assertEqual(cef["route"], "/nav-erosion")
        self.assertIn("ADX", cef["detail"])
        closure = next(item for item in payload["items"] if item["id"] == "etf-closure-risk")
        self.assertIn("ZZAC1", closure["detail"])
        self.assertEqual(closure["route"], "/")

    def test_issuer_aum_clears_a_stale_catalog_closure_alert(self):
        conn = self._get_connection()
        conn.execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, description, quantity, current_value, classification_type)
               VALUES ('MLPI', 1, 'NEOS MLP High Income ETF', 15, 800, 'ETF')"""
        )
        conn.execute(
            "INSERT INTO etf_providers (provider, total_assets, num_funds, avg_expense) "
            "VALUES ('ActionCenterNeos', 0, 1, 0)"
        )
        provider_id = conn.execute(
            "SELECT id FROM etf_providers WHERE provider = 'ActionCenterNeos'"
        ).fetchone()[0]
        conn.execute("DELETE FROM etf_provider_funds WHERE UPPER(symbol) = 'MLPI'")
        conn.execute(
            "INSERT INTO etf_provider_funds (provider_id, symbol, fund_name, assets, exp_ratio) "
            "VALUES (?, 'MLPI', 'NEOS MLP High Income ETF', 46380000, 0.68)",
            (provider_id,),
        )
        conn.commit()
        conn.close()

        official = {"MLPI": {"assets": 942_596_775.0, "source": "NEOS Investments"}}
        with patch.object(app_module, "_neos_fund_facts_batch", return_value=official):
            payload = self._action_center()
        self.assertNotIn("etf-closure-risk", self._ids(payload))

    def test_unknown_etf_aum_does_not_create_a_false_closure_alert(self):
        conn = self._get_connection()
        conn.execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, description, quantity, current_value, classification_type)
               VALUES ('ZZAC2', 1, 'Unknown AUM ETF', 15, 800, 'ETF')"""
        )
        conn.execute(
            """INSERT INTO etf_providers (provider, total_assets, num_funds, avg_expense)
               VALUES ('ActionCenterNoAum', 0, 1, 0)"""
        )
        provider_id = conn.execute(
            "SELECT id FROM etf_providers WHERE provider = 'ActionCenterNoAum'"
        ).fetchone()[0]
        conn.execute(
            """INSERT INTO etf_provider_funds
               (provider_id, symbol, fund_name, assets, exp_ratio)
               VALUES (?, 'ZZAC2', 'Unknown AUM ETF', NULL, 0.99)""",
            (provider_id,),
        )
        conn.commit()
        conn.close()

        payload = self._action_center()
        self.assertNotIn("etf-closure-risk", self._ids(payload))

    def test_nav_erosion_cache_is_scoped_to_the_selected_profile(self):
        cache_key = (2, "destructive-nav-v14", (("META", "auto", ""),))
        cached = {
            "results": [{
                "ticker": "META",
                "coverage_ratio": -0.5,
                "price_change_pct": -20,
                "nav_erosion_severity": "high",
            }],
        }
        with patch.dict(
            app_module._PORTFOLIO_COVERAGE_CACHE,
            {cache_key: (time.time(), cached)},
            clear=True,
        ):
            payload = self._action_center()
        self.assertNotIn("nav-erosion-high", self._ids(payload))


    def test_recent_macro_verdict_change_is_listed_and_links_to_its_tab(self):
        import macro_verdicts as mvd

        conn = self._get_connection()
        today = date.today()
        for back, verdict in ((3, "Broad"), (2, "Broad"), (1, "Narrow")):
            day = (today - timedelta(days=back)).isoformat()
            mvd.record(conn, "breadth", {"verdict": verdict, "tone": "neg" if verdict == "Narrow" else "pos"},
                       day, True, f"{day} 17:00:00")
        old = (today - timedelta(days=30)).isoformat()
        mvd.record(conn, "vix", {"verdict": "Backwardation · high"}, old, True, f"{old} 17:00:00")
        mvd.record(conn, "vix", {"verdict": "Contango · normal"}, (today - timedelta(days=29)).isoformat(), True, "x")
        conn.commit()
        conn.close()

        items = {i["id"]: i for i in self._action_center()["items"]}
        changed_on = (today - timedelta(days=1)).isoformat()
        item = items[f"macro-breadth-{changed_on}"]
        self.assertEqual(item["kind"], "macro")
        self.assertEqual(item["priority"], "warning")
        self.assertEqual(item["title"], "Breadth turned Narrow")
        self.assertIn("after Broad", item["detail"])
        self.assertEqual(item["route"], "/macro-dashboard?tab=breadth")
        self.assertTrue(item["can_complete"])
        self.assertFalse(any(i.startswith("macro-vix") for i in items))

    def test_distribution_health_worsening_is_listed_for_held_funds(self):
        import distribution_health as dh

        conn = self._get_connection()
        conn.execute(
            """INSERT INTO all_account_info (ticker, profile_id, description, quantity, current_value)
               VALUES ('ZZQI', 1, 'Made up option income fund', 10, 500)""")
        today = date.today()
        for back, status in ((3, "watch"), (1, "uncovered")):
            dh.record_statuses(conn, [
                {"ticker": "ZZQI", "status": status, "reasons": ["1Y total return covered 40% of the payout"]},
                # Not held, so it must not surface.
                {"ticker": "GONE", "status": "covered" if back == 3 else "uncovered", "reasons": []},
            ], (today - timedelta(days=back)).isoformat())
        conn.commit()
        conn.close()

        items = {i["id"]: i for i in self._action_center()["items"]}
        changed_on = (today - timedelta(days=1)).isoformat()
        item = items[f"distribution-health-zzqi-{changed_on}"]
        self.assertEqual(item["kind"], "income")
        self.assertEqual(item["priority"], "warning")
        self.assertEqual(item["title"], "ZZQI moved from Watch to Uncovered")
        self.assertIn("1Y total return covered 40% of the payout.", item["detail"])
        self.assertEqual(item["route"], "/distributions?tab=health")
        self.assertTrue(item["can_complete"])
        self.assertFalse(any(i.startswith("distribution-health-gone") for i in items))

        complete = self.client.post("/api/action-center/completions?profile_id=1", json={"action_id": item["id"]})
        self.assertEqual(complete.status_code, 200)


if __name__ == "__main__":
    unittest.main()


class ForecastGapRowsTest(unittest.TestCase):
    """Forecast vs receipts: the latest complete month, material misses only."""

    def setUp(self):
        from routes import accrual
        self.rows = accrual._forecast_gap_rows

    def test_latest_complete_month_material_misses_only(self):
        report = {"months": [
            {"month": "2026-12", "status": "open", "rows": [
                {"ticker": "OPEN", "expected": [["2026-12-20", 50000]], "received": [], "trades": []}]},
            {"month": "2026-11", "status": "complete", "rows": [
                # $300 forecast, $85 received: a material miss.
                {"ticker": "AAA", "expected": [["2026-11-15", 30000]], "received": [["2026-11-15", 8500]], "trades": []},
                # $100 forecast, $140 received: material in the other direction.
                {"ticker": "BBB", "expected": [["2026-11-20", 10000]], "received": [["2026-11-20", 14000]], "trades": []},
                # $8 short of $500: under 10% and so not material.
                {"ticker": "CCC", "expected": [["2026-11-25", 50000]], "received": [["2026-11-25", 49200]], "trades": []},
                # $5 short on $20: 25%, but under the $10 minimum.
                {"ticker": "DDD", "expected": [["2026-11-05", 2000]], "received": [["2026-11-05", 1500]], "trades": []},
                # Sold after the forecast: the forecast no longer applied.
                {"ticker": "EEE", "expected": [["2026-11-10", 20000]], "received": [], "trades": [["2026-11-02", "SELL", 10]]},
            ]},
        ]}
        month, rows = self.rows(report)
        self.assertEqual(month["month"], "2026-11")
        self.assertEqual([r["ticker"] for r in rows], ["AAA", "BBB"])
        self.assertAlmostEqual(rows[0]["diff"], -215.0)
        self.assertAlmostEqual(rows[1]["diff"], 40.0)

    def test_no_complete_month_gives_nothing(self):
        self.assertEqual(self.rows({"months": [{"month": "2026-12", "status": "open", "rows": []}]}), (None, []))
        self.assertEqual(self.rows({}), (None, []))

