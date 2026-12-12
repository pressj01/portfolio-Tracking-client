"""Drawdown and implied-volatility stress scenarios. All data is made up."""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stress_scenarios as ss  # noqa: E402


def _closes():
    """Business-day closes 2005-2026: SPY falls 50% across the 2007-09 window;
    OLD (an old fund) falls 30% there; NEW starts in 2015 with twice SPY's
    weekly moves; TINY has only a few months of data."""
    idx = pd.bdate_range("2005-01-03", "2026-06-30")
    rng = np.random.default_rng(3)
    spy_ret = rng.normal(0.0003, 0.01, len(idx))
    spy = pd.Series(100 * np.exp(np.cumsum(spy_ret)), index=idx)
    # Force the 2007-10-09 -> 2009-03-09 S&P window to a 50% fall.
    s, e = pd.Timestamp("2007-10-09"), pd.Timestamp("2009-03-09")
    inside = (idx >= s) & (idx <= e)
    path = np.linspace(1.0, 0.5, inside.sum())
    spy[inside] = spy[s] * path
    spy[idx > e] = spy[idx > e] / spy[idx > e].iloc[0] * spy[e] * 1.001
    old = spy.copy()
    old[inside] = old[s] * np.linspace(1.0, 0.7, inside.sum())
    old[idx > e] = old[idx > e] / old[idx > e].iloc[0] * old[e] * 1.001
    new = pd.Series(np.nan, index=idx)
    after = idx >= pd.Timestamp("2015-01-02")
    new[after] = 50 * np.exp(np.cumsum(2 * np.log(spy[after] / spy[after].shift(1)).fillna(0)))
    tiny = pd.Series(np.nan, index=idx)
    tiny[idx >= pd.Timestamp("2026-03-02")] = 20.0
    return pd.DataFrame({"SPY": spy, "OLD": old, "NEW": new, "TINY": tiny})


HOLDINGS = [
    {"ticker": "OLD", "kind": "other", "value": 1000, "annual_income": 30},
    {"ticker": "NEW", "kind": "option_income", "value": 1000, "annual_income": 120},
    {"ticker": "TINY", "kind": "cef", "value": 500, "annual_income": 40},
    {"ticker": "BOND", "kind": "other", "value": 500, "annual_income": 25},
]


class HelperTests(unittest.TestCase):
    def test_window_move_and_missing_history(self):
        c = _closes()
        self.assertAlmostEqual(ss.window_move(c["SPY"], "2007-10-09", "2009-03-09"), -50.0, places=6)
        self.assertIsNone(ss.window_move(c["NEW"], "2007-10-09", "2009-03-09"))

    def test_beta_recovers_leverage(self):
        c = _closes()
        self.assertAlmostEqual(ss.beta_to_market(c["NEW"], c["SPY"]), 2.0, delta=0.05)
        self.assertIsNone(ss.beta_to_market(c["TINY"], c["SPY"]))

    def test_overrides_only_known_keys(self):
        a = ss.resolve_assumptions("gfc", {"dividend_change": "-30", "bogus": 5, "option_premium_change": "x"})
        self.assertEqual(a["dividend_change"], -30.0)
        self.assertEqual(a["option_premium_change"], ss.SCENARIOS["gfc"]["assumptions"]["option_premium_change"])
        self.assertNotIn("bogus", a)


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.out = ss.run_scenario(HOLDINGS, _closes(), "gfc",
                                   {"dividend_change": -20, "cef_distribution_change": -10, "option_premium_change": 50})
        self.rows = {r["ticker"]: r for r in self.out["holdings"]}

    def test_each_holding_uses_the_right_source(self):
        self.assertEqual(self.out["market_move"], -50.0)
        self.assertEqual(self.rows["OLD"]["source"], "own_history")
        self.assertAlmostEqual(self.rows["OLD"]["shock_pct"], -30.0, delta=0.1)
        self.assertEqual(self.rows["NEW"]["source"], "beta")
        self.assertAlmostEqual(self.rows["NEW"]["shock_pct"], -100.0, delta=0.1)  # 2 x -50%, floored
        self.assertEqual(self.rows["TINY"]["source"], "assumed_beta")
        self.assertAlmostEqual(self.rows["TINY"]["shock_pct"], -50.0, delta=0.1)
        self.assertEqual(self.rows["BOND"]["source"], "no_data")
        self.assertEqual(self.rows["BOND"]["shock_pct"], 0.0)
        self.assertEqual(self.out["sources"], {"own_history": 1, "beta": 1, "assumed_beta": 1, "no_data": 1})

    def test_income_rules_by_kind(self):
        self.assertAlmostEqual(self.rows["OLD"]["income_after"], 24.0)       # dividends -20%
        self.assertAlmostEqual(self.rows["TINY"]["income_after"], 36.0)      # CEF distributions -10%
        self.assertAlmostEqual(self.rows["NEW"]["income_after"], 0.0)        # price gone, premium can't help
        self.assertAlmostEqual(self.rows["BOND"]["income_after"], 25.0)  # no price data: unchanged

    def test_totals_and_order(self):
        t = self.out["totals"]
        self.assertAlmostEqual(t["value"], 3000.0)
        self.assertAlmostEqual(t["value_after"], 700 + 0 + 250 + 500, delta=1.0)
        self.assertEqual(self.out["holdings"][0]["ticker"], "NEW")  # biggest dollar loss first

    def test_custom_move_and_premium(self):
        out = ss.run_scenario(HOLDINGS[:2], _closes(), "custom",
                              {"market_move": -10, "option_premium_change": 60, "dividend_change": 0})
        rows = {r["ticker"]: r for r in out["holdings"]}
        self.assertEqual(out["market_move"], -10.0)
        self.assertEqual(rows["OLD"]["source"], "beta")
        self.assertAlmostEqual(rows["NEW"]["shock_pct"], -20.0, delta=0.5)
        # Income = 120 x (1 - 20%) x (1 + 60%).
        self.assertAlmostEqual(rows["NEW"]["income_after"], 120 * 0.8 * 1.6, delta=0.8)

    def test_unknown_scenario(self):
        with self.assertRaises(ValueError):
            ss.run_scenario(HOLDINGS, _closes(), "nope")


