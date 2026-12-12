import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from regime_backtest import (  # noqa: E402
    econ_signals,
    market_signals,
    _stats,
    run_backtest,
    strength_level,
)


def _synthetic_weekly(start="2010-01-01", weeks=300, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=weeks, freq="W-FRI")
    data = {}
    for t in ["SPY", "XLI", "TIP", "IEF", "QQQ", "DBC", "GLD", "TLT", "XLP"]:
        data[t] = 100 * np.cumprod(1 + rng.normal(0.001, 0.02, weeks))
    return pd.DataFrame(data, index=idx)


def _fred_history(first="2009-06", months=80, seed=3):
    rng = np.random.default_rng(seed)
    periods = pd.period_range(first, periods=months, freq="M")
    return {
        "months": [str(p) for p in periods],
        "growth": list(rng.normal(0, 1, months)),
        "inflation": list(rng.normal(0, 1, months)),
    }


class StrengthTests(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(strength_level(0.2), "weak")
        self.assertEqual(strength_level(0.5), "moderate")
        self.assertEqual(strength_level(1.0), "strong")
        self.assertIsNone(strength_level(float("nan")))


class SignalTests(unittest.TestCase):
    def test_market_quadrants_start_after_13_weeks(self):
        weekly = _synthetic_weekly()
        sig = market_signals(weekly)
        self.assertEqual(sig.index[0], weekly.index[13])
        self.assertTrue(set(sig["quad"].unique()) <= {1, 2, 3, 4})

    def test_econ_month_is_used_only_after_publication_lag(self):
        weekly = _synthetic_weekly()
        hist = {"months": ["2010-03"], "growth": [1.0], "inflation": [-1.0]}
        sig = econ_signals(hist, weekly.index)
        # March data is usable from the end of April.
        self.assertGreaterEqual(sig.index[0], pd.Timestamp("2010-04-30"))
        self.assertEqual(int(sig["quad"].iloc[0]), 1)


class BacktestTests(unittest.TestCase):
    def test_range_follows_the_data(self):
        weekly = _synthetic_weekly(weeks=300)
        result = run_backtest(weekly, _fred_history())
        longer = run_backtest(_synthetic_weekly(weeks=360), _fred_history(months=95))
        self.assertGreater(longer["bounds"]["end"], result["bounds"]["end"])
        self.assertEqual(result["range"]["start"], result["bounds"]["start"])

    def test_requested_dates_are_clamped_to_bounds(self):
        weekly = _synthetic_weekly()
        result = run_backtest(weekly, _fred_history(), start="1990-01-01", end="2099-01-01")
        self.assertEqual(result["range"]["start"], result["bounds"]["start"])
        self.assertEqual(result["range"]["end"], result["bounds"]["end"])
        sub = run_backtest(weekly, _fred_history(), start="2012-01-01", end="2013-01-01")
        self.assertGreaterEqual(sub["range"]["start"], "2012-01-01")
        self.assertLessEqual(sub["range"]["end"], "2013-01-01")

    def test_outputs_cover_both_maps_and_benchmarks(self):
        result = run_backtest(_synthetic_weekly(), _fred_history(), horizon_weeks=13)
        self.assertEqual(result["horizon_weeks"], 13)
        for key in ("market", "econ", "both_agree", "equal_weight", "spy"):
            self.assertIn(key, result["stats"])
            self.assertEqual(len(result["curves"][key]), result["range"]["weeks"])
        self.assertIn("strong", result["hit_rates"]["market"])
        self.assertIsNotNone(result["agreement"]["agree_pct"])

    def test_without_fred_only_market_side_is_reported(self):
        result = run_backtest(_synthetic_weekly(), None)
        self.assertFalse(result["econ_available"])
        self.assertNotIn("econ", result["stats"])

    def test_strategy_holds_the_favored_asset(self):
        weekly = _synthetic_weekly()
        result = run_backtest(weekly, None, horizon_weeks=1)
        sig = market_signals(weekly)
        first = pd.Timestamp(result["range"]["start"])
        ticker = {1: "QQQ", 2: "DBC", 3: "GLD", 4: "TLT"}[int(sig.at[first, "quad"])]
        nxt = weekly.index[weekly.index.get_loc(first) + 1]
        expected = weekly.at[nxt, ticker] / weekly.at[first, ticker]
        self.assertAlmostEqual(result["curves"]["market"][0], round(expected, 4), places=4)


class DrawdownTests(unittest.TestCase):
    """Max drawdown is measured from the starting balance, not week one."""

    def test_two_losing_opening_weeks_count_in_full(self):
        stats = _stats(pd.Series([-0.10, -0.10]))
        self.assertEqual(stats["max_drawdown_pct"], -19.0)

    def test_a_single_losing_week_is_a_drawdown(self):
        stats = _stats(pd.Series([-0.10]))
        self.assertEqual(stats["max_drawdown_pct"], -10.0)

    def test_gains_only_have_no_drawdown(self):
        stats = _stats(pd.Series([0.05, 0.02]))
        self.assertEqual(stats["max_drawdown_pct"], 0.0)

    def test_later_drawdown_still_measured_from_the_peak(self):
        stats = _stats(pd.Series([0.10, -0.10, 0.05]))
        self.assertEqual(stats["max_drawdown_pct"], -10.0)


if __name__ == "__main__":
    unittest.main()


class AssetStatsTests(unittest.TestCase):
    def test_cells_use_the_following_weeks_return(self):
        from regime_backtest import asset_stats_by_quadrant, market_signals as ms

        weekly = _synthetic_weekly(weeks=600)
        out = asset_stats_by_quadrant(weekly, min_weeks=5)
        quads = ms(weekly)["quad"].astype(int)
        nxt = weekly["QQQ"].pct_change(fill_method=None).shift(-1)
        for q in (1, 2, 3, 4):
            cell = out["quadrants"][f"Q{q}"]["assets"]["QQQ"]
            r = nxt.loc[quads.index[quads == q]].dropna()
            self.assertEqual(cell["weeks"], len(r))
            if len(r) >= 5:
                self.assertAlmostEqual(cell["ann_return"], round(r.mean() * 52 * 100, 1))
                self.assertAlmostEqual(cell["hit_pct"], round((r > 0).mean() * 100, 1))
                self.assertLessEqual(cell["ann_return_lo"], cell["ann_return"])
                self.assertGreaterEqual(cell["ann_return_hi"], cell["ann_return"])

    def test_ranks_exclude_the_spy_reference_row(self):
        from regime_backtest import asset_stats_by_quadrant

        out = asset_stats_by_quadrant(_synthetic_weekly(weeks=600), min_weeks=5)
        self.assertEqual([c["ticker"] for c in out["classes"]], ["QQQ", "DBC", "GLD", "TLT", "XLP", "SPY"])
        self.assertFalse(out["classes"][-1]["ranked"])
        for q in out["quadrants"].values():
            cells = q["assets"]
            self.assertNotIn("rank", cells["SPY"])
            ranked = sorted((c for t, c in cells.items() if "rank" in c), key=lambda c: c["rank"])
            self.assertEqual([c["rank"] for c in ranked], list(range(1, len(ranked) + 1)))
            returns = [c["ann_return"] for c in ranked]
            self.assertEqual(returns, sorted(returns, reverse=True))

    def test_thin_cells_have_no_stats(self):
        from regime_backtest import asset_stats_by_quadrant

        out = asset_stats_by_quadrant(_synthetic_weekly(weeks=60), min_weeks=1000)
        for q in out["quadrants"].values():
            for cell in q["assets"].values():
                self.assertEqual(set(cell), {"weeks"})


class AssetStatsEndpointTests(unittest.TestCase):
    def setUp(self):
        import app as app_module

        self.app_module = app_module
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        app_module.app.testing = True
        app_module.app._db_initialized = True
        app_module._regime_backtest_prices.update(data=None, timestamp=0)
        self.client = app_module.app.test_client()

    def tearDown(self):
        self.app_module._regime_backtest_prices.update(data=None, timestamp=0)
        self.app_module.app.testing = self._orig_testing
        self.app_module.app._db_initialized = self._orig_db_init

    def test_endpoint_returns_measured_cells(self):
        from unittest.mock import patch

        weekly = _synthetic_weekly(weeks=600)
        daily = weekly.copy()
        daily.columns = pd.MultiIndex.from_product([["Close"], daily.columns])
        with patch.object(self.app_module, "_chunked_yf_download", return_value=daily) as dl:
            first = self.client.get("/api/macro/quadrant/asset-stats")
            second = self.client.get("/api/macro/quadrant/asset-stats")
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True)[:300])
        self.assertEqual(dl.call_count, 1)  # second call served from the cache
        data = first.get_json()
        self.assertEqual(data, second.get_json())
        self.assertEqual(set(data["quadrants"]), {"Q1", "Q2", "Q3", "Q4"})
        self.assertIn("ann_return", data["quadrants"]["Q1"]["assets"]["QQQ"])
