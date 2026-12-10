import numpy as np
import pandas as pd
import pytest

import risk_consensus as rc


def test_consensus_bands():
    assert rc.consensus_label(0.5) == rc.ON
    assert rc.consensus_label(1 / 3) == rc.ON
    assert rc.consensus_label(0.2) == rc.NEUTRAL
    assert rc.consensus_label(-0.2) == rc.NEUTRAL
    assert rc.consensus_label(-1 / 3) == rc.OFF
    assert rc.consensus_label(None) is None


def test_combine_votes_skips_missing_readings():
    idx = pd.date_range("2026-01-02", periods=2, freq="W-FRI")
    frame = pd.DataFrame({
        "a": pd.Series([rc.OFF, rc.ON], index=idx, dtype=object),
        "b": pd.Series([rc.OFF, None], index=idx, dtype=object),
        "c": pd.Series([rc.NEUTRAL, float("nan")], index=idx, dtype=object),
    })
    score, labels = rc.combine_votes(frame)
    assert score.iloc[0] == pytest.approx(-2 / 3)
    assert labels.iloc[0] == rc.OFF
    # Only "a" votes in week two.
    assert score.iloc[1] == 1.0
    assert labels.iloc[1] == rc.ON


def test_two_week_filter_needs_two_weeks_to_flip():
    idx = pd.date_range("2026-01-02", periods=6, freq="W-FRI")
    raw = pd.Series([rc.ON, rc.OFF, rc.ON, rc.OFF, rc.OFF, rc.OFF], index=idx, dtype=object)
    assert list(rc._two_week_filter(raw)) == [rc.ON, rc.ON, rc.ON, rc.ON, rc.OFF, rc.OFF]


def test_app_regime_vote_is_neutral_when_maps_disagree():
    assert rc.app_regime_now(2, 4) == rc.NEUTRAL  # econ Reflation, markets Deflation -> Hold
    assert rc.app_regime_now(1, 2) == rc.ON
    assert rc.app_regime_now(3, 4) == rc.OFF
    assert rc.app_regime_now(None, 4) is None


def test_app_regime_history_waits_for_publication():
    weeks = pd.date_range("2026-01-02", "2026-04-24", freq="W-FRI")
    market = pd.Series(1, index=weeks)
    hist = {"months": ["2026-01"], "quadrants": [1]}
    votes = rc.app_regime_votes(weeks, market, hist)
    # January data is usable from March 1st, not before.
    assert votes[votes.index < "2026-03-01"].isna().all() or all(v is None for v in votes[votes.index < "2026-03-01"])
    assert all(v == rc.ON for v in votes[votes.index >= "2026-03-01"])


def test_parse_sp500_members_reads_ticker_column():
    html = (
        '<table class="wikitable" id="constituents"><tbody>'
        "<tr><th>Symbol</th><th>Security</th></tr>"
        '<tr><td id="x"><a href="#">MMM</a></td><td>3M</td></tr>'
        "<tr><td><a>BRK.B</a></td><td>Berkshire</td></tr>"
        "<tr><td>MMM</td><td>dup</td></tr>"
        "</tbody></table><table><tr><td>NOTME</td></tr></table>"
    )
    assert rc.parse_sp500_members(html) == ["MMM", "BRK-B"]


def _regime_returns(seed=0):
    rng = np.random.default_rng(seed)
    calm = rng.normal(0.004, 0.01, 300)
    crash = rng.normal(-0.01, 0.045, 60)
    return np.concatenate([calm, crash, rng.normal(0.004, 0.01, 300)])


def test_hmm_separates_calm_and_crisis():
    r = _regime_returns()
    vol = np.r_[np.full(300, 0.01), np.full(60, 0.045), np.full(300, 0.01)]
    noise = np.random.default_rng(2).normal(0, 0.1, len(r))
    X = np.column_stack([r, np.log(vol) + noise])
    fit = rc.fit_hmm((X - X.mean(0)) / X.std(0), 2, n_init=2, seed=1)
    labels = rc._hmm_state_labels(fit["smoothed"], r)
    hard = np.array([labels[k] for k in fit["smoothed"].argmax(1)])
    assert (hard[320:350] == "CRISIS").mean() > 0.8
    assert (hard[:280] == "CALM-BULL").mean() > 0.8


def test_hmm_param_count_matches_full_covariance():
    assert rc.hmm_param_count(2, 4) == 31
    assert rc.hmm_param_count(3, 4) == 50


def test_jump_model_penalty_reduces_switches():
    r = _regime_returns(3)
    X = np.column_stack([pd.Series(r).ewm(halflife=6).mean(), pd.Series(r).ewm(halflife=6).std().bfill()])
    X = (X - X.mean(0)) / X.std(0)
    loose = rc.fit_jump(X, lam=0.0, n_init=3)
    tight = rc.fit_jump(X, lam=50.0, n_init=3)
    assert rc._runs(tight["states"])[1] < rc._runs(loose["states"])[1]
    s = tight["states"]
    assert s[330] != s[100] and s[100] == s[600]


