"""Fair value math (fair_value.py). Made-up companies and numbers throughout."""
import math
from datetime import date, timedelta

import pytest

import fair_value as fv
import valuation as ve

TODAY = date(2026, 6, 30)


def quarters(values, start=date(2016, 3, 31)):
    return [(start + timedelta(days=91 * i), v) for i, v in enumerate(values)]


def test_next_twelve_months_weights_by_time_left_in_the_fiscal_year():
    assert fv.next_twelve_months(4.0, 6.0, date(2026, 12, 31), TODAY) == pytest.approx(4.0 * 184 / 365 + 6.0 * 181 / 365)
    assert fv.next_twelve_months(4.0, 6.0, date(2026, 6, 1), TODAY) == 6.0        # year already over
    assert fv.next_twelve_months(None, 6.0, date(2026, 12, 31), TODAY) == 6.0
    assert fv.next_twelve_months(4.0, None, date(2026, 12, 31), TODAY) == 4.0


def test_ttm_and_forward_pe_history():
    assert fv.ttm_series(quarters([1, 1, 1, 1, 2]))[-1][1] == 5
    months = [(date(2020, 1, 31) + timedelta(days=30 * i), 100.0) for i in range(40)]
    estimates = quarters([1.25] * 30, start=date(2019, 12, 31))
    history = fv.forward_pe_history(months, estimates, today=date(2023, 6, 1))
    assert history and set(history) == {20.0}
    assert fv.forward_pe_history(months, quarters([-1.0] * 30, start=date(2019, 12, 31)), today=date(2023, 6, 1)) == []


def test_cyclicality_separates_steady_from_boom_and_bust():
    steady = fv.ttm_series(quarters([1.0 + 0.02 * i for i in range(44)]))
    calm = fv.cyclicality(steady, "Consumer Defensive", "Beverages")
    assert calm["label"] == fv.STABLE and calm["score"] < 30
    swings = [3.0, 2.5, 1.0, -0.5, 0.5, 2.0, 4.0, 5.0, 3.0, 1.0, 0.2, 1.5] * 4
    wild = fv.cyclicality(fv.ttm_series(quarters(swings)), "Technology", "Semiconductor Memory")
    assert wild["label"] == fv.DEEP_CYCLICAL and wild["score"] >= 60 and "fell" in wild["reasons"][0]
    dip = [1.0 + 0.05 * i for i in range(20)] + [1.4, 1.1, 0.9, 0.8] + [1.0 + 0.1 * i for i in range(20)]
    grower = fv.cyclicality(fv.ttm_series(quarters(dip)), "Technology", "Semiconductors", growth=0.5)
    assert grower["label"] == fv.GROWTH_CYCLICAL


def test_mid_cycle_eps_averages_yearly_earnings_and_estimates():
    ttm = fv.ttm_series(quarters([1.0] * 24))
    assert fv.mid_cycle_eps(ttm, (10.0,)) == pytest.approx((4.0 * 5 + 10.0) / 6)


def test_target_rolls_forward_and_blends_own_history():
    hist = [20.0] * 60
    t = fv.twelve_month_target(price=100.0, fy0=4.0, fy1=5.0, ntm=5.0, ntm_low=4.0, ntm_high=6.0,
                               pe_history=hist, coe=0.08, dividend=2.0)
    assert t["pe_today"] == 20.0 and t["pe_used"] == 20.0 and t["base"] == pytest.approx(100 * 1.08 - 2)
    assert t["low"] < t["base"] < t["high"]
    fast = fv.twelve_month_target(price=100.0, fy0=2.0, fy1=5.0, ntm=5.0, ntm_low=5.0, ntm_high=5.0,
                                  pe_history=[], coe=0.08)
    assert "fast_growth" in fast["notes"] and fast["eps_used"] == 3.5 and fast["pe_own_median"] is None
    assert fv.twelve_month_target(price=100.0, fy0=-1.0, fy1=-0.5, ntm=-0.5, ntm_low=None, ntm_high=None,
                                  pe_history=hist, coe=0.08) is None


def test_cost_of_equity_is_bounded():
    assert fv.cost_of_equity(0.2, 0.04) == fv.COE_FLOOR
    assert fv.cost_of_equity(3.0, 0.05) == fv.COE_CAP
    assert fv.cost_of_equity(1.0, 0.04) == pytest.approx(0.09)


