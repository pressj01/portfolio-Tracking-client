import sqlite3
from datetime import date
from types import SimpleNamespace

import pytest
import requests

import alpha_vantage as av
import app as app_module
import fundamentals as fd
from config import get_connection

KEY = "PRIVATEKEY123456"
DAY = date(2026, 12, 20)
QUOTE = {"Global Quote": {"05. price": "1"}}
DAILY = {"Information": f"We have detected your API key as {KEY} and our standard API rate limit is 25 requests per day."}
ESTIMATES = {"symbol": "IBM", "estimates": [
    {"date": "2027-12-31", "horizon": "fiscal year", "eps_estimate_average": "13.2588",
     "eps_estimate_analyst_count": "25.0000", "revenue_estimate_average": "73257159400.00"},
    {"date": "2026-12-31", "horizon": "fiscal year", "eps_estimate_average": "12.4116",
     "eps_estimate_analyst_count": "20.0000", "revenue_estimate_average": None},
    {"date": "2025-12-31", "horizon": "fiscal year", "eps_estimate_average": "11.0"},
    {"date": "2026-12-31", "horizon": "fiscal quarter", "eps_estimate_average": "4.0"},
]}


def _clear():
    conn = get_connection()
    conn.execute("DELETE FROM settings WHERE key LIKE 'alpha_vantage_%'")
    conn.commit()
    conn.close()
    av.invalidate_config()


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    _clear()
    monkeypatch.setattr(av, "_MIN_GAP_SEC", 0)
    yield
    _clear()


@pytest.fixture
def web(monkeypatch):
    """Answers requests from ``web.reply`` and records what was asked."""
    state = SimpleNamespace(reply=QUOTE, calls=[])

    def get(url, params=None, timeout=None):
        state.calls.append(params)
        if isinstance(state.reply, Exception):
            raise state.reply
        return SimpleNamespace(status_code=200, json=lambda: state.reply)
    monkeypatch.setattr(av.requests, "get", get)
    return state


def _post(**body):
    return app_module.app.test_client().post("/api/alpha-vantage/provider", json=body)


def _rec(**over):
    return dict(dict(symbol="IBM", annual=[dict(year=2025, revenue=1.0, eps=10.0)], estimates=[], price=100,
                     is_fund=False, source="Yahoo", dividends=[]), **over)


def test_key_is_validated_saved_masked_and_removed(web):
    body = _post(alpha_vantage_api_key=KEY)
    assert body.status_code == 200 and body.get_json()["key_valid"] is True
    assert KEY not in body.get_data(as_text=True) and av.active_key() == KEY
    assert _post(clear_key=True).get_json()["key_configured"] is False and av.active_key() is None


def test_rejected_key_is_not_saved(web):
    web.reply = {"Error Message": "the parameter apikey is invalid or missing."}
    assert _post(alpha_vantage_api_key=KEY).status_code == 400 and av.active_key() is None
    assert _post(alpha_vantage_api_key="demo").status_code == 400


def test_testing_a_key_does_not_save_it(web):
    assert _post(alpha_vantage_api_key=KEY, test_only=True).get_json()["valid"] is True
    assert av.active_key() is None


def test_errors_never_contain_the_key(web):
    for reply in (requests.ConnectionError(f"https://x/query?apikey={KEY}"), {"Information": f"Unknown problem {KEY}"}):
        web.reply = reply
        text = _post(alpha_vantage_api_key=KEY).get_data(as_text=True)
        assert KEY not in text
    web.reply = DAILY     # a real key whose day is used up is still a real key
    body = _post(alpha_vantage_api_key=KEY)
    assert body.status_code == 200 and KEY not in body.get_data(as_text=True)


def test_parse_keeps_upcoming_fiscal_years_only():
    rows = av.parse_annual_estimates(ESTIMATES, after_year=2025)
    assert [r["year"] for r in rows] == [2026, 2027]
    assert rows[0] == dict(year=2026, eps=12.4116, revenue=None, analysts=20.0)
    assert [r["year"] for r in av.parse_annual_estimates(ESTIMATES, today=DAY)] == [2026, 2027]
    assert av.parse_annual_estimates({}) == []


