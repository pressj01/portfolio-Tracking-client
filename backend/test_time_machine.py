"""Time Machine reconstructs a past date from trades, payments and closes."""

from datetime import date
import sqlite3

import app
import database
import time_machine as tm


TODAY = date(2026, 6, 15)


def prices(closes):
    def load(tickers, day):
        stamp = day.isoformat()
        return {
            ticker: {"price": closes[ticker], "date": stamp}
            for ticker in tickers if ticker in closes
        }
    return load


def no_splits(_tickers):
    return {}


def as_of_snap(conn, ids, as_of, closes, splits=None):
    return tm.snapshot(
        conn, ids, as_of, TODAY, prices(closes),
        split_loader=(lambda _tickers: splits or {}),
    )


def open_db(tmp_path):
    conn = sqlite3.connect(tmp_path / "time-machine.db")
    conn.row_factory = sqlite3.Row
    database.ensure_tables_exist(conn)
    conn.execute("INSERT INTO profiles (id, name, cash_value, include_in_owner) VALUES (2, 'Main', 250, 1)")
    conn.execute("INSERT INTO profiles (id, name, cash_value, include_in_owner) VALUES (3, 'Other', 40, 0)")
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value, div_frequency)
           VALUES (2, 'ABC', 'Alpha Fund', 15, 12, 150, 'M')"""
    )
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value, div_frequency)
           VALUES (2, 'OLD', 'Closed Fund', 0, 8, 0, 'Q')"""
    )
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value, div_frequency)
           VALUES (2, 'KEEP', 'Imported Fund', 10, 20, 180, 'Q')"""
    )
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value, div_frequency)
           VALUES (3, 'ZZZ', 'Other Fund', 4, 5, 20, 'Q')"""
    )
    conn.executemany(
        """INSERT INTO transactions
           (profile_id, ticker, transaction_type, transaction_date, shares, price_per_share, fees)
           VALUES (?,?,?,?,?,?,?)""",
        [
            (2, "ABC", "BUY", "2026-01-10", 10, 10, 0),
            (2, "ABC", "BUY", "2026-03-02", 8, 11, 0),
            (2, "ABC", "SELL", "2026-05-01", 3, 13, 0),
            (2, "OLD", "BUY", "2026-01-05", 6, 7, 0),
            (2, "OLD", "SELL", "2026-04-20", 6, 9, 0),
        ],
    )
    conn.executemany(
        """INSERT INTO dividend_payments (profile_id, ticker, payment_date, amount, source)
           VALUES (?,?,?,?,?)""",
        [
            (2, "ABC", "2026-01-31", 10, "manual"),
            (2, "ABC", "2026-02-27", 10, "manual"),
            (2, "ABC", "2026-04-30", 18, "manual"),
            (2, "ABC", "2026-05-29", 15, "manual"),
            (2, "ABC", "2026-06-10", 99, "estimate"),
            (2, "KEEP", "2026-03-31", 8, "manual"),
        ],
    )
    conn.execute("INSERT INTO categories (id, name, profile_id) VALUES (1, 'Income', 2)")
    conn.execute("INSERT INTO ticker_categories (ticker, category_id, profile_id) VALUES ('ABC', 1, 2)")
    conn.execute(
        "INSERT INTO portfolio_nav (profile_id, nav_date, total_value) VALUES (2, '2026-02-27', 400)"
    )
    conn.execute(
        """INSERT INTO income_forecasts (account_ids, month, captured_on, payments)
           VALUES ('2', '2026-03', '2026-02-20', '[["ABC","2026-03-31",1200]]')"""
    )
    conn.execute(
        """INSERT INTO income_forecasts (account_ids, month, captured_on, payments)
           VALUES ('2', '2026-04', '2026-04-02', '[["ABC","2026-04-30",5000]]')"""
    )
    conn.commit()
    return conn