class EndpointTests(unittest.TestCase):
    def setUp(self):
        import app as app_module
        import database

        self.app = app_module
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        conn = self._conn()
        database.ensure_tables_exist(conn)
        conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (1, 'Owner')")
        for t, qty in (("OLD", 10), ("NEW", 5), ("GONE", 0)):
            conn.execute("""INSERT INTO all_account_info (ticker, profile_id, description, quantity,
                            current_value, estim_payment_per_year) VALUES (?, 1, ?, ?, 1000, 50)""",
                         (t, f"Made Up {t}", qty))
        conn.commit()
        conn.close()
        self._orig = (app_module.get_connection, app_module.app.testing,
                      getattr(app_module.app, "_db_initialized", False))
        app_module.get_connection = self._conn
        app_module.app.testing = True
        app_module.app._db_initialized = True
        app_module._stress_price_cache.clear()
        self.client = app_module.app.test_client()

    def tearDown(self):
        self.app.get_connection, self.app.app.testing, self.app.app._db_initialized = self._orig
        self.app._stress_price_cache.clear()
        try:
            Path(self.tmp.name).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _conn(self):
        conn = sqlite3.connect(self.tmp.name)
        conn.row_factory = sqlite3.Row
        return conn

    def test_runs_on_held_tickers(self):
        closes = _closes()
        raw = closes.copy()
        raw.columns = pd.MultiIndex.from_product([["Close"], raw.columns])
        with patch.object(self.app, "_chunked_yf_download", return_value=raw) as dl, \
             patch.object(self.app, "_cef_row_map", return_value={}), \
             patch.object(self.app, "_yahoo_symbol_for_ticker", side_effect=lambda t: t), \
             patch.object(self.app, "get_profile_filter", return_value=(1, [1])):
            resp = self.client.post("/api/stress-test", json={"scenario": "gfc"})
            again = self.client.post("/api/stress-test", json={"scenario": "covid"})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True)[:300])
        self.assertEqual(again.status_code, 200)
        self.assertEqual(dl.call_count, 1)  # prices cached across scenarios
        data = resp.get_json()
        self.assertEqual({r["ticker"] for r in data["holdings"]}, {"OLD", "NEW"})
        self.assertEqual([s["id"] for s in data["scenarios"]], list(ss.SCENARIOS))
        bad = self.client.post("/api/stress-test", json={"scenario": "nope"})
        self.assertEqual(bad.status_code, 400)


if __name__ == "__main__":
    unittest.main()