def test_participation_counts_members_above_average():
    idx = pd.bdate_range("2024-01-01", periods=260)
    up = pd.Series(np.linspace(100, 200, 260), index=idx)
    down = pd.Series(np.linspace(200, 100, 260), index=idx)
    out = rc.participation(pd.DataFrame({"A": up, "B": up, "C": up, "D": down, "E": up, "F": down}), "test")
    assert out["above200"] == 4 and out["total"] == 6
    assert out["pct200"] == 67


def _synthetic_prices(weeks=1300, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end="2026-12-04", periods=weeks * 5)
    n = len(idx)

    def walk(drift, vol, start):
        return pd.Series(start * np.exp(np.cumsum(rng.normal(drift, vol, n))), index=idx)

    cols = {t: walk(0.0003, 0.01, 100) for t in rc.PRICE_TICKERS}
    cols["^TNX"] = pd.Series(4 + np.cumsum(rng.normal(0, 0.03, n)), index=idx)
    cols["^VIX"] = pd.Series(np.clip(18 + np.cumsum(rng.normal(0, 0.5, n)), 9, 80), index=idx)
    cols["^VIX3M"] = cols["^VIX"] * 1.05
    return pd.DataFrame(cols)


def test_build_report_without_fred_or_quadrant():
    prices = _synthetic_prices()
    feats_h = rc.hmm_features(prices)
    feats_j, rets_j = rc.jump_features(prices)
    hmm_model = rc.fit_hmm_models(feats_h, k_range=range(2, 4))
    jump_model = rc.fit_jump_models(feats_j, rets_j, lams=(0, 5, 25))
    report = rc.build_report(prices, {}, None,
                             hmm=rc.apply_hmm(feats_h, hmm_model),
                             jump=rc.apply_jump(feats_j, rets_j, jump_model))
    assert report["consensus"]["label"] in (rc.ON, rc.NEUTRAL, rc.OFF)
    keys = [m["key"] for m in report["models"]]
    assert keys == ["scorecard", "hmm", "jump", "market_rule", "hedged_credit", "app_regime"]
    # No quadrant data -> those two cannot vote.
    votes = {m["key"]: m["vote"] for m in report["models"]}
    assert votes["market_rule"] is None and votes["app_regime"] is None
    assert report["consensus"]["voting"] == 4
    weeks = report["history"]["weeks"]
    assert len(weeks) == rc.HISTORY_WEEKS
    for row in report["history"]["rows"].values():
        assert len(row) == len(weeks)
        assert all(v in (None, rc.ON, rc.NEUTRAL, rc.OFF) for v in row)
    assert report["history"]["rows"]["consensus"][-1] == report["consensus"]["label"]
    market = report["history"]["market"]
    assert len(market["spx"]) == len(weeks) and market["spx"][-1] is not None
    assert len(market["rsp"]) == len(weeks)


def test_market_history_keeps_selloffs_that_reach_the_strip():
    days = pd.bdate_range("2020-01-01", periods=900)
    path = np.concatenate([np.linspace(100, 120, 200), np.linspace(120, 90, 100),  # -25%, before the strip
                           np.linspace(90, 130, 300), np.linspace(130, 110, 150), np.linspace(110, 140, 150)])
    prices = pd.DataFrame({"^GSPC": path, "RSP": path / 2}, index=days)
    hist_idx = prices["^GSPC"].resample("W-FRI").last().index[-100:]
    out = rc.market_history(prices, hist_idx)
    assert out["spx"][-1] == 140.0 and out["rsp"][-1] == 70.0
    assert len(out["selloffs"]) == 1  # the earlier one bottomed before the strip began
    event = out["selloffs"][0]
    assert event["depth"] <= -10 and event["peak"] <= event["cross"] <= event["trough"]
    assert not event["ongoing"]


def test_apply_reuses_fit_on_newer_weeks():
    prices = _synthetic_prices(weeks=700)
    feats = rc.hmm_features(prices)
    model = rc.fit_hmm_models(feats.iloc[:-3], k_range=range(2, 3))
    out = rc.apply_hmm(feats, model)  # three weeks newer than the fit
    assert len(out["votes"]) == len(feats)
    assert out["votes"].iloc[-1] in (rc.ON, rc.NEUTRAL, rc.OFF)


def test_four_model_blend_layers():
    on, neu, off = rc.ON, rc.NEUTRAL, rc.OFF
    # Hedged credit or the jump model alone makes it risk-off.
    assert rc.four_model_blend(on, on, on, off) == (off, ["hedged_credit"])
    assert rc.four_model_blend(on, off, on, on) == (off, ["jump"])
    # The quadrant rule or an off-calm HMM only makes it cautious.
    assert rc.four_model_blend(on, on, off, on) == (neu, ["market_rule"])
    assert rc.four_model_blend(neu, on, on, on) == (neu, ["hmm"])
    assert rc.four_model_blend(on, on, on, on) == (on, [])
    assert rc.four_model_blend(None, None, None, None) == (None, [])
    # Everything firing lists every input.
    assert rc.four_model_blend(off, off, off, off) == (off, ["hedged_credit", "jump", "market_rule", "hmm"])
