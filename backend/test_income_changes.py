from datetime import date
import sqlite3

import pytest

import app as app_module
import database
from income_changes import analyze_ticker


D = date.fromisoformat
START = D("2025-01-31")
END = D("2025-04-30")
TODAY = D("2025-06-30")
URL = "/api/portfolio-distributions/income-changes"


def history(amounts=(1, 1, 1.2, 1, 1.1, 1.1)):
    return {
        "prices": [{"date": "2024-12-31", "close": 10}, {"date": str(TODAY), "close": 10}],
        "distributions": [{"date": f"2025-{i:02d}-10", "amount": amount}
                          for i, amount in enumerate(amounts, 1)],
        "corporate_actions_resolved": True, "distributions_complete": True,
    }


def trade(day, signed, **flags):
    return {"day": D(day), "signed": signed, "shares": abs(signed), **flags}


def analyze(accounts, market=None, start=START, end=END):
    return analyze_ticker("ABC", accounts, history() if market is None else market, start, end, TODAY)


def test_attributes_each_change_once_on_the_shares_then_held():
    row = analyze([{"quantity": 111, "trades": [
        trade("2025-01-31", 100), trade("2025-02-15", 10),
        trade("2025-02-28", 2, drip=True), trade("2025-03-10", 5),
        trade("2025-03-15", -4), trade("2025-04-30", -1, adjustment=True),
        trade("2025-05-01", -1),
    ]}])
    assert (row["start_shares"], row["end_shares"]) == (100, 112)
    assert not row["inferred"]
    assert row["impacts"] == pytest.approx({
        "buys": 16, "drip": 2, "raises": 22.4, "cuts": -22.6,
        "sales": -4.8, "adjustments": -1,
    })
    assert [event["kind"] for event in row["events"] if event["date"] == "2025-03-10"] == ["raises", "buys"]
    assert row["net"] == pytest.approx(12)
    assert row["start_income"] + sum(row["impacts"].values()) == pytest.approx(row["end_income"])


def test_purchase_before_first_payout_is_kept_for_share_balances():
    row = analyze([{"quantity": 11, "trades": [trade("2025-01-05", 10), trade("2025-02-12", 1, drip=True)]}],
                  start=D("2024-12-31"))
    assert row["events"][0]["shares"] == 10 and row["events"][0]["impact"] == 0
    assert row["end_shares"] == 11


def test_round_trip_and_later_payout_do_not_invent_income_after_sale():
    row = analyze([{"quantity": 0, "trades": [trade("2025-02-01", 10), trade("2025-03-15", -10)]}])
    assert row["start_income"] == row["end_income"] == 0
    assert row["impacts"] == pytest.approx({"buys": 10, "raises": 2, "sales": -12})


def test_split_adjusts_as_traded_and_already_restated_accounts_independently():
    market = history()
    market["splits"] = [{"date": "2025-03-01", "ratio": 2}]
    row = analyze([
        {"quantity": 20, "trades": [trade("2025-02-01", 10)]},
        {"quantity": 20, "trades": [trade("2025-02-01", 20, drip=True)]},
    ], market)
    assert row["start_shares"] == 0 and row["end_shares"] == 40
    assert row["impacts"] == pytest.approx({"buys": 20, "drip": 20, "raises": 8, "cuts": -8})


def test_opening_shares_use_saved_purchase_date_and_explain_estimate():
    row = analyze([{"quantity": 30, "purchase_date": "2025-03-14", "trades": [trade("2025-04-01", 5)]}])
    assert row["inferred"] and row["start_shares"] == 0
    assert row["events"][0]["estimated"] and row["events"][0]["shares"] == 25
    assert row["impacts"] == pytest.approx({"buys": 36, "cuts": -6})
    assert analyze([{"quantity": 10, "purchase_date": "2025-05-01"}]) is None
    assert analyze([{"quantity": 10}])["start_shares"] == 10


def test_unavailable_history_is_not_zero_and_negative_shares_are_not_netted():
    assert analyze([{"quantity": 100}], {})["status"] == "unavailable"
    assert analyze([{"quantity": 100}], history(()))["status"] == "no_payouts"
    assert analyze([{"quantity": 100}], history((1,)))["status"] == "unavailable"
    row = analyze([{"quantity": 10, "trades": [trade("2025-02-01", 20)]}, {"quantity": 100}])
    assert row["status"] == "unavailable" and "negative" in row["message"]


