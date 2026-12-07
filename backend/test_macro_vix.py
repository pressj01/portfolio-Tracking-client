from datetime import date

import numpy as np
import pandas as pd
import pytest

import macro_vix as mv


@pytest.mark.parametrize("ratio,state", [(0.80, "Calm"), (0.90, "Normal"), (0.97, "Flattening"), (1.0, "Inverted"), (1.2, "Inverted")])
def test_curve_state_bands(ratio, state):
    assert mv.curve_state(ratio) == state


def test_vix_level_bands():
    assert [mv.vix_level(v) for v in (12, 17, 21.67, 35)] == ["low", "normal", "elevated", "high"]


def _closes(n=2800, seed=1):
    idx = pd.bdate_range(end="2026-12-04", periods=n)
    rng = np.random.default_rng(seed)
    vix = 18 + np.cumsum(rng.normal(0, 0.3, n)).clip(-6, 20)
    spx = 4000 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    return pd.DataFrame({
        "^VIX9D": vix * 1.04, "^VIX": vix, "^VIX3M": vix / 0.96, "^VIX6M": vix / 0.93,
        "^SKEW": 140 + rng.normal(0, 5, n), "^VVIX": 95 + rng.normal(0, 5, n), "^GSPC": spx,
    }, index=idx)


def test_report_ratios_and_summary():
    r = mv.build_report(_closes())
    assert [x["key"] for x in r["levels"]] == ["VIX9D", "VIX", "VIX3M", "VIX6M"]
    assert r["ratios"]["vix_vix3m"]["now"] == pytest.approx(0.96, abs=0.005)
    assert r["ratios"]["vix9d_vix"]["now"] == pytest.approx(1.04, abs=0.005)
    assert r["summary"]["state"] == "Flattening"
    assert r["ratios"]["days_inverted"] == 0 and r["ratios"]["days_counted"] == 252
    assert len(r["curve"]["now"]) == 4 and r["curve"]["week"][1] is not None


def test_volatility_premium_is_implied_minus_realized():
    c = _closes()
    p = mv.volatility_premium(c)
    rv = mv.realized_vol(c["^GSPC"]).iloc[-1]
    assert p["premium"] == pytest.approx(c["^VIX"].iloc[-1] - rv, abs=0.05)
    assert 0 <= p["days_below_zero"] <= 252


def test_pick_expiration_nearest_30_days():
    today = date(2026, 12, 7)
    exps = ["2026-12-08", "2026-12-31", "2027-01-05", "2027-01-15", "2027-03-19"]
    assert mv.pick_expiration(exps, today) == ("2027-01-05", 29)
    assert mv.pick_expiration(["2026-12-08"], today) is None


def test_spx_skew_from_chain_legs():
    # Put IVs rise as strikes fall: 25-delta put IV should exceed the 25-delta call IV.
    from options_pricing import black_scholes

    spot, dte = 6000.0, 30
    T = dte / 365

    def frame(kind):
        rows = []
        for k in range(5000, 6700, 25):
            iv = 0.18 + 1.2 * max(0.0, (spot - k) / spot) - 0.3 * max(0.0, (k - spot) / spot)
            price = black_scholes(spot, k, T, mv.RISK_FREE, mv.SPX_DIVIDEND_YIELD, iv, kind)["price"]
            rows.append(dict(strike=k, bid=price * 0.99, ask=price * 1.01, lastPrice=price))
        return pd.DataFrame(rows)

    puts = mv.chain_legs(frame("put"), "put", spot, dte, live=True)
    calls = mv.chain_legs(frame("call"), "call", spot, dte, live=True)
    s = mv.spx_skew(puts, calls, "2027-01-05", dte, live=True)
    assert s["skew"] > 2
    assert s["put_25_iv"] > s["atm_iv"] > s["call_25_iv"]
    assert s["put_strike"] < spot < s["call_strike"]
