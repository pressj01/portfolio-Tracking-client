import numpy as np
import pandas as pd

import risk_accuracy as ra
import risk_consensus as rc


def _weeks(n, end="2026-12-04"):
    return pd.date_range(end=end, periods=n, freq="W-FRI")


def test_selloffs_finds_peak_cross_and_trough():
    idx = _weeks(12)
    close = pd.Series([100, 105, 103, 98, 94, 90, 92, 99, 106, 104, 100, 93], index=idx, dtype=float)
    ev = ra.selloffs(close)
    assert len(ev) == 2
    first = ev[0]
    assert first["peak"] == idx[1] and first["cross"] == idx[4] and first["trough"] == idx[5]
    assert round(first["depth"], 4) == round(90 / 105 - 1, 4)
    assert ev[1].get("ongoing") and ev[1]["peak"] == idx[8]


def test_block_indices_shape_and_range():
    rng = np.random.default_rng(0)
    idx = ra._block_indices(100, rng, n_boot=7, block=13)
    assert idx.shape == (7, 100)
    assert idx.min() >= 0 and idx.max() < 100


def test_econ_quadrant_votes_wait_two_months():
    weeks = pd.date_range("2026-01-02", "2026-04-24", freq="W-FRI")
    votes = ra.econ_quadrant_votes(weeks, {"months": ["2026-01"], "quadrants": [4]})
    assert all(v is None for v in votes[votes.index < "2026-03-01"])
    assert all(v == rc.OFF for v in votes[votes.index >= "2026-03-01"])


def _market(n=600, seed=1):
    """Calm uptrend with two crashes; returns weekly closes."""
    rng = np.random.default_rng(seed)
    r = rng.normal(0.004, 0.004, n)  # calm enough that only the two crashes reach -10%
    r[200:215] = -0.03
    r[420:432] = -0.035
    return pd.Series(100 * np.cumprod(1 + r), index=_weeks(n))


def test_a_rule_that_sees_crashes_coming_scores_better():
    close = _market()
    idx = close.index
    good = pd.Series(rc.ON, index=idx, dtype=object)
    good.iloc[198:216] = rc.OFF
    good.iloc[418:433] = rc.OFF
    bad = pd.Series(rc.ON, index=idx, dtype=object)
    bad.iloc[100:118] = rc.OFF  # alarm in calm water
    bad.iloc[300:315] = rc.OFF
    out = ra.score_rules({"hedged_credit": good, "jump": bad}, idx, close, None, common_start=idx[0])
    rules = {r["key"]: r for r in out["rules"]}
    g, b = rules["hedged_credit"], rules["jump"]
    assert g["early"] == 2 and g["missed"] == 0
    assert b["missed"] == 2 and b["early"] == 0
    assert b["false_alarms"] == 2
    assert g["timing_common"]["max_dd"] > b["timing_common"]["max_dd"]
    assert g["timing_common"]["sharpe"] > b["timing_common"]["sharpe"]
    assert out["ranking"][0] == "hedged_credit"
    assert g["tuned_on"] == "2026-12-06"  # Hedged HYG cut-off was set on this history


def test_neutral_alone_is_not_an_early_warning():
    close = _market()
    idx = close.index
    always_neutral = pd.Series(rc.NEUTRAL, index=idx, dtype=object)
    out = ra.score_rules({"scorecard": always_neutral}, idx, close, None, common_start=idx[0])
    r = out["rules"][0]
    assert r["early"] == 0 and r["cautious"] == r["selloffs_seen"]


def test_live_record_scores_after_four_weeks():
    close = _market(30)
    weeks = close.index
    rows = [{"week": w.strftime("%Y-%m-%d"), "model": "consensus", "vote": rc.ON} for w in weeks[-6:]]
    rec = ra.live_record(rows, close)
    assert rec["weeks"] == 6
    assert rec["scored"] == 2  # only the first two saved weeks have 4 weeks after them
    assert rec["models"]["consensus"]["on"]["weeks"] == 2
