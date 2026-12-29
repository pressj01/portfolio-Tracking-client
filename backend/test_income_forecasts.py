"""Calendar capture, source-account boundaries and evidence for scoring."""

import sqlite3
from datetime import date, timedelta

import pytest

import app
import database
import income_forecasts as forecasts
from routes import dividend_calendar, profiles


@pytest.fixture
def conn(tmp_path, monkeypatch):
    def connect():
        db = sqlite3.connect(tmp_path / "forecasts.db")
        db.row_factory = sqlite3.Row
        return db

    monkeypatch.setattr(app, "get_connection", connect)
    db = connect()
    database.ensure_tables_exist(db)
    db.executemany("INSERT INTO profiles (id, name) VALUES (?, ?)", [(2, "Main"), (3, "Other")])
    db.commit()
    yield db
    db.close()


def payment(day, amount, ticker="TEST"):
    return dict(ticker=ticker, calendar_pay_date=day, payment_income=amount)


def holding(ticker, annual):
    return dict(ticker=ticker, annual_income=annual)


def report(db, ids, day="2027-02-01"):
    return forecasts.report(db, ids, date.fromisoformat(day), app._distribution_coverage_contains_window)["months"]


def test_freeze_future_only_and_keep_partial_separate(conn):
    forecasts.capture(conn, [2], date(2026, 12, 16), [
        payment("2026-12-16", 99), payment("2026-12-18", 70),
        payment("2027-01-03", 84.25), payment("2027-02-03", 100),
    ])
    forecasts.capture(conn, [2], date(2026, 12, 21), [payment("2027-01-03", 200)])
    conn.executemany("""INSERT INTO dividend_payments
        (ticker, profile_id, payment_date, amount, source) VALUES (?,?,?,?,?)""", [
        ("TEST", 2, "2026-12-16", 99, "manual"), ("TEST", 2, "2026-12-18", 66, "manual"),
        ("TEST", 2, "2027-01-03", 84, "refresh_estimate"), ("TEST", 2, "2027-01-04", 82, "Schwab"),
        ("NEW", 2, "2027-01-05", 9, "manual"), ("TEST", 3, "2027-01-04", 80, "manual"),
    ])
    conn.execute("""INSERT INTO transactions (ticker, profile_id, transaction_date, shares)
                    VALUES ('TEST', 2, '2026-12-30', 10)""")
    conn.execute("""INSERT INTO account_activity_coverage (profile_id, start_date, end_date)
                    VALUES (2, '2026-12-17', '2027-01-31')""")
    jan, dec = report(conn, [2])
    assert jan["status"] == dec["status"] == "complete"
    assert dec["partial"] and dec["start"] == "2026-12-17" and not jan["partial"]
    assert dec["rows"][0]["received"] == [["2026-12-18", 6600]]
    assert jan["rows"][0]["expected"] == [["2027-01-03", 8425]]
    assert jan["rows"][0]["received"] == [["2027-01-04", 8200]]
    assert jan["rows"][0]["trades"] == [["2026-12-30", "BUY", 10]]
    assert jan["rows"][1]["expected"] == []
    other, = report(conn, [3])
    assert other["status"] == "untracked" and other["rows"][0]["received"] == [["2027-01-04", 8000]]
    assert report(conn, [2], "2026-12-28")[0]["status"] == "upcoming"
    assert report(conn, [2], "2027-01-03")[0]["status"] == "open"
    assert report(conn, [2], "2027-01-03")[0]["rows"][0]["received"] == []


def test_gap_in_one_account_keeps_month_unscored(conn):
    forecasts.capture(conn, [3, 2], date(2026, 12, 31), [payment("2027-01-04", 25)])
    conn.executemany("""INSERT INTO account_activity_coverage (profile_id, start_date, end_date)
                        VALUES (?, ?, ?)""", [
        (2, "2027-01-01", "2027-01-31"), (3, "2027-01-01", "2027-01-14"),
        (3, "2027-01-16", "2027-01-31"),
    ])
    month, = report(conn, [2, 3])
    assert month["status"] == "incomplete" and month["gaps"] == ["Other"]
    conn.execute("""INSERT INTO dividend_payments
                    (ticker, profile_id, payment_date, amount, coverage_start_date, coverage_end_date)
                    VALUES ('TEST', 3, '2027-01-15', 25, '2027-01-15', '2027-01-15')""")
    assert report(conn, [2, 3])[0]["status"] == "complete"
    assert report(conn, [2]) == []


