import numpy as np
import pandas as pd
import pytest

import macro_pulse as mp


@pytest.mark.parametrize("short,long,name", [
    (47, 29, "bear flattener"),     # short rose more than long
    (-10, -40, "bull flattener"),   # long fell more than short
    (10, 40, "bear steepener"),     # long rose more than short
    (-40, -10, "bull steepener"),   # short fell more than long
    (20, 22, "little change in slope"),
])
def test_curve_move_names(short, long, name):
    assert mp.curve_move(short, long)[0] == name


def test_slope_state_bands():
    assert mp.slope_state(-5) == "Inverted"
    assert mp.slope_state(22) == "Flat"
    assert mp.slope_state(74) == "Normal"
    assert mp.slope_state(250) == "Steep"


def _series(values, freq="B", end="2026-12-04"):
    return pd.Series(values, index=pd.date_range(end=end, periods=len(values), freq=freq), dtype=float)


def test_asset_card_trend_rules():
    up = _series(np.linspace(100, 200, 400))
    assert mp.asset_card(up, "Up", "UP")["trend"] == "Bullish"
    down = _series(np.linspace(200, 100, 400))
    assert mp.asset_card(down, "Down", "DN")["trend"] == "Bearish"
    # Long rise then a sharp drop: below the 50-day while the 50-day is still above the 200-day.
    dip = _series(np.r_[np.linspace(100, 200, 380), np.linspace(200, 170, 20)])
    card = mp.asset_card(dip, "Dip", "DIP")
    assert card["trend"] == "Neutral" and not card["above_50"] and card["ma50_above_200"]


def test_monthly_regime_reports_change_from_last_month():
    quadrant = {
        "fred_growth_z": 0.5, "fred_inflation_z": 0.4,
        "fred_indicators": {
            "A": {"category": "growth", "z_score": 0.3, "latest_date": "2026-10-01"},
            "B": {"category": "growth", "z_score": -0.1, "latest_date": "2026-10-01"},
            "CPI": {"category": "inflation", "z_score": 0.6, "latest_date": "2026-10-01"},
        },
        "fred_history": {"months": ["2026-08", "2026-09", "2026-10"], "quadrants": [1, 3, 2]},
    }
    r = mp.monthly_regime(quadrant)
    assert r["name"] == "Reflation" and r["previous_name"] == "Stagflation" and r["changed"]
    assert (r["growth_up"], r["growth_n"], r["inflation_up"], r["inflation_n"]) == (1, 2, 1, 1)
    assert r["data_month"] == "2026-10"


def test_cross_check_reads_falling_inflation_inputs_as_deflation_side():
    n = 1100  # 3 years of scoring history + 13 weeks + a 26-week trail
    idx = pd.bdate_range(end="2026-12-04", periods=n)
    rng = np.random.default_rng(3)
    walk = lambda drift: pd.Series(100 * np.exp(np.cumsum(rng.normal(drift, 0.01, n))), index=idx)
    prices = pd.DataFrame({"HG=F": walk(0.0003), "GC=F": walk(0.0), "XLY": walk(0.0003), "XLP": walk(0.0), "DBC": walk(0.0)})
    # Commodities and breakevens fall hard over the last quarter.
    prices.loc[prices.index[-65:], "DBC"] *= np.linspace(1, 0.8, 65)
    be = pd.Series(2.3 + rng.normal(0, 0.02, n), index=idx)
    be.iloc[-65:] -= np.linspace(0, 0.4, 65)
    fred = {"T10YIE": be, "T5YIFR": be + 0.05, "ICSA": pd.Series(220000.0, index=pd.date_range(end="2026-11-28", periods=180, freq="W-SAT"))}
    cc = mp.market_cross_check(prices, fred)
    assert cc is not None
    assert cc["inflation"] < -1
    assert cc["quadrant"] in (1, 4)  # inflation side is down
    assert {r["key"] for r in cc["inputs"]} >= {"breakeven10", "fwd5y5y", "dbc", "copper_gold", "disc_staples"}
    assert len(cc["trail"]) == 26
