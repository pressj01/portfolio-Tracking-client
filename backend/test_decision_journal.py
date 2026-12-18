import sqlite3
from datetime import date

import app
import database
import decision_journal as journal
import schema_migrations
import option_trade_tracker
from routes import payment_ledger

ENTRY = dict(kind="Replacement", original="abc", chosen="xyz", cents=10000,
             decided="2025-01-02", review="2025-02-01", rationale="Income", expectations="More income")


def market(symbol):
    return {"prices": [{"date": "2025-01-02", "close": 10},
                       {"date": "2025-01-15", "close": 10},
                       {"date": "2025-01-31", "close": 12 if symbol == "XYZ" else 10}],
            "distributions": [{"date": "2025-01-02", "amount": 5},
                              {"date": "2025-01-15", "amount": 1}] if symbol == "XYZ" else []}


def test_migration_and_scoped_crud(tmp_path, monkeypatch):
    def connect():
        db = sqlite3.connect(tmp_path / "test.db")
        db.row_factory = sqlite3.Row
        return db
    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    monkeypatch.setattr(payment_ledger, "_distribution_full_market_history", market)
    db = connect()
    database.ensure_tables_exist(db)
    assert db.execute("SELECT name FROM schema_migrations WHERE version=8").fetchone()[0] == "investment_decisions"
    assert db.execute("SELECT name FROM schema_migrations WHERE version=9").fetchone()[0] == "decision_trade_prices"
    assert schema_migrations.run_migrations(db) == []
    db.close()
    client = app.app.test_client()
    path = "/api/decisions"
    scope = "?profile_id=1"
    for invalid in [dict(cents=0), dict(original="xyz"), dict(review="2024-01-01"), dict(rationale=""),
                    dict(buy_price="NaN"), dict(sell_price=-1), dict(buy_price=0)]:
        assert client.post(path + scope, json={**ENTRY, **invalid}).status_code == 400
    key = client.post(path + scope, json=ENTRY).get_json()["id"]
    item = path + "/" + str(key)
    assert client.get(path + scope).get_json()["entries"][0]["chosen"] == "XYZ"
    for other in ["?profile_id=2", "?aggregate_id=1"]:
        assert client.get(path + other).get_json()["entries"] == []
        assert client.get(item + "/outcomes" + other).status_code == 404
        assert client.put(item + other, json=ENTRY).status_code == 404
        assert client.delete(item + other).status_code == 404
    rows = client.get(item + "/outcomes" + scope).get_json()["rows"]
    assert [r["days"] for r in rows] == [30, 90, 180, 365]
    assert rows[0]["difference"] == 32
    assert rows[1]["status"] == "Missing prices"
    edit = {**ENTRY, "reviewed": True, "notes": "Done", "buy_price": "20", "sell_price": "12.50"}
    assert client.put(item + scope, json=edit).status_code == 200
    saved = client.get(path + scope).get_json()["entries"][0]
    assert (saved["reviewed"], saved["buy_price"], saved["sell_price"]) == (1, 20, 12.5)
    # Five new shares plus half a reinvested share vs eight original shares.
    row = client.get(item + "/outcomes" + scope).get_json()["rows"][0]
    assert (row["chosen"]["value"], row["original"]["value"], row["difference"]) == (66, 80, -14)
    assert client.delete(item + scope).status_code == 200
    assert client.get(path + scope).get_json()["entries"] == []


def test_cash_reinvestment_and_pending():
    entry = dict(ENTRY, chosen="XYZ", original="")
    result = journal.outcomes(entry, date(2025, 2, 1), market, False)["rows"]
    assert result[0]["close"] == "2025-01-31"
    assert result[0]["chosen"] == dict(value=130, distributions=10)
    assert result[0]["difference"] == 30
    assert result[1]["status"] == "Upcoming"
    sale = dict(entry, original="XYZ", chosen="")
    assert journal.outcomes(sale, date(2025, 2, 1), market, True)["rows"][0]["difference"] == -32
    assert journal.outcomes(sale, date(2025, 1, 20), lambda _: 1/0, True)["rows"][0]["status"] == "Upcoming"


