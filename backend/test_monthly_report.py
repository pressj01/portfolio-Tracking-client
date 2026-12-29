from datetime import date
import sqlite3

import app
import database
import income_forecasts
import monthly_report as report


def test_scoped_report_preserves_partial_forecast_and_all_receipts(tmp_path, monkeypatch):
    def connect():
        db = sqlite3.connect(tmp_path / "report.db")
        db.row_factory = sqlite3.Row
        return db

    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    db = connect()
    database.ensure_tables_exist(db)
    db.executemany("INSERT INTO profiles(id,name) VALUES(?,?)", [(2, "Main"), (3, "Other")])
    db.executemany("""INSERT INTO dividend_payments(profile_id,ticker,payment_date,amount,source)
                      VALUES (?,?,?,?,?)""", [(2, "ABC", "2025-01-03", 20, "manual"),
                        (2, "ABC", "2025-01-22", 15, "manual"), (2, "XYZ", "2025-01-19", 90, "estimate"),
                        (3, "XYZ", "2025-01-03", 70, "manual")])
    income_forecasts.capture(db, [2], date(2025, 1, 10), [
        {"ticker": "ABC", "payment_income": 17, "calendar_pay_date": "2025-01-22"},
        {"ticker": "XYZ", "payment_income": 3, "calendar_pay_date": "2025-01-19"}])
    db.commit()
    db.close()
    client = app.app.test_client()
    response = client.get("/api/monthly-report?month=2025-01&profile_id=2")
    assert response.status_code == 200
    data = response.get_json()
    assert data["previous"]["month"] == "2024-12"
    current = data["current"]
    assert current["income"]["received"] == 35
    assert current["income"]["expected"] == 20
    assert current["income"]["missing"] == ["XYZ"]
    assert current["income"]["comparable"] == 15
    assert current["income"]["forecast_start"] == "2025-01-11"
    assert current["performance"]["gain"] is None
    assert client.get("/api/monthly-report?month=2099-12&profile_id=2").status_code == 400


def test_cash_flows_do_not_count_as_performance():
    rows = [{"date": "2024-12-31", "value": 100, "total_return_value": 200},
            {"date": "2025-01-02", "value": 210, "total_return_value": 210},
            {"date": "2025-01-31", "value": 189, "total_return_value": 189}]
    period = date(2025, 1, 1), date(2025, 1, 31)
    result = report.performance(rows, *period, [])
    assert result["gain"] == -11
    assert result["return_pct"] == -1
    assert result["drawdown"] == -10
    assert report.performance(rows[1:], *period, [])["return_pct"] is None
    assert report.performance(rows, *period, ["gap"])["gain"] is None


def test_contribution_removes_purchases_and_reverses_later_sales():
    market = {"prices": [{"date": "2024-12-31", "close": 10}, {"date": "2025-01-31", "close": 14}]}
    accounts = [{"quantity": 0, "trades": [
        {"day": date(2024, 12, 20), "signed": 10, "price": 8},
        {"day": date(2025, 1, 9), "signed": 5, "price": 12},
        {"day": date(2025, 2, 1), "signed": -15, "price": 20}]}]
    assert report.price_contribution(accounts, market, date(2024, 12, 31), date(2025, 1, 31))["price_gain"] == 50


def test_contribution_prices_a_mid_month_buy_despite_share_dust():
    # Replay can leave a few leftover units after the opening trades are undone.
    # That dust must not be treated as shares held on the prior month's close.
    market = {"prices": [{"date": "2025-01-15", "close": 10}, {"date": "2025-01-31", "close": 12}]}
    accounts = [{"quantity": 10.000000000000014, "trades": [
        {"day": date(2025, 1, 15), "signed": 10, "price": 10}]}]
    result = report.price_contribution(accounts, market, date(2024, 12, 31), date(2025, 1, 31))
    assert result["price_gain"] == 20


def test_contribution_uses_the_latest_close_when_the_end_session_is_missing():
    market = {"prices": [{"date": "2025-01-02", "close": 10}, {"date": "2025-01-30", "close": 11}]}
    accounts = [{"quantity": 10, "trades": [
        {"day": date(2024, 12, 15), "signed": 10, "price": 9}]}]
    result = report.price_contribution(accounts, market, date(2025, 1, 2), date(2025, 1, 31))
    assert result["price_gain"] == 10


def test_month_in_progress_ends_at_the_latest_valuation():
    rows = [{"date": "2024-12-31", "value": 100, "total_return_value": 100},
            {"date": "2025-01-02", "value": 104, "total_return_value": 104},
            {"date": "2025-01-03", "value": 102, "total_return_value": 102}]
    period = date(2025, 1, 1), date(2025, 1, 8)
    # A finished month still needs its own last close.
    assert report.performance(rows, *period, [])["closing"] is None
    to_date = report.performance(rows, *period, [], to_date=True)
    assert (to_date["end"], to_date["closing"], to_date["gain"]) == ("2025-01-03", 102, 2)
    assert to_date["return_pct"] == 2