def test_ignore_specials_and_use_each_historical_frequency_without_a_close():
    market = history()
    market["distributions"].insert(2, {"date": "2025-02-20", "amount": 8})
    row = analyze([{"quantity": 100}], market)
    assert row["impacts"] == pytest.approx({"raises": 20, "cuts": -20})
    market["distributions"] = [{"date": day, "amount": 1} for day in (
        "2025-01-03", "2025-02-03", "2025-03-03", "2025-04-03", "2025-04-10", "2025-04-17", "2025-04-24")]
    row = analyze([{"quantity": 12}], market)
    assert row["start_income"] == 12 and row["end_income"] == 52
    assert row["impacts"] == pytest.approx({"raises": 40})


@pytest.fixture
def client(tmp_path, monkeypatch):
    def connect():
        conn = sqlite3.connect(tmp_path / "income.db")
        conn.row_factory = sqlite3.Row
        return conn

    conn = connect()
    database.ensure_tables_exist(conn)
    conn.execute("UPDATE profiles SET owner_active=1 WHERE id=1")
    conn.executemany("INSERT INTO profiles (id, name, include_in_owner) VALUES (?, ?, ?)",
                     [(2, "Taxable", 1), (3, "IRA", 1), (4, "Other", 0)])
    conn.executemany("INSERT INTO all_account_info (profile_id, ticker, quantity) VALUES (?, ?, ?)",
                     [(1, "ABC", 120), (2, "ABC", 100), (3, "ABC", 20), (4, "OTHER", 50), (2, "MISS", 10)])
    conn.executemany("""INSERT INTO transactions (profile_id, ticker, transaction_type, transaction_date, shares, notes)
                        VALUES (2, ?, ?, ?, ?, ?)""", [
        ("ABC", "BUY", "2025-02-01", 10, "[DRIP] Reinvest"),
        ("ABC", "BUY", "2025-02-03", 5, "[Adjustment] Reinvest correction"),
        ("EXIT", "SELL", "2025-02-15", 5, ""), ("LATER", "SELL", "2025-05-15", 6, ""),
        ("OLD", "SELL", "2024-12-01", 8, ""),
    ])
    conn.execute("INSERT INTO builder_portfolios (id, profile_id, name) VALUES (7, 2, 'Test model')")
    conn.execute("INSERT INTO builder_holdings (portfolio_id, ticker, dollar_amount) VALUES (7, 'ABC', 500)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(app_module, "get_connection", connect)
    monkeypatch.setattr(app_module.app, "_db_initialized", True, raising=False)
    monkeypatch.setattr(app_module, "_nav_screen_market_history", lambda t, start, end: None if t == "MISS" else history())
    return app_module.app.test_client()


def test_api_owner_closed_positions_drip_and_coverage(client):
    response = client.get(f"{URL}?profile_id=1&start={START}&end={END}")
    assert response.status_code == 200
    rows = {row["ticker"]: row for row in response.get_json()["rows"]}
    assert rows.keys() == {"ABC", "EXIT", "LATER", "MISS"}
    assert rows["ABC"]["end_shares"] == 120
    assert rows["ABC"]["impacts"]["drip"] == 10
    assert rows["ABC"]["impacts"]["adjustments"] == 5
    assert rows["EXIT"]["impacts"] == {"sales": -5}
    assert rows["LATER"]["end_shares"] == 6
    assert rows["MISS"]["status"] == "unavailable"
    single = client.get(f"{URL}?profile_id=3&start={START}&end={END}").get_json()["rows"]
    assert len(single) == 1 and single[0]["end_shares"] == 20


def test_model_ignores_real_trades_and_keeps_shares_fixed(client):
    rows = client.get(f"{URL}?profile_id=2&builder_id=7&start={START}&end={END}").get_json()["rows"]
    assert len(rows) == 1 and not rows[0]["inferred"]
    assert rows[0]["start_shares"] == rows[0]["end_shares"] == 50
    assert rows[0]["impacts"] == pytest.approx({"raises": 10, "cuts": -10})


def test_aggregate_uses_only_its_own_members(client):
    aggregate = client.post("/api/aggregates", json={"name": "Combined", "member_ids": [3, 4]})
    response = client.get(URL, query_string={"aggregate_id": aggregate.get_json()["id"], "start": START, "end": END})
    assert {r["ticker"]: r["start_shares"] for r in response.get_json()["rows"]} == {"ABC": 20, "OTHER": 50}


def test_bad_dates_and_missing_model(client):
    for params in ("", "start=abc", f"start={END}&end={START}", f"start={END}&end={END}", f"start={END}&end=2999-01-01"):
        assert client.get(f"{URL}?{params}").status_code == 400
    assert client.get(f"{URL}?start={START}&end={END}&builder_id=999").status_code == 404
