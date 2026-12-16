from datetime import date
from unittest.mock import patch

from flask import Flask

import macro_recession as mr

TODAY = date(2026, 12, 14)


def test_pulse_routes_load_fred_cards_through_macro_history_cache():
    app = Flask(__name__)
    mr.register_routes(app)
    client = app.test_client()
    points = [(date(2026, 11, 1), 2.0), (date(2026, 12, 1), 3.0)]

    with patch.object(mr.fred_provider, "active_key", return_value="pulse-test"), \
         patch.object(mr.macro_history, "_cache", {}), \
         patch.object(mr.macro_history, "_download", return_value=points), \
         patch.object(mr, "load_copper_gold", return_value=(None, [])):
        recession = client.get("/api/macro/recession-signals")
        credit = client.get("/api/macro/credit-stress")

    assert recession.status_code == credit.status_code == 200
    assert len(recession.json["cards"]) == 2
    assert len(credit.json["cards"]) == 3
    assert recession.json["errors"] == credit.json["errors"] == []


def _pts(values, start=(2023, 1)):
    y, m = start
    out = []
    for v in values:
        out.append((date(y, m, 1), v))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def test_curve_state_inverted_reports_when_the_run_began():
    pts = _pts([0.8, 0.4, -0.1, -0.3, -0.5])  # Jan..May 2023
    state, since = mr.curve_state(pts, date(2023, 5, 20))
    assert state == "inverted"
    assert since == date(2023, 3, 1)


def test_curve_state_uninverted_within_18_months_then_flat_or_normal():
    pts = _pts([-0.5] * 31 + [0.2] * 16)  # inverted Jan 2023 - Jul 2025, positive from Aug 2025
    state, since = mr.curve_state(pts, TODAY)
    assert state == "uninverted" and since == date(2025, 8, 1)

    # More than 18 months after turning positive the inversion no longer counts.
    state, _ = mr.curve_state(pts, date(2027, 6, 1))
    assert state == "flat"
    assert mr.curve_state(_pts([1.2, 1.3]), TODAY) == ("normal", None)
    assert mr.curve_state(_pts([0.6, 0.3]), TODAY) == ("flat", None)


def test_build_curve_card_writes_the_now_sentence_and_average_gaps():
    series = dict(points=[[d.isoformat(), v] for d, v in _pts([-0.5] * 31 + [0.3] * 16)] + [["2026-12-11", 0.47]],
                  latest=0.47, latest_date="2026-12-11", averages={"10": 0.38, "20": 1.25, "50": None})
    meta = mr.CURVES[0]
    card = mr.build_curve_card(meta, series, TODAY)
    assert card["state"] == "uninverted"
    assert card["badge"] == {"text": "Un-inverted 16 mo ago", "tone": "amber"}
    assert card["now"].startswith("The 10-year yield is 0.47 points above the 3-month yield. It turned positive again in Aug 2025")
    assert card["vs"] == {"10": 0.09, "20": -0.78, "50": None}
    assert card["since"] == 2023


def test_copper_gold_ratio_uses_world_bank_then_futures_then_live():
    wb = {
        "Copper": [(date(2026, 9, 1), 2204.62 * 5.0), (date(2026, 10, 1), 2204.62 * 5.0)],  # $5.00/lb
        "Gold": [(date(2026, 9, 1), 4000.0), (date(2026, 10, 1), 4000.0)],
    }
    futures = {"HG=F": {(2026, 11): 4.8, (2026, 12): 9.9}, "GC=F": {(2026, 11): 4000.0, (2026, 12): 1.0}}
    quotes = {"HG=F": {"price": 4.4}, "GC=F": {"price": 4000.0}}
    points, live = mr.copper_gold_points(wb, futures, quotes, TODAY)
    assert live is True
    assert [(d.isoformat(), round(v, 3)) for d, v in points] == [
        ("2026-09-01", 1.25), ("2026-10-01", 1.25), ("2026-11-01", 1.2), ("2026-12-14", 1.1)]


def test_copper_gold_card_reads_its_gap_to_the_10_year_average():
    points = [(date(2016 + i // 12, i % 12 + 1, 1), 2.0) for i in range(131)] + [(TODAY, 1.5)]
    card = mr.build_copper_gold_card(points, True, TODAY)
    assert card["badge"] == {"text": "Well below average", "tone": "amber"}
    assert card["arrow"] == "↘"
    assert "25% below its 10-year average" in card["now"]
    assert card["since"] == 2016


def _series(values, latest):
    pts = [[d.isoformat(), v] for d, v in _pts(values, start=(2026, 1))]
    return dict(points=pts + [["2026-12-11", latest]], latest=latest, latest_date="2026-12-11",
                averages={"10": 4.0, "20": None, "50": None})


def test_credit_cards_badge_and_sentence_follow_the_level_thresholds():
    hy, stl, nfci = mr.CREDIT
    card = mr.build_level_card(hy, _series([2.7] * 9 + [2.76, 3.2], 3.80))
    assert card["badge"] == {"text": "Normal", "tone": "green"}
    assert card["now"] == "Junk bonds pay 3.80 points more than Treasuries, up from 2.70 3 months ago. That is a normal level."
    assert card["arrow"] == "↗" and card["vs"]["10"] == -0.2

    assert mr.build_level_card(hy, _series([6.0] * 11, 7.5))["badge"]["text"] == "Crisis"
    assert mr.build_level_card(hy, _series([3.0] * 11, 3.0))["badge"]["text"] == "Complacent"

    card = mr.build_level_card(stl, _series([-0.45] * 11, -0.45))
    assert card["badge"]["text"] == "Normal"
    assert card["now"] == "The index is -0.45, about where it was 3 months ago (-0.45). Stress is about average."
    assert mr.build_level_card(nfci, _series([0.1] * 11, 0.2))["badge"] == {"text": "Tighter than average", "tone": "amber"}


def test_small_large_card_reads_6_month_lead_and_10_year_gap():
    import pandas as pd

    idx = pd.date_range("2014-01-01", "2026-12-01", freq="MS")
    spy = pd.Series(100.0, index=idx)
    iwm = pd.Series(50.0, index=idx)
    iwm.iloc[-1] = 37.5  # this month: small caps fall to 0.375 of SPY
    points = mr.small_large_points(pd.DataFrame({"IWM": iwm, "SPY": spy}), TODAY)
    assert points[-1] == (TODAY, 0.375) and points[-2] == (date(2026, 11, 1), 0.5)

    card = mr.build_small_large_card(points)
    assert card["now"].startswith("Small caps have trailed large caps by 25.0% over the last 6 months")
    assert "below its 10-year average (0.499)" in card["now"]
    assert card["badge"] == {"text": "Well below average", "tone": "amber"}
    assert card["arrow"] == "↘" and card["since"] == 2014
    assert card["vs"]["20"] is None
