"""Drawdown and implied-volatility stress scenarios. All data is made up."""

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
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
        self.assertEqual(self.out["sources"], {"own_history": 1, "beta": 1, "reference_history": 0,
                                               "reference_beta": 0, "assumed_beta": 1, "cash": 0, "no_data": 1})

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

    def test_young_option_fund_uses_reference_history_then_beta(self):
        young = {**HOLDINGS[2], "kind": "option_income", "reference": {
            "label": "OLD", "legs": [{"symbol": "OLD", "weight": 1}], "covered_call": True,
        }}
        historical = ss.run_scenario([young], _closes(), "gfc")["holdings"][0]
        self.assertEqual((historical["source"], historical["reference"]), ("reference_history", "OLD"))
        self.assertEqual(historical["shock_pct"], -30.0)
        self.assertEqual(historical["income_after"], 42.0)  # 40 x 70% x 150%

        rise = ss.run_scenario([young], _closes(), "custom", {"market_move": 20})["holdings"][0]
        self.assertEqual(rise["source"], "reference_beta")
        self.assertEqual(rise["beta"], 1.0)
        self.assertEqual(rise["upside_capture_pct"], 60.0)
        self.assertEqual(rise["shock_pct"], 12.0)

        mature = {**young, "ticker": "NEW"}
        row = ss.run_scenario([mature], _closes(), "gfc")["holdings"][0]
        self.assertEqual(row["source"], "beta")
        missing_reference = _closes().drop(columns="OLD")
        row = ss.run_scenario([young], missing_reference, "gfc")["holdings"][0]
        self.assertEqual(row["source"], "assumed_beta")

    def test_reference_basket_uses_weights_and_requires_all_legs(self):
        young = {**HOLDINGS[2], "kind": "option_income", "reference": {
            "label": "Half SPY, half OLD", "legs": [{"symbol": "SPY", "weight": 0.5}, {"symbol": "OLD", "weight": 0.5}],
        }}
        closes = _closes()
        row = ss.run_scenario([young], closes, "gfc")["holdings"][0]
        self.assertEqual(row["source"], "reference_history")
        self.assertAlmostEqual(row["shock_pct"], -41.0, delta=0.5)
        row = ss.run_scenario([young], closes.drop(columns="OLD"), "gfc")["holdings"][0]
        self.assertEqual(row["source"], "assumed_beta")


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

    def test_owner_stress_includes_source_cash_and_batches_nav_reference_prices(self):
        with closing(self._conn()) as conn, conn:
            conn.execute("UPDATE profiles SET owner_active = 1, cash_value = 9000 WHERE id = 1")
            conn.executemany("INSERT INTO profiles (id, name, include_in_owner, cash_value) VALUES (?, ?, ?, ?)",
                             [(2, "Source A", 1, 600), (3, "Source B", 1, -100), (4, "Other", 0, 2000)])
            conn.executemany("""INSERT INTO all_account_info (ticker, profile_id, description, quantity,
                                current_value, estim_payment_per_year) VALUES (?, 1, ?, 10, ?, ?)""",
                             [("TINY", "Made Up Option Income ETF", 1000, 100), ("SPAXX", "Sweep", 500, 25)])
        closes = _closes().drop(columns="NEW").rename(columns={"OLD": "UNDERLYING"})
        closes["OLD"] = closes["UNDERLYING"]
        raw = closes.copy()
        raw.columns = pd.MultiIndex.from_product([["Close"], raw.columns])
        registry = {"TINY": {"automatic_label": "Underlying", "automatic_legs": [{"symbol": "UNDERLYING", "weight": 1}],
                             "screen_strategy": {"kind": "covered_call"}}}
        with patch.object(self.app, "NAV_REFERENCE_REGISTRY", registry), \
             patch.object(self.app, "_chunked_yf_download", return_value=raw) as dl, \
             patch.object(self.app, "_cef_row_map", return_value={}), \
             patch.object(self.app, "_classify_fund_kind", side_effect=lambda t, *a, **kw: "option_income" if t == "TINY" else "other"), \
             patch.object(self.app, "_yahoo_symbol_for_ticker", side_effect=lambda t: t):
            resp = self.client.post("/api/stress-test?profile_id=1", json={"scenario": "gfc"})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True)[:300])
        self.assertEqual(dl.call_args.args[0], ["NEW", "OLD", "SPY", "TINY", "UNDERLYING"])
        data = resp.get_json()
        rows = {r["ticker"]: r for r in data["holdings"]}
        self.assertEqual(rows["TINY"]["source"], "reference_history")
        self.assertEqual(rows["TINY"]["shock_pct"], -30.0)
        self.assertEqual(rows["SPAXX"]["source"], "cash")
        self.assertEqual((rows["SPAXX"]["value_after"], rows["SPAXX"]["income_after"]), (500.0, 25.0))
        self.assertEqual(data["totals"]["cash"], 500.0)
        self.assertEqual(data["totals"]["value"], 4000.0)
        self.assertEqual(data["totals"]["value_after"], 3400.0)
        self.assertEqual(data["totals"]["value_change_pct"], -15.0)

    def test_cash_only_aggregate_needs_no_prices_for_custom_move(self):
        with closing(self._conn()) as conn, conn:
            conn.executemany("INSERT INTO profiles (id, name, cash_value) VALUES (?, ?, ?)",
                             [(2, "Source A", 300), (3, "Source B", 200)])
        with patch.object(self.app, "get_profile_filter", return_value=(True, [2, 3])), \
             patch.object(self.app, "_chunked_yf_download") as dl:
            resp = self.client.post("/api/stress-test", json={"scenario": "custom"})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True)[:300])
        dl.assert_not_called()
        data = resp.get_json()
        self.assertEqual(data["holdings"], [])
        self.assertEqual(data["totals"]["value"], 500.0)
        self.assertEqual(data["totals"]["value_after"], 500.0)
        self.assertEqual(data["totals"]["value_change_pct"], 0.0)

    def test_registry_reference_applies_whatever_the_name_says(self):
        # Neither name says "option income", so the name-based classifier
        # calls both "other". The registry still knows their underlyings, and
        # it records a covered-call strategy for one of them.
        with closing(self._conn()) as conn, conn:
            conn.executemany("""INSERT INTO all_account_info (ticker, profile_id, description, quantity,
                                current_value, estim_payment_per_year) VALUES (?, 1, ?, 10, 1000, 100)""",
                             [("TINY", "Made Up Memory Growth ETF"), ("WEE", "Made Up Charting ETF")])
        closes = _closes().drop(columns=["NEW"]).rename(columns={"OLD": "UNDERLYING"})
        closes["WEE"] = closes["TINY"]
        raw = closes.copy()
        raw.columns = pd.MultiIndex.from_product([["Close"], raw.columns])
        registry = {
            "TINY": {"automatic_label": "Underlying", "automatic_legs": [{"symbol": "UNDERLYING", "weight": 1}],
                     "screen_strategy": {"kind": "covered_call"}},
            "WEE": {"automatic_label": "Underlying", "automatic_legs": [{"symbol": "UNDERLYING", "weight": 1}]},
        }
        with patch.object(self.app, "NAV_REFERENCE_REGISTRY", registry), \
             patch.object(self.app, "_chunked_yf_download", return_value=raw), \
             patch.object(self.app, "_cef_row_map", return_value={}), \
             patch.object(self.app, "_classify_fund_kind", return_value="other"), \
             patch.object(self.app, "_yahoo_symbol_for_ticker", side_effect=lambda t: t), \
             patch.object(self.app, "get_profile_filter", return_value=(False, [1])):
            resp = self.client.post("/api/stress-test", json={"scenario": "gfc"})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True)[:300])
        rows = {r["ticker"]: r for r in resp.get_json()["holdings"]}
        for t in ("TINY", "WEE"):
            self.assertEqual(rows[t]["source"], "reference_history", t)
            self.assertEqual(rows[t]["shock_pct"], -30.0, t)
        # The covered-call registry entry makes TINY an option-income fund
        # (income follows its price and the premium change); WEE stays "other".
        self.assertEqual(rows["TINY"]["kind"], "option_income")
        self.assertEqual(rows["WEE"]["kind"], "other")