def test_months_before_tracking_show_only_confirmed_receipts(conn):
    conn.executemany("""INSERT INTO dividend_payments
        (ticker, profile_id, payment_date, amount, source) VALUES (?,?,?,?,?)""", [
        ("AAA", 2, "2023-01-03", 18.02, "manual"),
        ("AAA", 2, "2023-01-10", 22, "projection"),
        ("AAA", 2, "2026-11-11", 28, "Schwab"),
        ("CCC", 2, "2026-04-06", 42, "refresh_estimate"),
        ("BBB", 3, "2026-11-11", 34, "Schwab"),
    ])
    for tracked in (False, True):
        if tracked:
            forecasts.capture(conn, [2], date(2026, 12, 16), [payment("2026-12-21", 60)])
        months = [m for m in report(conn, [2]) if m["status"] == "untracked"]
        assert [m["month"] for m in months] == ["2026-11", "2023-01"]
        assert months[0]["rows"][0]["received"] == [["2026-11-11", 2800]]
        assert months[1]["rows"][0]["received"] == [["2023-01-03", 1802]]
        assert all(m["captured"] is None and m["rows"][0]["expected"] == [] for m in months)


def test_dashboard_and_tab_share_the_original_projection(conn, monkeypatch):
    today = date.today()
    target = forecasts._end(today) + timedelta(days=1)
    monkeypatch.setattr(app, "get_profile_filter", lambda: (False, [2]))
    monkeypatch.setattr(app, "_dividend_calendar_holdings_for_view", lambda *_: [{"ticker": "TEST"}])
    monkeypatch.setattr(app, "_recorded_month_cash_outside_holdings", lambda *_: {})
    monkeypatch.setattr(app, "_build_cal_events", lambda *_: [])
    amount = 45

    def project(holdings, events, month):
        return [payment(target.isoformat(), amount)] if month == target.strftime("%Y-%m") else []

    monkeypatch.setattr(dividend_calendar, "_project_dividend_payments_for_month", project)
    with app.app.test_request_context():
        assert dividend_calendar.div_calendar_forward_income().get_json()["annual_income"] == 45
        amount = 50
        month, = dividend_calendar.forecast_accuracy().get_json()["months"]
        assert month["rows"][0]["expected"][0][1] == 4500
        monkeypatch.setattr(app, "get_profile_filter", lambda: (False, [3]))
        assert dividend_calendar.forecast_accuracy().get_json()["months"][0]["rows"][0]["expected"][0][1] == 5000


def test_reliability_reads_saved_forecasts_without_capture(conn, monkeypatch):
    forecasts.capture(conn, [2], date(2020, 1, 2), [payment("2020-02-03", 75)])
    conn.commit()
    monkeypatch.setattr(app, "get_profile_filter", lambda: (False, [2]))
    monkeypatch.setattr(forecasts, "missing_months", lambda *_: pytest.fail("unexpected capture check"))
    with app.app.test_request_context("/?saved_only=1"):
        result = dividend_calendar.forecast_accuracy().get_json()
    assert result["months"][0]["rows"][0]["expected"][0][1] == 7500


def test_delete_profile_removes_only_its_forecasts(conn):
    for ids in ([2], [2, 3], [12]):
        forecasts.capture(conn, ids, date(2026, 12, 31), [payment("2027-01-05", 24)])
    profiles._delete_profile_records(conn, 2)
    assert [r[0] for r in conn.execute("SELECT account_ids FROM income_forecasts")] == ["12"]


def test_trailing_rate_is_saved_beside_the_calendar_and_kept(conn):
    forecasts.capture(conn, [2], date(2026, 12, 16), [payment("2027-01-03", 84.25)],
                      [holding("TEST", 1200), holding("QUAD", 360)])
    forecasts.capture(conn, [2], date(2026, 12, 21), [payment("2027-01-03", 200)],
                      [holding("TEST", 600)])
    month, = [m for m in forecasts.report(conn, [2], date(2026, 12, 28),
                                          app._distribution_coverage_contains_window)["months"]
              if m["month"] == "2027-01"]
    assert month["captured"] == "2026-12-16"
    assert month["trailing_captured"] == "2026-12-16"
    by_ticker = {row["ticker"]: row for row in month["rows"]}
    assert by_ticker["TEST"]["expected"] == [["2027-01-03", 8425]]
    assert by_ticker["TEST"]["trailing"] == 10000
    assert by_ticker["QUAD"]["trailing"] == 3000
    assert by_ticker["QUAD"]["expected"] == []