def test_broker_price_adjusts_for_split_and_other_side_uses_close():
    def history(symbol):
        if symbol == "ABC":
            return market(symbol)
        return {"prices": [{"date": "2025-01-31", "close": 12}],
                "splits": [{"date": "2025-01-10", "ratio": 2}]}

    entry = dict(ENTRY, chosen="XYZ", original="ABC", buy_price=20)
    row = journal.outcomes(entry, date(2025, 2, 1), history, False)["rows"][0]
    assert row["difference"] == 20


def test_price_migration_preserves_existing_decisions():
    with sqlite3.connect(":memory:") as db:
        schema_migrations._investment_decisions(db)
        db.execute("INSERT INTO investment_decisions VALUES (1,'profile',1,'Purchase','2025-01-02',"
                   "'2025-02-01','','XYZ',10000,'Income','Growth','',0)")
        schema_migrations.run_migrations(db, [m for m in schema_migrations.MIGRATIONS if m.version == 9])
        assert db.execute("SELECT chosen,buy_price,sell_price FROM investment_decisions").fetchone() == ("XYZ", None, None)
        schema_migrations.run_migrations(db, [m for m in schema_migrations.MIGRATIONS if m.version == 10])
        assert db.execute("SELECT trade_details FROM investment_decisions").fetchone() == ("{}",)


def seed(db):
    db.executemany("INSERT INTO profiles(id,name) VALUES(?,?)", [(2, "Sample"), (3, "Other")])
    db.executemany("""INSERT INTO transactions(profile_id, ticker, transaction_type, shares,
                    price_per_share, transaction_date) VALUES(?,?,?,?,?,'2025-01-02')""",
                   [(2, "ABC", "SELL", 10, 10), (2, "XYZ", "BUY", 8, 10), (3, "ZZZ", "BUY", 1, 2)])
    db.execute("INSERT INTO all_account_info(profile_id,ticker,quantity,price_paid) VALUES(2,'XYZ',8,10)")
    key = option_trade_tracker.create_trade(db, 2, dict(underlying="XYZ", opened_at="2025-01-02",
        legs=[dict(option_type="CALL", position_side="SHORT", strike=15, contracts=2,
                   expiration="2025-02-21", price=1.25)]))
    db.commit()
    return key


def seed_group(db):
    db.execute("UPDATE profiles SET owner_active=1 WHERE id=1")
    db.execute("UPDATE profiles SET include_in_owner=(id=2) WHERE id<>1")
    db.executemany("""INSERT INTO transactions(profile_id,ticker,transaction_type,shares,price_per_share,
                       transaction_date,fees) VALUES(?,'ANT',?,?,?,?,1)""",
                   [(2,'BUY',10,10,'2025-01-02'), (2,'BUY',5,12,'2025-01-15'),
                    (2,'SELL',15,14,'2025-01-31'), (3,'BUY',1,10,'2025-01-02')])
    db.commit()