def test_scenarios_own_history_and_blend():
    s = fv.scenario_dcf(ve.discounted_cash_flow, base_fcf=100.0, growth=0.10, discount=0.09, terminal=0.025,
                        years=10, net_cash=0.0, shares=10.0)
    v = s["values"]
    assert v["bear"] < v["base"] < v["bull"] and s["growth"]["bear"] == 0.05
    own = fv.own_history_value(5.0, [10.0, 20.0, 30.0] * 20)
    assert own == {"low": 50.0, "base": 100.0, "high": 150.0}
    blend = fv.intrinsic_value(s, own, None)
    assert blend["base"] == pytest.approx(0.6 * s["expected"] + 0.4 * 100.0, abs=0.01)
    only_fallback = fv.intrinsic_value(None, None, {"value": 80.0, "low": 60.0, "high": 90.0})
    assert only_fallback["base"] == 80.0 and only_fallback["methods"][0]["id"] == "sector_multiples"
    assert fv.intrinsic_value(None, None, None) is None


def test_buy_below_and_stale_estimates():
    assert fv.buy_below(100.0, fv.DEEP_CYCLICAL) == {"price": 65.0, "margin": 0.35}
    assert fv.stale_estimates(-0.44, 0.01)["price_change"] == -0.44
    assert fv.stale_estimates(-0.44, -0.30) is None and fv.stale_estimates(-0.10, 0.0) is None


def test_price_cone_quantiles_and_odds():
    cone = fv.price_cone(100.0, 0.30, 0.08)
    last = cone["points"][-1]
    assert cone["points"][0]["p5"] == 100.0 and last["p5"] < last["p25"] < last["p50"] < last["p75"] < last["p95"]
    assert last["p50"] == pytest.approx(100 * math.exp(0.08 - 0.045), abs=0.01)
    assert 0.5 < cone["prob_above"] < 0.6


def test_cone_record_counts_a_steady_random_walk_mostly_inside():
    import numpy as np
    rng = np.random.default_rng(7)
    logs = rng.standard_t(5, 25 * 252) * math.sqrt(3 / 5) * 0.25 / math.sqrt(252) + (0.08 - 0.25 ** 2 / 2) / 252
    closes = list(100 * np.exp(np.concatenate(([0.0], np.cumsum(logs)))))
    rec = fv.cone_record(closes, 0.08)
    assert rec["starts"] > 250 and 0.82 < rec["inside"] < 0.97
    assert fv.cone_record(closes[:300], 0.08) is None


def test_build_end_to_end_and_reit_rules():
    import numpy as np
    closes = list(100 * np.exp(np.linspace(0, 1, 3000) + np.sin(np.arange(3000)) * 0.01))
    data = dict(price=closes[-1], sector="Industrials", industry="Machinery", beta=1.0, risk_free=0.04, dividend=1.0,
                estimates=dict(fy0=8.0, fy1=9.0, fy0_low=7.0, fy1_low=8.0, fy0_high=9.0, fy1_high=10.0,
                               fiscal_year_end=date(2026, 12, 31), analysts=12, source="Yahoo"),
                reported_quarters=quarters([1.8 + 0.02 * i for i in range(44)]),
                month_ends=[(date(2016, 7, 31) + timedelta(days=30 * i), 150.0) for i in range(120)],
                quarter_estimates=quarters([2.0] * 50, start=date(2016, 6, 30)),
                dcf=dict(base_fcf=1e9, growth=0.06, discount=0.09, terminal=0.025, years=10, net_cash=0, shares=1e8),
                daily_closes=closes, price_change_3m=-0.3, estimate_trend=dict(current=9.0, ago_90d=9.0),
                fallback=dict(value=100.0, low=80.0, high=120.0))
    out = fv.build(data, ve.discounted_cash_flow, today=TODAY)
    assert out["target"]["pe_own_median"] == 18.8 and out["intrinsic"]["methods"][0]["id"] == "dcf"
    assert out["buy_below"]["margin"] == fv.MARGIN_OF_SAFETY[out["cyclicality"]["label"]]
    assert out["stale_estimates"] and out["cone"]["record"]["starts"] > 0 and not out["not_available"]
    reit = fv.build({**data, "sector": "Real Estate"}, ve.discounted_cash_flow, today=TODAY)
    assert reit["target"] is None and reit["intrinsic"]["methods"][0]["id"] == "sector_multiples"
    assert reit["not_available"] == ["reit"]
    bank = fv.build({**data, "sector": "Financial Services"}, ve.discounted_cash_flow, today=TODAY)
    assert [m["id"] for m in bank["intrinsic"]["methods"]] == ["own_history"]


