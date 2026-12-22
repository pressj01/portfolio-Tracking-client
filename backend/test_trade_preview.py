from datetime import date, timedelta
import sqlite3

import pytest

import app
import database
import sector_exposure
import trade_preview
from routes import payment_ledger


URL = "/api/trade-preview"
RULES = "/api/action-center/rules"


def rule(metric="weight", threshold=8, **kwargs):
    return {"metric": metric, "threshold": threshold, "priority": "warning", "notify": True, **kwargs}


@pytest.fixture
def client(tmp_path, monkeypatch):
    def connect():
        conn = sqlite3.connect(tmp_path / "preview.db")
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
    monkeypatch.setattr(app, "_cef_row_map", lambda: {"NEWCEF": {"premium_discount": -12}})
    monkeypatch.setattr(app, "_neos_fund_facts_batch", lambda symbols: {})
    today = date.today()
    cut_market = dict(prices=[{"date": str(today), "close": 5}], corporate_actions_resolved=True,
                      distributions_complete=True, distributions=[
                          {"date": str(today - timedelta(days=30)), "amount": 1},
                          {"date": str(today), "amount": 0.5}])
    calls = []

    def market(ticker):
        calls.append(ticker)
        return cut_market if ticker == "CUTTER" else None

    monkeypatch.setattr(payment_ledger, "_distribution_full_market_history", market)
    monkeypatch.setattr(sector_exposure, "fetch_sector_profile", lambda t: {
        "ticker": t, "kind": "sectors", "asset_class": None, "weights": {"Energy": 100.0},
        "covered_pct": 100.0, "source": "test", "quote_type": "EQUITY", "category": None,
        "note": None, "industry": None})
    c = app.app.test_client()
    c.market_calls = calls
    return c


def buy(ticker, amount, income=0.0):
    return {"ticker": ticker, "amount": amount, "annual_income": income}


def by_metric(data):
    return {r["metric"]: r for r in data["rules"]}


def test_purchase_breaks_weight_and_income_rules(client):
    assert client.post(RULES + "?profile_id=2", json=rule("weight", 85)).status_code == 200
    assert client.post(RULES + "?profile_id=2", json=rule("income_share", 70)).status_code == 200
    # Now TEST is 80% of value and 60% of income, under both limits. Buying 8,000
    # of FUND takes it to 91% of value and 95% of income.
    data = client.post(URL + "?profile_id=2", json={"purchases": [buy("FUND", 8000, 14400)]}).get_json()
    rules = by_metric(data)
    assert rules["weight"]["change"] == "breaks"
    assert "FUND" in rules["weight"]["after"]
    assert rules["income_share"]["change"] == "breaks"
    assert data["rules"][0]["change"] == "breaks"


def test_purchase_can_clear_a_triggered_rule(client):
    client.post(RULES + "?profile_id=2", json=rule("weight", 75))
    client.post(RULES + "?profile_id=2", json=rule("monthly", 150))
    data = client.post(URL + "?profile_id=2", json={"purchases": [buy("NEW", 600, 1200)]}).get_json()
    rules = by_metric(data)
    assert rules["weight"]["change"] == "clears"        # TEST 80% -> 50%
    assert rules["monthly"]["change"] == "clears"       # 100 -> 200 a month


def test_new_symbol_facts_cut_and_scope(client):
    client.post(RULES + "?profile_id=2", json=rule("cut", 20))
    client.post(RULES + "?profile_id=2", json=rule("discount", 10))
    client.post(RULES + "?profile_id=2", json=rule("nav", 1))
    data = client.post(URL + "?profile_id=2", json={"purchases": [
        buy("CUTTER", 100, 5), buy("NEWCEF", 100, 8)]}).get_json()
    rules = by_metric(data)
    assert rules["cut"]["change"] == "breaks"           # CUTTER cut 50%
    assert rules["discount"]["change"] == "breaks"      # NEWCEF trades at a 12% discount
    assert rules["nav"]["change"] == "not_previewed"
    assert data["facts"]["NEWCEF"]["discount"] == 12
    assert client.market_calls.count("CUTTER") == 1     # shared between the before and after checks
    other = client.post(URL + "?profile_id=3", json={"purchases": [buy("CUTTER", 100)]}).get_json()
    assert other["rules"] == []


def test_snoozed_rules_are_checked_and_paused_are_not(client):
    client.post(RULES + "?profile_id=2", json=rule("weight", 50))
    client.post(RULES + "?profile_id=2", json=rule("income_share", 50))
    rules = client.get("/api/action-center?profile_id=2").get_json()["rules"]
    ids = {r["metric"]: r["id"] for r in rules}
    client.patch(f"{RULES}/{ids['weight']}?profile_id=2", json={"days": 7})
    client.patch(f"{RULES}/{ids['income_share']}?profile_id=2", json={"enabled": False})
    data = client.post(URL + "?profile_id=2", json={"purchases": [buy("FUND", 2000)]}).get_json()
    rules = by_metric(data)
    assert rules["weight"]["change"] == "still"
    assert rules["income_share"]["change"] == "paused"


def test_sector_shift_for_new_symbol(client):
    data = client.post(URL + "?profile_id=2", json={"purchases": [buy("OILCO", 1000)]}).get_json()
    sectors = {r["name"]: r for r in data["sectors"]["rows"]}
    assert sectors["Energy"]["before_pct"] == 0
    assert sectors["Energy"]["after_pct"] == pytest.approx(50)
    assert "OILCO" not in data["sectors"]["unresolved"]


@pytest.mark.parametrize("body, message", [
    ({}, "between one and 5"),
    ({"purchases": [buy("bad ticker!", 10)]}, "valid ticker"),
    ({"purchases": [buy("AAA", 0)]}, "positive amount"),
    ({"purchases": [buy("AAA", 10, -1)]}, "income estimate"),
    ({"purchases": [buy("AAA", 10), buy("aaa", 10)]}, "more than once"),
    ({"purchases": [buy(f"T{i}", 10) for i in range(6)]}, "between one and 5"),
])
def test_rejects_bad_input(client, body, message):
    response = client.post(URL + "?profile_id=2", json=body)
    assert response.status_code == 400
    assert message in response.get_json()["error"]


def test_compare_rules_ordering():
    before = [
        dict(id=1, metric="weight", title="b", route="/", priority="info", status="clear", detail="x"),
        dict(id=2, metric="weight", title="a", route="/", priority="warning", status="clear", detail="x"),
        dict(id=3, metric="monthly", title="c", route="/", priority="warning", status="triggered", detail="x"),
    ]
    after = [dict(r, status="triggered") for r in before[:2]] + [dict(before[2], status="clear")]
    out = trade_preview.compare_rules(before, after)
    assert [r["id"] for r in out] == [2, 1, 3]
    assert [r["change"] for r in out] == ["breaks", "breaks", "clears"]
