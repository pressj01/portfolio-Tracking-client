"""Portfolio health checks use a real temporary database and no live feeds."""

from unittest.mock import patch
import pandas as pd

import test_extended_hours_prices as harness
from routes import fear_greed, positioning, snapshot


class DataHealthApiTest(harness._Base):
    def setUp(self):
        super().setUp()
        conn = self._get_connection()
        try:
            conn.execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Second', 0)")
            conn.executemany("""INSERT INTO all_account_info
                (profile_id, ticker, quantity, current_price, price_paid, purchase_value, current_value)
                VALUES (?, ?, 1, 10, 10, 10, 10)""", [(2, "ABC"), (3, "XYZ")])
            conn.execute("INSERT INTO aggregates (id, name) VALUES (88, 'Combined')")
            conn.executemany("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (88, ?)",
                             [(2,), (3,)])
            conn.commit()
        finally:
            conn.close()

    def report(self, scope="profile_id=2"):
        response = self.client.get("/api/data-health?scope=all&" + scope)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_account_and_aggregate_results_match_refresh_scope(self):
        result = self.report()
        self.assertEqual([r["name"] for r in result["portfolio"]], ["Kayden"])
        self.assertEqual(result["portfolio"][0]["status"], "amber")
        self.assertIn("ABC", result["portfolio"][0]["notes"])
        self.assertEqual([r["name"] for r in self.report("aggregate_id=88")["portfolio"]],
                         ["Kayden", "Second"])
        self.assertEqual(self.report("profile_id=3")["portfolio"][0]["name"], "Second")
        self.assertEqual(self.report("profile_id=99")["portfolio"], [])

    def test_refresh_saves_the_quote_date_and_flags_older_bars(self):
        prices = pd.DataFrame({"Close": [8., 10.], "Dividends": [0., 0.]},
                              index=pd.to_datetime(["2020-12-03", "2020-12-04"]))
        with patch.object(harness.app_module, "_chunked_yf_download", return_value=prices), \
                patch.object(harness.app_module, "_align_refresh_sessions", return_value={}):
            self.assertEqual(self.client.post("/api/refresh?profile_id=2").status_code, 200)
        row = self.report()["portfolio"][0]
        self.assertEqual(row["data_through"], "2020-12-04")
        self.assertEqual(row["status"], "amber")
        self.assertIn("Behind", row["notes"])

    def test_banner_request_is_visible_in_health_without_triggering_another_fetch(self):
        import live_quote
        import yahoo_gateway

        with patch.dict(yahoo_gateway._activity, clear=True), \
                patch.object(yahoo_gateway, "recall", return_value=None), \
                patch.object(live_quote, "_yahoo_request", return_value={}) as fetch:
            self.client.get("/api/ticker-tape?tickers=ABC,XYZ")
            rows = self.report()["yahoo_activity"]["rows"]
            fetch.assert_called_once()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["feature"], "Dashboard ticker banner")
        self.assertEqual(rows[0]["attempts"], 1)

    def test_missing_quotes_and_failed_first_loads_are_visible(self):
        with patch.object(snapshot, "_quote_status", {"at": 100, "missing": ["ABC"]}), \
                patch.object(fear_greed, "_cache", {"failed": True}), \
                patch.object(positioning, "_cache", {"failed": True}):
            report = self.report()
        problem_rows = [r for r in report["markets"] if r["status"] == "amber"]
        self.assertTrue(any("ABC" in r["notes"] for r in problem_rows))
        self.assertTrue(any(r["name"] == "Option chains" for r in problem_rows))
        self.assertTrue(any(r["name"] == "Fear & Greed Index" for r in problem_rows))
        self.assertEqual(report["headline"]["status"], "amber")