def _other(price, quality=None, label=fv.STABLE, wall=None):
    d = dict(base_fcf=100.0, growth=0.08, discount=0.10, terminal=0.025, years=10, net_cash=0.0, shares=10.0)
    scen = fv.scenario_dcf(ve.discounted_cash_flow, base_fcf=100.0, growth=0.08, discount=0.10, terminal=0.025,
                           years=10, net_cash=0.0, shares=10.0)
    iv = fv.intrinsic_value(scen, None, None)
    return iv, fv.other_view(price=price, intrinsic=iv, scenarios=scen, own=None, dcf_inputs=d,
                             dcf=ve.discounted_cash_flow, risk_free=0.04, cycle_label=label, quality=quality,
                             analyst_growth=0.08, wall_street=wall)


def test_other_view_only_when_price_and_value_disagree():
    iv, _ = _other(100.0)
    assert _other(iv["base"] * 1.10)[1] is None
    assert _other(iv["base"] * 1.20)[1]["direction"] == "above"


def test_other_view_works_out_what_the_price_assumes():
    iv, view = _other(1.0)
    view = _other(iv["base"] * 1.6)[1]
    g, r = view["implied_growth"], view["implied_return"]
    assert g["bound"] == "ok" and g["value"] > 0.08 and r["bound"] == "ok" and r["value"] < 0.10
    check = ve.discounted_cash_flow(base_fcf=100.0, growth=g["value"], discount=0.10, terminal_growth=0.025,
                                    years=10, net_cash=0.0, shares=10.0)["value"]
    assert check == pytest.approx(iv["base"] * 1.6, rel=0.01)
    cheap = _other(iv["base"] * 0.5)[1]
    assert cheap["direction"] == "below" and cheap["implied_growth"]["value"] < 0.08 and cheap["quality"] is None


def test_quality_view_needs_a_steady_profitable_low_debt_company():
    good = dict(operating_margin=30.0, roe=40.0, interest_coverage=25.0)
    iv, _ = _other(1.0)
    view = _other(iv["base"] * 1.6, quality=good, wall={"mean": iv["base"] * 1.7})[1]
    q = view["quality"]
    assert q["eligible"] and q["rate"] == 0.06 and q["value"] > iv["base"] and view["wall_street_gap"] > 0
    unreported = _other(iv["base"] * 1.6, quality={**good, "interest_coverage": None})[1]["quality"]
    assert unreported["eligible"] and "interest covered not reported" in unreported["reasons"]
    thin = _other(iv["base"] * 1.6, quality={**good, "operating_margin": 8.0})[1]["quality"]
    assert not thin["eligible"] and "operating margin 8%" in thin["reasons"][0] and "value" not in thin
    cyclical = _other(iv["base"] * 1.6, quality=good, label=fv.DEEP_CYCLICAL)[1]
    assert not cyclical["quality"]["eligible"] and cyclical["cyclical"]


def test_other_view_copes_with_debt_heavy_companies():
    d = dict(base_fcf=10.0, growth=0.03, discount=0.09, terminal=0.025, years=10, net_cash=-900.0, shares=10.0)
    scen = {"growth": {"bear": 0.025, "base": 0.03, "bull": 0.05}}
    iv = {"base": 20.0, "methods": [{"id": "dcf", "base": 20.0}]}
    view = fv.other_view(price=60.0, intrinsic=iv, scenarios=scen, own=None, dcf_inputs=d, dcf=ve.discounted_cash_flow,
                         risk_free=0.04, cycle_label=fv.STABLE, quality=None)
    assert view["implied_growth"]["bound"] in ("ok", "above") and view["implied_return"]["bound"] in ("ok", "below")


def test_return_on_capital_lets_an_efficient_low_margin_business_qualify():
    retailer = dict(operating_margin=4.0, roic=18.0, roe=21.0, interest_coverage=12.0)
    ok, reasons = fv.quality_case(retailer, fv.STABLE)
    assert ok and reasons[0] == "return on invested capital 18%" and "offset" in reasons[1]
    weak = fv.quality_case({**retailer, "roic": 7.0}, fv.STABLE)
    assert not weak[0] and "return on invested capital 7%" in weak[1]
    # Buybacks can push equity negative: ROIC decides, ROE is ignored.
    assert fv.quality_case(dict(operating_margin=45.0, roic=27.0, roe=-50.0, interest_coverage=9.0), fv.STABLE)[0]
    low_cover = fv.quality_case(dict(operating_margin=45.0, roic=27.0, interest_coverage=7.6), fv.STABLE)
    assert not low_cover[0] and low_cover[1] == ["interest covered only 7.6 times (8 needed)"]
    # Without ROIC, return on equity stands in.
    assert fv.quality_case(dict(operating_margin=30.0, roe=40.0, interest_coverage=None), fv.STABLE)[0]