def test_daily_allowance_is_counted_and_respected(web):
    _post(alpha_vantage_api_key=KEY)
    web.reply, web.calls[:] = ESTIMATES, []
    for _ in range(av.DAILY_LIMIT):
        av.annual_estimates("IBM", after_year=2025)
    with pytest.raises(av.AlphaVantageError) as stopped:
        av.annual_estimates("IBM", after_year=2025)
    assert stopped.value.reason == "daily_limit" and len(web.calls) == av.DAILY_LIMIT
    assert av.usage() == {"used": 25, "limit": 25, "remaining": 0, "limit_reached": False}


def test_provider_limit_message_stops_the_day(web):
    _post(alpha_vantage_api_key=KEY)
    web.reply, web.calls[:] = DAILY, []
    for _ in range(2):
        with pytest.raises(av.AlphaVantageError):
            av.annual_estimates("IBM")
    assert len(web.calls) == 1 and av.usage()["remaining"] == 0


def test_fills_only_missing_estimates_once_a_day(web, monkeypatch):
    _post(alpha_vantage_api_key=KEY)
    web.reply, web.calls[:] = ESTIMATES, []
    conn = sqlite3.connect(":memory:")
    yahoo = _rec(estimates=[dict(year=2026, eps=9.0, revenue=1.0, analysts=5)])
    monkeypatch.setattr(fd, "from_yahoo", lambda s: dict(yahoo))
    rec, _ = fd.load_record(conn, "IBM", today=DAY, tiingo=False)
    assert not web.calls and fd.compute_metrics(rec)["estimates_source"] == "Yahoo"

    yahoo = _rec()
    for _ in range(3):
        rec, note = fd.load_record(conn, "IBM", force=True, today=DAY, tiingo=False)
    assert len(web.calls) == 1 and note is None
    metrics = fd.compute_metrics(rec)
    assert metrics["estimates_source"] == "Alpha Vantage" and metrics["fwd_year"] == 2026 and metrics["eps_est"] == 12.41


def test_no_key_fund_or_foreign_symbol_makes_no_request(web, monkeypatch):
    conn = sqlite3.connect(":memory:")
    monkeypatch.setattr(fd, "from_yahoo", lambda s: _rec(symbol=s))
    assert fd.load_record(conn, "IBM", today=DAY, tiingo=False)[1] is None
    assert not web.calls
    _post(alpha_vantage_api_key=KEY)
    web.calls.clear()
    assert av.annual_estimates("RY.TO") == []
    monkeypatch.setattr(fd, "from_yahoo", lambda s: _rec(symbol=s, is_fund=True))
    fd.load_record(conn, "SPY", today=DAY, tiingo=False)
    assert not web.calls


def test_failure_keeps_the_stock_and_explains(web, monkeypatch):
    _post(alpha_vantage_api_key=KEY)
    web.reply = requests.Timeout(f"apikey={KEY}")
    monkeypatch.setattr(fd, "from_yahoo", lambda s: _rec(symbol=s))
    rec, note = fd.load_record(sqlite3.connect(":memory:"), "IBM", today=DAY, tiingo=False)
    assert rec["symbol"] == "IBM" and "Could not reach Alpha Vantage" in note and KEY not in note


def test_paid_plan_is_not_held_to_the_free_allowance(web):
    body = _post(alpha_vantage_api_key=KEY, paid_plan=True).get_json()
    assert body["paid_plan"] is True and body["usage"]["limit"] is None
    web.reply, web.calls[:] = ESTIMATES, []
    for _ in range(av.DAILY_LIMIT + 5):
        av.annual_estimates("IBM", after_year=2025)
    assert len(web.calls) == av.DAILY_LIMIT + 5

    body = _post(paid_plan=False).get_json()     # no key typed: keeps the saved one
    assert body["key_valid"] is True and body["usage"]["remaining"] == 0


def test_choosing_a_paid_plan_lifts_todays_stop(web):
    _post(alpha_vantage_api_key=KEY)
    web.reply = DAILY
    with pytest.raises(av.AlphaVantageError):
        av.annual_estimates("IBM")
    assert av.usage()["remaining"] == 0
    assert _post(paid_plan=True).get_json()["usage"]["remaining"] is None