def test_owner_shares_group_with_source_account(tmp_path, monkeypatch):
    def connect():
        db = sqlite3.connect(tmp_path / "owner.db")
        db.row_factory = sqlite3.Row
        return db
    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    monkeypatch.setattr(payment_ledger, "_distribution_full_market_history", lambda _: market("XYZ"))
    db = connect()
    database.ensure_tables_exist(db)
    option = seed(db)
    seed_group(db)
    db.close()
    client = app.app.test_client()
    path = "/api/decisions"
    owner, account, other = ["?profile_id=" + str(n) for n in (1, 2, 3)]
    def entries(scope):
        return client.get(path + scope).get_json()["entries"]
    records = client.get(path + "/sources" + owner).get_json()["records"]
    ids = [r["id"] for r in records if r["ticker"] == "ANT"]
    assert len(ids) == 3
    data = dict(ENTRY, kind="Trade group", account_id=2, transaction_ids=ids)
    for bad in [dict(account_id=3), dict(transaction_ids=ids+[ids[0]]), dict(transaction_ids=ids+[1])]:
        assert client.post(path + owner, json={**data, **bad}).status_code == 400
    response = client.post(path + owner, json=data)
    assert response.status_code == 200, response.get_json()
    item = path + "/" + str(response.get_json()["id"])
    assert len(entries(owner)) == 1
    assert entries(owner) == entries(account)
    assert entries(other) == []
    assert entries(owner)[0]["chosen"] == "ANT"
    for scope in (owner, account):
        result = client.get(item + "/outcomes" + scope).get_json()["rows"][1]
        assert result["income"] == 10 and result["pnl"] == 57
    assert client.get(item + "/outcomes" + other).status_code == 404
    data.pop("transaction_ids")
    assert client.put(item + account, json=dict(data, notes="Updated")).status_code == 200
    assert entries(owner)[0]["notes"] == "Updated"
    assert client.delete(item + owner).status_code == 200
    assert not entries(account)
    linked = client.post(path + owner, json=dict(ENTRY, kind="Option", trade_id=option))
    assert linked.status_code == 200
    assert entries(account)[0]["trade_id"] == option
    old = client.post(path + owner, json=ENTRY).get_json()["id"]
    assert client.put(path + "/" + str(old) + owner, json=dict(ENTRY, account_id=2)).status_code == 200
    assert len(entries(account)) == len(entries(owner)) == 2


def test_sources_and_options(tmp_path, monkeypatch):
    def connect():
        db = sqlite3.connect(tmp_path / "records.db")
        db.row_factory = sqlite3.Row
        return db
    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    monkeypatch.setattr(payment_ledger, "_distribution_full_market_history", market)
    db = connect()
    database.ensure_tables_exist(db)
    key = seed(db)
    db.close()
    client = app.app.test_client()
    path = "/api/decisions"
    scope = "?profile_id=2"
    records = client.get(path + "/sources" + scope).get_json()["records"]
    assert [r["ticker"] for r in records] == ["XYZ", "ABC", "XYZ"]
    assert records[-1]["position"] and records[-1]["price"] == 10

    def save(**values):
        response = client.post(path + scope, json={**ENTRY, **values})
        assert response.status_code == 200, response.get_json()
        item = client.get(path + scope).get_json()["entries"][0]
        result = client.get(f'{path}/{item["id"]}/outcomes' + scope).get_json()
        return item, result

    item, result = save(mode="shares", buy_shares=8, sell_shares=10, sell_price=10, buy_price=10)
    assert item["sell_cents"] == 10000 and item["buy_cents"] == 8000
    assert result["rows"][0]["chosen"]["value"] == 125.6
    item, result = save(mode="shares", buy_shares=10, sell_shares=8, sell_price=10, buy_price=10)
    assert result["rows"][0]["original"]["value"] == 100
    item, result = save(kind="Short sale", sell_shares=10, sell_price=15, covered="2025-01-31", cover_price=12)
    assert result["rows"][0]["owed"] == 10 and result["rows"][0]["pnl"] == 20
    option = dict(kind="Option", contracts=2, multiplier=100, underlying_price=10, strike=15,
                  premium=1.25, option_type="Call", expiration="2025-02-21", fees=2,
                  exit_price=0.25, closed="2025-01-31")
    item, result = save(side="Short", **option)
    assert item["cents"] == 25000 and result["realized"] == 198
    item, result = save(side="Long", **option)
    assert item["cents"] == -25000 and result["realized"] == -202
    item, result = save(kind="Option", trade_id=key)
    assert item["cents"] == 25000 and result["legs"][0]["premiums"] == [1.25]
    assert result["realized"] is None
    assert client.post(path + "?profile_id=3", json=dict(ENTRY, kind="Option", trade_id=key)).status_code == 400
