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
