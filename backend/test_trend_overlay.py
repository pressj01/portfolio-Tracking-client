import numpy as np
import pandas as pd
import pytest

import macro_verdicts as mvd
import trend_overlay as to


def _trend(n, drift, vol=0.01, seed=0, start=100.0):
    rng = np.random.default_rng(seed)
    return start * np.exp(np.cumsum(drift + vol * rng.standard_normal(n)))


def _panel(n=900, seed=1):
    """Every ticker as a random walk with a small drift, on business days."""
    idx = pd.bdate_range("2015-01-02", periods=n)
    rng = np.random.default_rng(seed)
    cols = {}
    for k, t in enumerate(to.ALL_TICKERS):
        cols[t] = _trend(n, rng.normal(0.0002, 0.0006), 0.01, seed=seed + k)
    return pd.DataFrame(cols, index=idx)


def test_vams_score_sign_follows_trend():
    idx = pd.bdate_range("2020-01-01", periods=400)
    up = to.vams_score(pd.Series(_trend(400, 0.002), index=idx))
    down = to.vams_score(pd.Series(_trend(400, -0.002), index=idx))
    assert up.iloc[-1] > to.ENTER and down.iloc[-1] < -to.ENTER
    assert up.iloc[: max(to.LOOKBACKS)].isna().all()


def test_vams_states_hysteresis():
    s = pd.Series([0.6, 0.4, 0.3, 0.2, -0.3, -0.6, -0.4, -0.2, np.nan, 0.1])
    st = to.vams_states(s)
    # Bullish holds above EXIT (0.25), drops to neutral below it, bearish needs -ENTER.
    assert st.tolist()[:8] == [1, 1, 1, 0, 0, -1, -1, 0]
    assert np.isnan(st.iloc[8]) and st.iloc[9] == 0


def test_confirm_needs_consecutive_days():
    raw = pd.Series([1.0] * 5 + [2.0] * 3 + [1.0] + [2.0] * 5)
    conf, cand, streak = to._confirm(raw, days=5)
    assert conf.iloc[4] == 1 and conf.iloc[8] == 1 and conf.iloc[-2] == 1 and conf.iloc[-1] == 2
    assert cand == 2 and streak == 5


@pytest.mark.parametrize("expect,state,equity_like,want", [
    (1, 1, True, 1.0), (1, 0, True, 0.5), (1, -1, True, 0.0),
    (-1, -1, True, -1.0), (-1, 0, True, 0.0), (-1, 0, False, -0.5), (-1, 1, False, 0.0),
    (0, 1, False, 0.0), (0, -1, True, 0.0),
])
def test_overlay_exposure_rules(expect, state, equity_like, want):
    ticker = "SPY" if equity_like else "TLT"
    e = pd.DataFrame({ticker: [float(expect)]})
    s = pd.DataFrame({ticker: [float(state)]})
    assert to.overlay_exposure(e, s)[ticker].iloc[0] == want


def test_regime_follows_indicator_majority():
    n = 400
    idx = pd.bdate_range("2018-01-01", periods=n)
    panel = pd.DataFrame(index=idx)
    for t in to.INDICATOR_TICKERS:
        panel[t] = _trend(n, 0.0, 0.002, seed=hash(t) % 1000)
    # Growth up: SPY, discretionary, industrials, copper, credit, small caps all rising
    # relative to their pairs; inflation down: TIP/IEF, DBC, XLE/SPY, copper... falling.
    for t, d in {"SPY": 0.002, "XLY": 0.004, "XLI": 0.004, "HYG": 0.003, "IWM": 0.004,
                 "XLP": 0.0, "XLU": 0.0, "TIP": -0.002, "IEF": 0.002, "DBC": -0.003,
                 "XLE": -0.002, "GC=F": 0.0}.items():
        panel[t] = _trend(n, d, 0.004, seed=len(t))
    panel["HG=F"] = _trend(n, 0.0, 0.004, seed=7)
    reg = to.regime_history(panel)
    assert reg["quad"].iloc[-1] == 1  # Goldilocks
    shares = to.confirming_shares(to.indicator_states(panel), idx[-1])
    assert max(shares, key=lambda q: shares[q] or 0) == 1


def test_build_report_shape_and_json():
    import json

    rep = to.build_report(_panel())
    assert rep["regime"]["quad"] in to.QUADS
    rows = [r for g in rep["groups"] for r in g["rows"]]
    assert len(rows) == len(to.UNIVERSE_TICKERS)
    assert sum(rep["counts"].values()) == len(rows)
    for r in rows:
        assert r["trade"] in to.TRADES
        assert r["exposure"] == to.TRADES[r["trade"]]["exposure"]
    json.dumps(rep)


def test_accuracy_report_runs_and_is_lagged():
    import json

    m = to.model(_panel(n=1400))
    acc = to.accuracy_report(m, None, horizon_weeks=4, long_only=True)
    assert set(acc["regimes"]["methods"]) == {"overlay", "market"}
    assert set(acc["positions"]["methods"]) == set(to.METHODS)
    for meth in acc["positions"]["methods"].values():
        assert meth["avg_net_pct"] >= 0  # long-only never goes net short
    json.dumps(acc)

    # A position set at the close earns the next session's return, not today's.
    idx = pd.bdate_range("2020-01-01", periods=4)
    expo = pd.DataFrame({"A": [1.0, 0.0, 1.0, 1.0]}, index=idx)
    rets = pd.DataFrame({"A": [np.nan, 0.10, 0.20, 0.30]}, index=idx)
    port = to._portfolio(expo, rets)
    assert port.iloc[1] == pytest.approx(0.10) and port.iloc[2] == 0.0 and port.iloc[3] == pytest.approx(0.30)


def test_ticker_backtest_rejects_unknown():
    m = to.model(_panel())
    with pytest.raises(ValueError):
        to.ticker_backtest(m["panel"], m["expect"], m["states"], "NOPE")
    out = to.ticker_backtest(m["panel"], m["expect"], m["states"], "SPY", long_only=True)
    assert out["methods"]["overlay"]["time_short_pct"] == 0


def test_overlay_verdict():
    v = mvd.extract("overlay", {"regime": {"name": "Reflation", "text": "Growth and inflation both accelerating",
                                           "since": "2026-11-01"},
                                "counts": {"LONG_MAX": 3, "LONG_HALF": 2, "SHORT_MAX": 1, "SHORT_HALF": 0, "NONE": 4}})
    assert v["verdict"] == "Reflation" and "5 long · 1 short" in v["detail"]
