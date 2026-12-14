from datetime import date
from unittest.mock import Mock

import pytest
import requests

import app
import macro_verdicts
from routes import fear_greed as fg


@pytest.fixture
def feed():
    return {
        "fear_and_greed": {
            "score": 24.45, "rating": "extreme fear", "timestamp": "2026-12-11T23:59:50+00:00",
            "previous_close": 24.1, "previous_1_week": 33.65,
            "previous_1_month": 35.94, "previous_1_year": 43.74,
        },
        "fear_and_greed_historical": {"data": [
            {"x": 1797033590000, "y": 24.45},
            {"x": 1796860800000, "y": 24.1},
            {"x": 1796947200000, "y": 24.2},
        ]},
        "market_momentum_sp500": {
            "timestamp": 1797025192000, "score": 2.4, "rating": "extreme fear",
            "data": [{"x": 1796947200000, "y": 7066.17, "rating": "extreme greed"}],
        },
        "market_momentum_sp125": {"data": [{"x": 1796947200000, "y": 7560.12}]},
        "stock_price_strength": {"data": [{"x": 1796947200000, "y": -7.14}]},
        "market_volatility_vix": {"data": [{"x": 1796947200000, "y": 23.25}]},
        "market_volatility_vix_50": {"data": [{"x": 1796947200000, "y": 20.40}]},
    }


def test_report_preserves_units_and_latest_value_per_day(feed):
    report = fg.build_report(feed)
    assert report["score"] == 24.45 and report["rating"] == "Extreme Fear"
    assert report["updated_at"] == "2026-12-11T18:59:50-05:00"
    assert report["comparisons"]["previous_1_year"] == {"score": 43.74, "rating": "Fear"}
    assert report["history"] == {"dates": ["2026-12-10", "2026-12-11"], "values": [24.1, 24.45]}
    indicators = report["indicators"]
    assert len(indicators) == 7
    m = indicators["momentum"]
    assert m["reading"]["rating"] == "Extreme Fear"
    assert m["history"]["values"] == [7066.17] and m["average"]["values"] == [7560.12]
    assert m["updated_at"] == "2026-12-11T16:39:52-05:00"
    assert indicators["volatility"]["average"]["values"] == [20.40]
    assert indicators["strength"]["history"]["values"] == [-7.14]
    assert indicators["options"]["history"]["dates"] == []


def test_bad_points_and_missing_comparisons_are_not_zeroes(feed):
    feed["fear_and_greed"].update(score=0, previous_close=None, previous_1_week=0,
                                 previous_1_month=50, previous_1_year=100)
    feed["fear_and_greed_historical"]["data"].extend([
        None, {}, {"x": "bad", "y": 1}, {"x": 1797033591000, "y": float("nan")},
        {"x": 1797033591000, "y": -4}, {"x": 1797033591000, "y": True},
    ])
    report = fg.build_report(feed)
    assert report["history"]["values"] == [24.1, 24.45]
    c = report["comparisons"]
    assert c["previous_close"] is None and c["previous_1_week"]["score"] == 0
    assert c["previous_1_month"]["rating"] == "Neutral"
    assert c["previous_1_year"]["rating"] == "Extreme Greed"


@pytest.mark.parametrize("bad", [{"score": None}, {"score": 101}, {"timestamp": "invalid"}])
def test_bad_headline_rejected(feed, bad):
    feed["fear_and_greed"].update(bad)
    with pytest.raises(ValueError):
        fg.build_report(feed)


def test_route_refresh_and_outage(monkeypatch, feed):
    monkeypatch.setattr(fg, "_cache", {"data": None, "expires": 0})
    monkeypatch.setattr(app, "_macro_verdict_session", lambda: (date(2026, 12, 11), True))
    record = Mock()
    monkeypatch.setattr(macro_verdicts, "record", record)
    fetch = Mock(side_effect=[requests.Timeout(), fg.build_report(feed), requests.Timeout()])
    monkeypatch.setattr(fg, "_fetch_report", fetch)
    client = app.app.test_client()
    path = "/api/macro/fear-greed"
    assert client.post(path).status_code == 502
    assert client.post(path).get_json()["score"] == 24.45
    assert client.post(path).get_json()["rating"] == "Extreme Fear"
    assert fetch.call_count == 2
    assert record.call_args.args[1:3] == ("fear-greed", {
        "verdict": "Extreme Fear", "tone": "neg", "detail": "CNN Fear & Greed Index · 24/100", "since": None})
    stale = client.post(path, json={"force": True}).get_json()
    assert stale["stale"] and stale["score"] == 24.45
    assert fetch.call_count == 3 and record.call_count == 2


def test_previous_session_and_intraday_prints_cannot_be_logged_as_close(monkeypatch, feed):
    record = Mock()
    monkeypatch.setattr(macro_verdicts, "record", record)
    monkeypatch.setattr(app, "_macro_verdict_session", lambda: (date(2026, 12, 11), True))
    for timestamp in ("2026-12-10T23:59:50Z", "2026-12-11T20:59:59Z"):
        feed["fear_and_greed"]["timestamp"] = timestamp
        app._log_macro_verdict("fear-greed", fg.build_report(feed))
    record.assert_not_called()
