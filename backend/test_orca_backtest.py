import numpy as np
import pandas as pd
import pytest

import orca_backtest as backtest


def test_drawdown_stays_open_until_prior_peak_is_recovered():
    dates = pd.bdate_range("2022-01-03", periods=11)
    prices = pd.Series([100, 104, 101, 93, 96, 85, 103, 104, 100, 92, 96], index=dates)
    first, second = backtest.drawdowns(prices)
    assert first["peak"] == dates[1]
    assert first["breach"] == dates[3]
    assert first["low"] == dates[5]
    assert first["fall"] == pytest.approx((85 / 104 - 1) * 100)
    assert first["open"] is False
    assert second["peak"] == dates[7]
    assert second["low"] == dates[9]
    assert second["open"] is True


def test_backtest_waits_until_next_market_session_and_skips_stale_readings():
    dates = pd.bdate_range("2025-03-03", periods=15)
    history = pd.DataFrame({"raw": [2, 3, 4], "confirmed": [2, 2, 3]}, index=dates[[4, 6, 13]])
    shifted = backtest._next_session(history, dates)
    assert dates[4] not in shifted.index
    assert shifted.loc[dates[5], "raw"] == 2
    assert shifted.loc[dates[6], "raw"] == 2
    assert shifted.loc[dates[7], "raw"] == 3
    assert dates[13] not in shifted.index
    assert shifted.loc[dates[14], "confirmed"] == 3


def test_score_distinguishes_early_warnings_and_false_alarms():
    dates = pd.bdate_range("2022-01-03", periods=240)
    close = pd.Series(100.0, index=dates)
    close.iloc[100:105] = [98, 95, 92, 89, 87]
    events = backtest.drawdowns(close)
    quads = pd.Series(2, index=dates)
    quads.iloc[5:8] = [3, 4, 3]  # One false alarm, including a Q3-to-Q4 switch.
    quads.iloc[98:100] = 3
    quads.iloc[-8:] = 3  # The recent open stress run stays unscored.

    result, warnings = backtest._score(quads, events, close)
    assert result["flagged"] == result["early"] == 1
    assert result["false_alarms"] == 1
    assert result["scored_alarms"] == 2
    assert result["whipsaws"] == 2
    assert warnings[0]["date"] == dates[98].date().isoformat()
    quads.iloc[98:100] = 2
    quads.iloc[103:105] = 3
    late, _ = backtest._score(quads, events, close)
    assert late["flagged"] == 1
    assert late["early"] == 0


def test_forward_returns_use_benchmark_sessions_and_full_horizons():
    dates = pd.bdate_range("2022-01-03", periods=70)
    close = pd.Series(np.arange(100, 170), index=dates)
    forward = backtest._forward_returns(close)
    assert forward.iloc[0]["one_month"] == pytest.approx(21)
    assert forward.iloc[0]["three_months"] == pytest.approx(63)
    assert pd.isna(forward.iloc[7]["three_months"])
    quotas = backtest._outcomes(pd.Series(2, index=dates), forward)
    assert quotas[1]["count"] == 7
    assert quotas[1]["up_pct"] == 100
    assert quotas[0]["up_pct"] is None


def test_report_keeps_published_dates_and_earlier_coverage_separate():
    dates = pd.bdate_range("1996-01-01", "2026-12-04")
    hyg_dates = dates[dates >= "2007-04-11"]
    spread = pd.Series(np.linspace(2, 1, len(dates)), index=dates)
    yields = pd.Series(np.linspace(3, 4, len(dates)), index=dates)
    hyg = pd.Series(np.linspace(70, 80, len(hyg_dates)), index=hyg_dates)
    benchmark = pd.Series(np.linspace(500, 8000, len(dates)), index=dates)
    prices = pd.DataFrame({("Close", "HYG"): hyg, ("Adj Close", "HYG"): hyg,
                           ("Adj Close", "IEF"): hyg, ("Close", "^GSPC"): benchmark})
    report = backtest.build_report(prices, {"DGS10": yields, "BAA10Y": spread})

    assert set(report["test"]["summary"]) == {"fixed", "orca", "hedged"}
    assert report["test"]["start"] == "2013-01-01"
    assert report["earlier"]["fixed"]["start"] == "1997-01-01"
    assert report["earlier"]["orca"]["start"] > "2007-04-11"
    assert report["published"]["matches"]["orca"] == {"hits": 3, "compared": 6}
    baseline = report["published"]["variants"][0]
    assert baseline["hits"] == 3
    assert baseline["quotes"] == 4
    assert report["published"]["rows"][1]["hyg"] == -0.40