def test_later_trades_are_undone_and_closed_positions_return(tmp_path):
    conn = open_db(tmp_path)
    snap = as_of_snap(conn, [2], date(2026, 2, 27), {"ABC": 11, "OLD": 8, "KEEP": 19})
    by_ticker = {row["ticker"]: row for row in snap["holdings"]}
    assert by_ticker["ABC"]["shares"] == 10
    assert by_ticker["OLD"]["shares"] == 6
    assert by_ticker["KEEP"]["shares"] == 10
    assert "carried" in by_ticker["KEEP"]["flags"]
    assert "ZZZ" not in by_ticker
    assert by_ticker["ABC"]["value"] == 110
    assert by_ticker["ABC"]["cost"] == 100
    assert by_ticker["ABC"]["gain"] == 10
    assert snap["cash"] is None
    assert snap["total_value"] is None
    assert snap["income"]["ytd"] == 20
    assert snap["forecast"]["annual"] == 120
    assert snap["forecast"]["missing"] == ["KEEP", "OLD"]
    assert snap["saved_forecast"]["monthly"] == 12
    assert snap["saved_forecast"]["captured_on"] == "2026-02-20"
    assert snap["recorded_nav"]["value"] == 400
    assert any("KEEP" in issue for issue in snap["issues"])
    conn.close()


def test_forecast_ignores_later_payments_and_later_saved_forecasts(tmp_path):
    conn = open_db(tmp_path)
    snap = as_of_snap(conn, [2], date(2026, 2, 27), {"ABC": 11, "OLD": 8, "KEEP": 19})
    abc = next(row for row in snap["forecast"]["holdings"] if row["ticker"] == "ABC")
    assert abc["last_payment"] == "2026-02-27"
    assert abc["per_share"] == 1
    later = as_of_snap(conn, [2], date(2026, 4, 30), {"ABC": 12, "KEEP": 21})
    assert later["saved_forecast"]["captured_on"] == "2026-04-02"
    assert later["income"]["ytd"] == 46
    conn.close()


def test_compare_reports_share_and_value_changes(tmp_path):
    conn = open_db(tmp_path)
    earlier = as_of_snap(conn, [2], date(2026, 2, 27), {"ABC": 11, "OLD": 8, "KEEP": 19})
    later = as_of_snap(conn, [2], date(2026, 5, 15), {"ABC": 13, "KEEP": 21})
    changes = tm.compare(earlier, later)
    assert changes["value"] is None
    assert {row["ticker"] for row in changes["removed"]} == {"OLD"}
    abc = next(row for row in changes["changed"] if row["ticker"] == "ABC")
    assert abc["shares_from"] == 10
    assert abc["shares_to"] == 15
    conn.close()