class IncomeFundKindTests(unittest.TestCase):
    def setUp(self):
        import app as app_module

        self.app = app_module

    def kind(self, ticker, name, registry=None):
        with patch.object(self.app, "NAV_REFERENCE_REGISTRY", registry or {}), \
             patch.object(self.app, "_classify_fund_kind", return_value="other"):
            return self.app._income_fund_kind(ticker, name, {})

    def test_names_the_basic_keyword_list_misses(self):
        self.assertEqual(self.kind("AAAA", "Made Up Charting Options Income ETF"), "option_income")
        self.assertEqual(self.kind("BBBB", "Made Up Energy Sector Premium Income ETF"), "option_income")
        self.assertEqual(self.kind("CCCC", "Made Up Space Enhanced Income ETF"), "option_income")

    def test_registry_covered_call_counts_without_a_telling_name(self):
        registry = {"DDDD": {"screen_strategy": {"kind": "covered_call"}}}
        self.assertEqual(self.kind("DDDD", "Made Up Memory ETF", registry), "option_income")

    def test_plain_funds_and_bond_funds_stay_out(self):
        self.assertEqual(self.kind("EEEE", "Made Up Dividend Equity ETF"), "other")
        self.assertEqual(self.kind("FFFF", "Made Up Corporate Bond High Income Fund"), "other")
        self.assertEqual(self.kind("GGGG", "Made Up Total Market Index Fund"), "other")

    def test_classifier_answer_wins_when_it_is_cef_or_option_income(self):
        with patch.object(self.app, "_classify_fund_kind", return_value="cef"):
            self.assertEqual(self.app._income_fund_kind("HHHH", "Made Up Options Income Fund", {}), "cef")


if __name__ == "__main__":
    unittest.main()
