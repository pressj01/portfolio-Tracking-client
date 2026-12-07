import numpy as np
import pandas as pd
import pytest

import macro_liquidity as ml


def _llama(values, end="2026-12-07"):
    idx = pd.date_range(end=end, periods=len(values), freq="D")
    return [{"date": str(int(d.timestamp())), "totalCirculatingUSD": {"peggedUSD": float(v)}} for d, v in zip(idx, values)]


def test_llama_series_parses_records():
    s = ml.llama_series(_llama([1e9, 2e9, 3e9]))
    assert list(s.values) == [1e9, 2e9, 3e9] and s.index[-1] == pd.Timestamp("2026-12-07")


def test_tether_state_contracting_since_last_zero_cross():
    # Rise for 300 days, then fall for 100: the 60-day change turns negative partway into the fall.
    vals = np.r_[np.linspace(100e9, 190e9, 300), np.linspace(190e9, 170e9, 100)]
    t = ml.tether_state(ml.llama_series(_llama(vals)))
    assert t["state"] == "Contracting" and not t["expanding"]
    assert t["pct_60"] < 0 and t["chg_60"] < 0
    assert t["high"] == 190.0 and t["from_high"] < 0
    assert 0 < t["days"] < 100


def test_supply_row_changes():
    s = ml.llama_series(_llama(np.linspace(100e9, 160e9, 61)))
    r = ml.supply_row(s, "usdt", "Tether")
    assert r["supply"] == 160.0 and r["chg_60"] == 60.0 and r["pct_60"] == 60.0 and r["from_high"] == 0


def test_btc_study_groups_by_supply_direction():
    idx = pd.date_range("2018-01-01", periods=900, freq="D")
    usdt = pd.Series(np.r_[np.linspace(1, 2, 450), np.linspace(2, 1, 450)] * 1e10, index=idx)
    btc = pd.Series(np.linspace(1000, 5000, 900), index=idx)
    st = ml.btc_study(usdt, btc)
    states = {r["state"]: r for r in st["rows"]}
    assert set(states) == {"Expanding", "Contracting"}
    assert states["Expanding"]["up"] == 100 and states["Expanding"]["days"] > 300


def test_net_liquidity_units_and_reserves():
    w = pd.date_range(end="2026-12-02", periods=60, freq="W-WED")
    fred = {
        "WALCL": pd.Series(6_600_000.0, index=w),          # millions
        "WTREGEN": pd.Series(800_000.0, index=w),           # millions
        "RRPONTSYD": pd.Series(30.0, index=pd.date_range(end="2026-12-03", periods=420, freq="D")),  # billions
        "WRESBAL": pd.Series(2_905_420.0, index=w),         # millions
        "SOFR": pd.Series(3.93, index=pd.bdate_range(end="2026-12-03", periods=80)),
        "IORB": pd.Series(3.90, index=pd.bdate_range(end="2026-12-03", periods=80)),
    }
    f = ml.fed_plumbing(fred)
    net, res = f["rows"]
    assert net["now"] == pytest.approx(5.77, abs=0.001)
    assert res["now"] == pytest.approx(2.91, abs=0.01)   # trillions, not 2905
    assert f["sofr_iorb"]["now"] == 3 and f["sofr_iorb"]["above"] == 60
