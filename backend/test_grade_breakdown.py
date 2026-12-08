"""The grade popup's breakdown must reproduce the grade by hand.

Every number the popup shows is meant to be checked with a calculator, so these
tests recompute each step from the breakdown's own inputs and compare it with
the score the app actually assigns.
"""

import math
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grading import (  # noqa: E402
    grade_portfolio,
    portfolio_returns_frame,
    ticker_score,
    ticker_score_breakdown,
)


def _close(seed, n=260, drift=0.0006, vol=0.01, start=100.0):
    rng = np.random.default_rng(seed)
    ret = rng.normal(drift, vol, n)
    idx = pd.bdate_range("2024-01-02", periods=n)
    return pd.Series(start * np.cumprod(1 + ret), index=idx)


def _band_score(value, bands, direction):
    """The piecewise-linear band formula, written out as the popup shows it."""
    e, g, f, p = bands["excellent"], bands["good"], bands["fair"], bands["poor"]
    if direction == "higher":
        if value >= e:
            return 100.0
        if value >= g:
            return 80 + 20 * (value - g) / (e - g)
        if value >= f:
            return 60 + 20 * (value - f) / (g - f)
        if value >= p:
            return 40 + 20 * (value - p) / (f - p)
        return max(0.0, 40 * (1 - (p - value) / abs(p))) if p != 0 else 0.0
    if value <= e:
        return 100.0
    if value <= g:
        return 80 + 20 * (g - value) / (g - e)
    if value <= f:
        return 60 + 20 * (f - value) / (f - g)
    if value <= p:
        return 40 + 20 * (p - value) / (p - f)
    return max(0.0, 40 * (1 - (value - p) / abs(p))) if p != 0 else 0.0


class TickerBreakdownTest(unittest.TestCase):
    def setUp(self):
        self.close = _close(1)
        self.ret = self.close.pct_change().dropna()
        self.bench = _close(2).pct_change().dropna()

    def test_breakdown_score_matches_ticker_score(self):
        for seed in range(6):
            close = _close(seed, drift=0.0002 * (seed - 2), vol=0.006 + 0.004 * seed)
            ret = close.pct_change().dropna()
            score = ticker_score(close, ret, self.bench)[0]
            bd = ticker_score_breakdown(close, ret, self.bench)
            self.assertEqual(bd["status"], "graded")
            self.assertEqual(bd["score"], score)

    def test_every_step_recomputes_by_hand(self):
        bd = ticker_score_breakdown(self.close, self.ret, self.bench)
        total_w = total_s = 0.0
        for row in bd["metrics"]:
            if not row["included"]:
                continue
            self.assertAlmostEqual(
                _band_score(row["value"], row["bands"], row["direction"]), row["sub_score"], places=3)
            total_w += row["weight"]
            total_s += row["sub_score"] * row["weight"]
        self.assertAlmostEqual(total_w, bd["total_weight"], places=3)
        self.assertAlmostEqual(round(total_s / total_w, 1), bd["score"], places=1)

    def test_inputs_reproduce_each_ratio(self):
        bd = ticker_score_breakdown(self.close, self.ret, self.bench)
        x = bd["inputs"]
        values = {row["key"]: row["value"] for row in bd["metrics"]}
        root = math.sqrt(x["trading_days"])
        sharpe = (x["mean_daily_return"] - x["daily_risk_free"]) / x["std_daily_return"] * root
        sortino = (x["mean_daily_return"] - x["daily_risk_free"]) / x["downside_deviation"] * root
        calmar = x["annualized_return"] / (abs(x["max_drawdown_pct"]) / 100)
        omega = x["omega_gains"] / x["omega_losses"]
        ulcer = math.sqrt(x["mean_squared_drawdown_pct"])
        mdd = (1 - x["drawdown_trough_value"] / x["drawdown_peak_value"]) * 100
        cap = x["capture"]
        down_capture = cap["asset_down_mean"] / cap["bench_down_mean"] * 100
        self.assertAlmostEqual(sharpe, values["sharpe"], delta=0.006)
        self.assertAlmostEqual(sortino, values["sortino"], delta=0.006)
        self.assertAlmostEqual(calmar, values["calmar"], delta=0.006)
        self.assertAlmostEqual(omega, values["omega"], delta=0.006)
        self.assertAlmostEqual(ulcer, values["ulcer_index"], delta=0.006)
        self.assertAlmostEqual(mdd, values["max_drawdown"], places=3)
        self.assertAlmostEqual(down_capture, values["down_capture"], delta=0.06)

    def test_stale_series_explains_its_automatic_f(self):
        close = pd.Series(np.full(80, 0.5), index=pd.bdate_range("2024-01-02", periods=80))
        bd = ticker_score_breakdown(close, close.pct_change().dropna())
        self.assertEqual(bd["status"], "stale_or_dead")
        self.assertEqual(bd["letter"], "F")
        self.assertIn("below $1.00", bd["reason"])

    def test_zero_weight_metric_is_listed_but_excluded(self):
        settings = {"holdingWeights": {"sharpe": 0}}
        bd = ticker_score_breakdown(self.close, self.ret, self.bench, grading_settings=settings)
        sharpe = next(row for row in bd["metrics"] if row["key"] == "sharpe")
        self.assertFalse(sharpe["included"])
        self.assertIn("Weight is 0", sharpe["excluded_reason"])
        self.assertEqual(bd["score"], ticker_score(self.close, self.ret, self.bench, grading_settings=settings)[0])