def test_owner_view_reads_source_accounts_once(tmp_path):
    conn = open_db(tmp_path)
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value)
           VALUES (1, 'ABC', 'Owner copy', 15, 12, 150)"""
    )
    conn.commit()
    snap = as_of_snap(conn, [1], date(2026, 5, 15), {"ABC": 13, "KEEP": 21})
    assert snap["accounts"] == [2]
    assert [row["ticker"] for row in snap["holdings"]].count("ABC") == 1
    conn.close()


def test_future_date_is_rejected(tmp_path):
    conn = open_db(tmp_path)
    try:
        as_of_snap(conn, [2], date(2026, 6, 16), {})
        raise AssertionError("future date should fail")
    except ValueError as error:
        assert "earlier date" in str(error)
    conn.close()


def test_api_uses_the_selected_account(tmp_path, monkeypatch):
    def connect():
        db = sqlite3.connect(tmp_path / "time-machine.db")
        db.row_factory = sqlite3.Row
        return db

    open_db(tmp_path).close()
    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    monkeypatch.setattr(tm, "default_price_loader", lambda tickers, day, download=None: prices({"ABC": 11, "OLD": 8, "KEEP": 19})(tickers, day))
    monkeypatch.setattr(tm, "default_split_loader", no_splits)
    client = app.app.test_client()
    response = client.get("/api/time-machine?as_of=2026-02-27&compare=2026-05-15&profile_id=2")
    assert response.status_code == 200
    data = response.get_json()
    assert data["snapshot"]["as_of"] == "2026-02-27"
    assert data["compare"]["as_of"] == "2026-05-15"
    assert data["changes"]["from"] == "2026-02-27"
    assert client.get("/api/time-machine?as_of=2099-01-01&profile_id=2").status_code == 400


def test_today_includes_cash_and_past_compare_omits_total_change(tmp_path):
    conn = open_db(tmp_path)
    today = as_of_snap(conn, [2], TODAY, {"ABC": 12, "KEEP": 20})
    assert today["cash"] == 250
    assert today["total_value"] == round(today["holdings_value"] + 250, 2)
    past = as_of_snap(conn, [2], date(2026, 2, 27), {"ABC": 11, "OLD": 8, "KEEP": 19})
    changes = tm.compare(past, today)
    assert changes["value"] is None
    assert changes["holdings_value"] == round(today["holdings_value"] - past["holdings_value"], 2)
    conn.close()


def test_later_split_is_reversed_for_the_as_of_share_count(tmp_path):
    conn = sqlite3.connect(tmp_path / "split.db")
    conn.row_factory = sqlite3.Row
    database.ensure_tables_exist(conn)
    conn.execute("INSERT INTO profiles (id, name, cash_value) VALUES (2, 'Main', 0)")
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value)
           VALUES (2, 'ABC', 'Alpha Fund', 25, 11, 250)"""
    )
    conn.executemany(
        """INSERT INTO transactions
           (profile_id, ticker, transaction_type, transaction_date, shares, price_per_share, fees)
           VALUES (?,?,?,?,?,?,?)""",
        [
            (2, "ABC", "BUY", "2026-01-10", 10, 20, 0),
            (2, "ABC", "BUY", "2026-04-01", 5, 11, 0),
        ],
    )
    conn.commit()
    splits = {"ABC": [("2026-03-01", 2.0)]}
    before = as_of_snap(conn, [2], date(2026, 2, 15), {"ABC": 11}, splits)
    abc = before["holdings"][0]
    assert abc["shares"] == 10
    assert abc["price"] == 22
    assert abc["value"] == 220
    assert abc["cost"] == 200
    after = as_of_snap(conn, [2], date(2026, 4, 15), {"ABC": 11}, splits)
    assert after["holdings"][0]["shares"] == 25
    assert after["holdings"][0]["price"] == 11
    conn.close()


def test_transfer_in_uses_the_holding_cost(tmp_path):
    conn = sqlite3.connect(tmp_path / "transfer.db")
    conn.row_factory = sqlite3.Row
    database.ensure_tables_exist(conn)
    conn.execute("INSERT INTO profiles (id, name, cash_value) VALUES (2, 'Main', 0)")
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value, price_paid)
           VALUES (2, 'XFER', 'Transferred Fund', 5, 10, 40, 8)"""
    )
    conn.execute(
        """INSERT INTO transactions
           (profile_id, ticker, transaction_type, transaction_date, shares, price_per_share, fees, notes)
           VALUES (2, 'XFER', 'BUY', '2026-01-10', 5, 0, 0, '[Transfer in] ACAT')"""
    )
    conn.commit()
    result = as_of_snap(conn, [2], date(2026, 2, 15), {"XFER": 10})
    row = result["holdings"][0]
    assert row["shares"] == 5
    assert row["cost"] == 40
    assert "incomplete-lots" not in row["flags"]
    conn.close()


def test_sell_uses_chosen_lots_instead_of_fifo(tmp_path):
    conn = sqlite3.connect(tmp_path / "lots.db")
    conn.row_factory = sqlite3.Row
    database.ensure_tables_exist(conn)
    conn.execute("INSERT INTO profiles (id, name, cash_value) VALUES (2, 'Main', 0)")
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value)
           VALUES (2, 'ABC', 'Alpha Fund', 10, 15, 100)"""
    )
    conn.execute(
        """INSERT INTO transactions
           (profile_id, ticker, transaction_type, transaction_date, shares, price_per_share, fees)
           VALUES (2, 'ABC', 'BUY', '2026-01-10', 10, 10, 0)"""
    )
    first = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        """INSERT INTO transactions
           (profile_id, ticker, transaction_type, transaction_date, shares, price_per_share, fees)
           VALUES (2, 'ABC', 'BUY', '2026-02-10', 10, 20, 0)"""
    )
    second = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        """INSERT INTO transactions
           (profile_id, ticker, transaction_type, transaction_date, shares, price_per_share, fees)
           VALUES (2, 'ABC', 'SELL', '2026-03-10', 10, 18, 0)"""
    )
    sell = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute(
        "INSERT INTO transaction_lot_allocations (sell_txn_id, buy_txn_id, shares) VALUES (?,?,?)",
        (sell, second, 10),
    )
    conn.commit()
    result = as_of_snap(conn, [2], date(2026, 4, 15), {"ABC": 15})
    row = result["holdings"][0]
    assert row["shares"] == 10
    assert row["cost"] == 100
    conn.close()