def test_existing_calendar_month_receives_trailing_rate_until_month_end(conn):
    forecasts.capture(conn, [2], date(2026, 12, 16), [payment("2027-01-03", 84.25)])
    assert forecasts.missing_trailing(conn, [2], date(2026, 12, 28)) == {"2027-01"}
    forecasts.capture(conn, [2], date(2026, 12, 28), [], [holding("TEST", 960)])
    forecasts.capture(conn, [2], date(2026, 12, 30), [], [holding("TEST", 120)])
    month, = [m for m in forecasts.report(conn, [2], date(2026, 12, 28),
                                          app._distribution_coverage_contains_window)["months"]
              if m["month"] == "2027-01"]
    assert month["trailing_captured"] == "2026-12-28"
    assert month["rows"][0]["trailing"] == 8000
    assert forecasts.missing_trailing(conn, [2], date(2027, 2, 1)) == set()


def test_history_stays_readable_if_new_calendar_fails(conn, monkeypatch):
    forecasts.capture(conn, [2], date(2020, 1, 2), [payment("2020-02-03", 75)])
    conn.commit()
    monkeypatch.setattr(app, "get_profile_filter", lambda: (False, [2]))
    monkeypatch.setattr(app, "_dividend_calendar_holdings_for_view", lambda *_: [{"ticker": "TEST"}])

    def offline(*args):
        raise RuntimeError("offline")

    monkeypatch.setattr(app, "_build_cal_events", offline)
    with app.app.test_request_context():
        result = dividend_calendar.forecast_accuracy().get_json()
    assert result["warning"]
    assert result["months"][0]["month"] == "2020-02"


def _paid(db, pid, months, amount=30, ticker="TEST"):
    db.executemany("INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?,?,?,?,?)",
                   [(ticker, pid, m + "-10", amount, "broker") for m in months])


def test_finds_silent_stretches_and_reinvestments_without_dividends(conn):
    _paid(conn, 2, ["2024-01", "2024-02", "2024-03", "2024-07"])
    _paid(conn, 3, ["2024-01", "2024-04", "2024-07"])  # quarterly: quiet months are normal
    conn.execute("""INSERT INTO transactions (ticker, profile_id, transaction_date, transaction_type, shares, price_per_share, notes)
                    VALUES ('DRIP', 3, '2024-09-12', 'BUY', 2, 25, '[DRIP] Reinvest Shares')""")
    gaps = forecasts.income_gaps(conn, [2, 3], date(2025, 1, 5))
    assert {m: g for m, g in gaps.items() if g} == {
        "2024-04": {2: "silent"}, "2024-05": {2: "silent"}, "2024-06": {2: "silent"}, "2024-09": {3: "reinvested"},
    }
    _paid(conn, 3, ["2024-09"], amount=50, ticker="DRIP")
    assert 3 not in forecasts.income_gaps(conn, [2, 3], date(2025, 1, 5)).get("2024-09", {})


def test_marked_gap_makes_receipt_months_incomplete_until_removed(conn, monkeypatch):
    _paid(conn, 2, ["2024-01", "2024-02", "2024-03"])
    conn.commit()
    monkeypatch.setattr(app, "get_profile_filter", lambda: (False, [2]))
    with app.app.test_request_context(json={"profile_id": 3, "start_month": "2024-02"}, method="POST"):
        assert dividend_calendar.income_record_gaps()[1] == 400
    with app.app.test_request_context(json={"profile_id": 2, "start_month": "2024-03", "end_month": "2024-02"}, method="POST"):
        assert dividend_calendar.income_record_gaps()[1] == 400
    with app.app.test_request_context(json={"profile_id": 2, "start_month": "2024-02", "note": "old broker"}, method="POST"):
        body = dividend_calendar.income_record_gaps().get_json()
    gap, = body["marked"]
    assert (gap["account"], gap["start_month"], gap["end_month"], gap["note"]) == ("Main", "2024-02", "2024-02", "old broker")
    status = {m["month"]: m["status"] for m in report(conn, [2])}
    assert status == {"2024-03": "untracked", "2024-02": "incomplete", "2024-01": "untracked"}
    assert [g["reason"] for m in report(conn, [2]) for g in m["income_gaps"]] == ["marked as missing"]
    monkeypatch.setattr(app, "get_profile_filter", lambda: (False, [3]))
    with app.app.test_request_context(method="DELETE"):
        assert dividend_calendar.delete_income_record_gap(gap["id"])[1] == 404
    monkeypatch.setattr(app, "get_profile_filter", lambda: (False, [2]))
    with app.app.test_request_context(method="DELETE"):
        assert dividend_calendar.delete_income_record_gap(gap["id"])[1] == 200
    assert all(m["status"] == "untracked" for m in report(conn, [2]))