class PortfolioCalculationTest(unittest.TestCase):
    def setUp(self):
        closes = pd.DataFrame({f"T{i}": _close(10 + i, vol=0.008 + 0.003 * i) for i in range(4)})
        self.returns = portfolio_returns_frame(closes)
        self.weights = np.array([40.0, 30.0, 20.0, 10.0])
        self.bench = _close(99).pct_change().dropna()

    def test_calculation_is_opt_in(self):
        pm = grade_portfolio(self.returns, self.weights, self.bench)
        self.assertNotIn("calculation", pm["grade"])

    def test_calculation_matches_the_grade_and_adds_up(self):
        pm = grade_portfolio(self.returns, self.weights, self.bench, include_calculation=True)
        calc = pm["grade"]["calculation"]
        self.assertEqual(calc["score"], pm["grade"]["score"])
        self.assertEqual(calc["letter"], pm["grade"]["overall"])
        included = [row for row in calc["metrics"] if row["included"]]
        self.assertEqual(len(included), len(pm["grade"]["breakdown"]))
        for row in included:
            if row["direction"] != "nav":
                self.assertAlmostEqual(
                    _band_score(row["value"], row["bands"], row["direction"]), row["sub_score"], places=3)
        total_w = sum(row["weight"] for row in included)
        total_s = sum(row["sub_score"] * row["weight"] for row in included)
        self.assertAlmostEqual(round(total_s / total_w, 1), calc["score"], places=1)
        nav = next(row for row in calc["metrics"] if row["key"] == "nav_health")
        self.assertFalse(nav["included"])

    def test_diversification_inputs_reproduce_by_hand(self):
        pm = grade_portfolio(self.returns, self.weights, self.bench, include_calculation=True)
        port = pm["grade"]["calculation"]["portfolio"]
        shares = [h["weight_pct"] / 100 for h in port["holdings"]]
        self.assertAlmostEqual(sum(shares), 1.0, places=6)
        hhi = sum(s * s for s in shares)
        self.assertAlmostEqual(hhi, port["hhi"], places=6)
        self.assertAlmostEqual(round(1 / hhi, 1), pm["effective_n"], places=1)
        weighted_vol = sum(s * h["daily_vol"] for s, h in zip(shares, port["holdings"]))
        self.assertAlmostEqual(
            round(weighted_vol / port["portfolio_daily_vol"], 2), pm["diversification_ratio"], places=2)


if __name__ == "__main__":
    unittest.main()
