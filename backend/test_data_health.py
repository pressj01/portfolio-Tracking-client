from datetime import date, datetime

import data_health as dh

TODAY = date(2026, 12, 7)  # a Monday


def test_grey_when_not_loaded():
    r = dh.source_row("VIX", "VIX", loaded=False, today=TODAY)
    assert r["status"] == "grey" and "not loaded" in r["notes"]


def test_green_over_a_weekend_amber_when_stale():
    friday = dh.source_row("VIX", "VIX", loaded=True, data_through="2026-12-04", updated="2026-12-07", today=TODAY)
    assert friday["status"] == "green" and friday["updated_age"] == "today"
    old = dh.source_row("VIX", "VIX", loaded=True, data_through="2026-11-27", today=TODAY)
    assert old["status"] == "amber" and "10 days old" in old["notes"]


def test_weekly_sources_get_a_longer_allowance():
    r = dh.source_row("CFTC", "Breadth", loaded=True, data_through="2026-12-01", max_age_days=10, today=TODAY)
    assert r["status"] == "green"


def test_problem_makes_amber():
    r = dh.source_row("VIX", "VIX", loaded=True, data_through="2026-12-04", problem="SPX option chain missing", today=TODAY)
    assert r["status"] == "amber" and r["notes"].startswith("SPX option chain missing")


def test_unknown_dates_and_failed_initial_loads_are_not_current():
    assert dh.source_row("VIX", "VIX", loaded=True)["status"] == "amber"
    assert dh.source_row("VIX", "VIX", loaded=False, problem="Offline")["status"] == "amber"
    assert dh.headline([], [dict(name="Yahoo", status="amber")])["status"] == "amber"


def position(**overrides):
    return dict(dict(ticker="ABC", price=10, current_price=10, price_date="2026-12-04",
                     checked_at="2026-12-04T16:30:00-05:00", dividends_known=True), **overrides)


def test_prices_follow_market_sessions_and_require_a_post_close_check():
    def status(when, row):
        return dh.holdings_row("Account", [row], datetime.fromisoformat(when + "-05:00"), "Yahoo")["status"]

    assert status("2026-12-07T09:29", position()) == "green"
    assert status("2026-12-07T09:30", position()) == "amber"
    midday = position(checked_at="2026-12-04T12:00:00-05:00")
    assert status("2026-12-04T13:00", midday) == "green"
    assert status("2026-12-05T10:00", midday) == "amber"
    assert status("2026-12-05T10:00", position(current_price=11)) == "amber"


def test_price_coverage_and_dividend_problems_are_independent():
    rows = [position(), position(ticker="BBB", dividends_known=False),
            position(ticker="CCC", price=None), position(ticker="DDD", checked_at=None)]
    result = dh.holdings_row("Account", rows, datetime.fromisoformat("2026-12-05T10:00-05:00"), "Yahoo")
    assert result["status"] == "amber"
    for text in ("2 of 4", "Dividends unverified: BBB", "No new price: CCC", "Not checked yet: DDD"):
        assert text in result["notes"]


def test_record_row_behind_last_session_is_amber():
    assert dh.record_row("log", 5, "2026-11-28", "2026-12-04", expect_latest="2026-12-04")["status"] == "green"
    assert dh.record_row("log", 5, "2026-11-28", "2026-12-02", expect_latest="2026-12-04")["status"] == "amber"
    assert dh.record_row("log", 0, None, None)["status"] == "grey"


def test_headline_and_backup():
    rows = [dh.source_row("a", "x", loaded=True, data_through="2026-12-04", today=TODAY),
            dh.source_row("b", "x", loaded=False, today=TODAY)]
    assert dh.headline(rows, [])["status"] == "green"
    conns = [dict(name="Tiingo", status="amber", text="paused")]
    assert dh.headline(rows, conns)["status"] == "amber"
    assert dh.headline([rows[1]], [])["status"] == "grey"
    b = dh.backup_summary([("x.db", datetime(2026, 12, 1, 9, 0))], TODAY, folder="f")
    assert b["status"] == "green" and b["count"] == 1 and "6 days ago" in b["text"]
    assert dh.backup_summary([], TODAY)["status"] == "amber"