def test_forecast_uses_shares_held_on_the_ex_date(tmp_path):
    conn = sqlite3.connect(tmp_path / "exdate.db")
    conn.row_factory = sqlite3.Row
    database.ensure_tables_exist(conn)
    conn.execute("INSERT INTO profiles (id, name, cash_value) VALUES (2, 'Main', 0)")
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value, div_frequency)
           VALUES (2, 'ABC', 'Alpha Fund', 20, 12, 200, 'M')"""
    )
    conn.executemany(
        """INSERT INTO transactions
           (profile_id, ticker, transaction_type, transaction_date, shares, price_per_share, fees)
           VALUES (?,?,?,?,?,?,?)""",
        [
            (2, "ABC", "BUY", "2026-01-10", 10, 10, 0),
            (2, "ABC", "BUY", "2026-02-10", 10, 12, 0),
        ],
    )
    conn.execute(
        """INSERT INTO dividend_payments (profile_id, ticker, payment_date, ex_date, amount, source)
           VALUES (2, 'ABC', '2026-02-28', '2026-02-01', 20, 'manual')"""
    )
    conn.commit()
    result = as_of_snap(conn, [2], date(2026, 2, 28), {"ABC": 12})
    abc = result["forecast"]["holdings"][0]
    assert abc["per_share"] == 2
    assert abc["annual"] == 480
    conn.close()


def test_concentration_combines_the_same_ticker_across_accounts(tmp_path):
    conn = open_db(tmp_path)
    conn.execute(
        """INSERT INTO all_account_info
           (profile_id, ticker, description, quantity, current_price, purchase_value)
           VALUES (3, 'ABC', 'Alpha Fund', 15, 12, 150)"""
    )
    conn.commit()
    result = as_of_snap(conn, [2, 3], date(2026, 5, 15), {"ABC": 13, "KEEP": 21, "ZZZ": 5})
    assert result["risk"]["largest"] == "ABC"
    abc_value = sum(row["value"] for row in result["holdings"] if row["ticker"] == "ABC")
    total = result["holdings_value"]
    assert result["risk"]["largest_pct"] == round(abc_value / total * 100, 2)
    conn.close()


def test_recorded_nav_requires_every_account_on_the_same_date(tmp_path):
    conn = open_db(tmp_path)
    conn.execute(
        "INSERT INTO portfolio_nav (profile_id, nav_date, total_value) VALUES (3, '2026-02-20', 100)"
    )
    conn.commit()
    mixed = as_of_snap(conn, [2, 3], date(2026, 2, 27), {"ABC": 11, "OLD": 8, "KEEP": 19, "ZZZ": 5})
    assert mixed["recorded_nav"] is None
    conn.execute(
        "INSERT INTO portfolio_nav (profile_id, nav_date, total_value) VALUES (2, '2026-02-20', 300)"
    )
    conn.execute(
        "INSERT INTO portfolio_nav (profile_id, nav_date, total_value) VALUES (3, '2026-02-27', 110)"
    )
    conn.commit()
    common = as_of_snap(conn, [2, 3], date(2026, 2, 27), {"ABC": 11, "OLD": 8, "KEEP": 19, "ZZZ": 5})
    assert common["recorded_nav"]["date"] == "2026-02-27"
    assert common["recorded_nav"]["value"] == 510
    conn.close()


def test_price_loader_does_not_import_the_flask_app():
    assert tm.default_price_loader(["ABC"], date(2026, 2, 27)) == {}
    assert "app" not in tm.default_price_loader.__code__.co_names
    assert "app" not in tm.register_routes.__code__.co_names

