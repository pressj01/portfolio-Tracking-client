from datetime import date, timedelta
import sqlite3

import pytest

import app
import database
from routes import payment_ledger, portfolio_summary


URL = "/api/action-center"
RULES = URL + "/rules"


def rule(metric="weight", threshold=8, **kwargs):
    return {"metric": metric, "threshold": threshold, "priority": "warning", "notify": True, **kwargs}


@pytest.fixture
def client(tmp_path, monkeypatch):
    def connect():
        conn = sqlite3.connect(tmp_path / "rules.db")
        conn.row_factory = sqlite3.Row
        return conn

    conn = connect()
    database.ensure_tables_exist(conn)
    conn.executemany("INSERT INTO profiles (id, name) VALUES (?, ?)", [(2, "A"), (3, "B")])
    conn.executemany("""INSERT INTO all_account_info
        (profile_id,ticker,quantity,current_value,approx_monthly_income) VALUES (?,?,10,?,?)""",
        [(2, "TEST", 800, 60), (2, "FUND", 200, 40), (3, "TEST", 1000, 50)])
    conn.commit()
    conn.close()
    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    monkeypatch.setattr(app, "_cef_row_map", lambda: {"FUND": {"premium_discount": -7}})
    monkeypatch.setattr(app, "_neos_fund_facts_batch", lambda symbols: {"TEST": {"assets": 80000000}})
    monkeypatch.setattr(app, "_build_cal_events", lambda *args: [])
    monkeypatch.setattr(app, "_nav_assessment_inputs", lambda *args: ({}, {}, 0))
    monkeypatch.setattr(portfolio_summary, "_cached_nav_assessment", lambda *args: {"verdict": {"strength": "strong"}})
    today = date.today()
    market = dict(prices=[{"date": str(today), "close": 5}], corporate_actions_resolved=True,
                  distributions_complete=True, distributions=[
                      {"date": str(today - timedelta(days=30)), "amount": 1},
                      {"date": str(today), "amount": 0.8}])
    monkeypatch.setattr(payment_ledger, "_distribution_full_market_history", lambda t: market if t == "TEST" else None)
    return app.app.test_client()


def test_all_metrics_and_notifications(client):
    for metric, limit in [("weight", 79), ("income_share", 59), ("monthly", 101), ("cut", 19),
                          ("assets", 90000000), ("discount", 6), ("nav", 1)]:
        assert client.post(RULES+"?profile_id=2", json=rule(metric, limit, notify=metric != "monthly")).status_code == 200
    data = client.get(URL+"?profile_id=2").get_json()
    assert len(data["rules"]) == 7
    assert all(r["status"] == "triggered" for r in data["rules"])
    assert len([i for i in data["items"] if i.get("rule_id")]) == 6
    assert client.get(URL+"?profile_id=3").get_json()["rules"] == []


def test_edit_snooze_pause_delete_and_scope(client):
    def read():
        return client.get(URL+"?profile_id=2").get_json()["rules"][0]
    assert client.post(RULES+"?profile_id=2", json=rule(threshold=80)).status_code == 200
    assert read()["status"] == "clear"
    path = f"{RULES}/{read()['id']}"
    assert client.delete(path+"?profile_id=3").status_code == 404
    path += "?profile_id=2"
    assert client.put(path, json=rule(ticker="test", priority="info")).status_code == 200
    assert read()["matches"] == ["TEST 80.00%"]
    for body, state in [({"days": 7}, "snoozed"), ({"days": 0}, "triggered"),
                        ({"enabled": False}, "paused"), ({"enabled": True}, "triggered")]:
        assert client.patch(path, json=body).status_code == 200
        assert read()["status"] == state
    assert client.delete(path).status_code == 200
    assert not client.get(URL+"?profile_id=2").get_json()["rules"]


def test_invalid_duplicate_and_unavailable(client):
    url = RULES+"?profile_id=2"
    for body in [rule("bad"), rule(threshold=-1), rule(threshold=True), rule("nav", 3),
                 rule("monthly", ticker="TEST"), rule(priority="bad")]:
        assert client.post(url, json=body).status_code == 400
    body = rule("cut", 5, ticker="FUND")
    assert client.post(url, json=body).status_code == 200
    assert client.post(url, json=body).status_code == 409
    assert client.get(URL+"?profile_id=2").get_json()["rules"][0]["status"] == "unavailable"


def test_aggregate_combines_matching_tickers(client):
    agg = client.post("/api/aggregates", json={"name": "Both", "member_ids": [2, 3]}).get_json()["id"]
    scope = f"?aggregate_id={agg}"
    assert client.post(RULES+scope, json=rule(threshold=85)).status_code == 200
    assert client.get(URL+scope).get_json()["rules"][0]["matches"] == ["TEST 90.00%"]
    assert not client.get(URL+"?profile_id=2").get_json()["rules"]
