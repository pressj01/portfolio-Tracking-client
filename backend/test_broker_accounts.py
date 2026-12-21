"""A file for another portfolio's broker account is stopped (broker_accounts.py).

Made-up account names and numbers throughout.
"""
import io
import sqlite3

import pytest

import app as app_module
import broker_accounts as ba
from config import get_connection

POSITIONS = '"Positions for account Alpha Joint ...111 as of 12:50 PM ET, 2026/12/21"\n"Symbol","Description","Qty (Quantity)"\n'


def _db():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE profiles (id INTEGER PRIMARY KEY, name TEXT)")
    conn.executemany("INSERT INTO profiles VALUES (?, ?)", [(2, "Alpha"), (3, "Beta")])
    import schema_migrations
    schema_migrations._broker_accounts(conn)
    return conn


def test_reads_the_account_from_the_first_line_or_the_file_name(tmp_path):
    path = tmp_path / "Alpha Joint-Positions-2026-12-21.csv"
    path.write_text(POSITIONS, encoding="utf-8")
    assert ba.account_from_file("schwab", path.name, str(path)) == {
        "broker": "schwab", "ref": "111", "label": "Alpha Joint", "found_in": "first line"}
    other = tmp_path / "Beta_Roth_XXX222_Transactions_20261221-125120.csv"
    other.write_text('"Date","Action","Symbol"\n', encoding="utf-8")
    assert ba.account_from_file("schwab_transactions", other.name, str(other)) == {
        "broker": "schwab", "ref": "222", "label": "Beta Roth", "found_in": "file name"}
    assert ba.account_from_file("schwab_transactions", "export.csv", None) is None
    assert ba.account_from_file("fidelity", other.name, str(other)) is None


def test_links_on_first_import_then_stops_the_wrong_account():
    conn = _db()
    a111 = {"broker": "schwab", "ref": "111", "label": "Alpha Joint"}
    a222 = {"broker": "schwab", "ref": "222", "label": "Beta Roth"}
    assert ba.check(conn, 2, a111) is None              # nothing known yet
    ba.remember(conn, 2, a111)
    ba.remember(conn, 3, a222)
    assert ba.check(conn, 2, a111) is None
    elsewhere = ba.check(conn, 2, a222)                 # Beta's file into Alpha
    assert elsewhere["reason"] == "broker_account_linked_elsewhere" and "Beta" in elsewhere["message"]
    assert elsewhere["overridable"] and "...222" in elsewhere["message"]
    new = {"broker": "schwab", "ref": "333", "label": None}
    changed = ba.check(conn, 2, new)                   # an account Alpha never used
    assert changed["reason"] == "broker_account_changed" and "...111" in changed["message"]
    ba.remember(conn, 2, new)                          # confirmed: the link moves
    assert ba.check(conn, 2, new) is None
    assert conn.execute("SELECT account_ref FROM broker_accounts WHERE profile_id = 2").fetchall() == [("333",)]
    assert ba.check(conn, 2, None) is None


def test_import_of_another_portfolios_file_is_refused_until_confirmed(monkeypatch):
    conn = get_connection()
    conn.executemany("INSERT OR REPLACE INTO profiles (id, name, broker_source) VALUES (?, ?, 'schwab')",
                     [(901, "Alpha Test"), (902, "Beta Test")])
    conn.execute("DELETE FROM broker_accounts WHERE profile_id IN (901, 902)")
    ba.remember(conn, 902, {"broker": "schwab", "ref": "111", "label": "Alpha Joint"})
    conn.commit()
    conn.close()
    parsed = []
    monkeypatch.setattr(app_module, "_create_import_backup", lambda *a, **k: None)
    monkeypatch.setitem(app_module.TXN_PARSERS, "schwab",
                        lambda path, name: parsed.append(name) or (_ for _ in ()).throw(ValueError("stop here")))
    client = app_module.app.test_client()

    def post(**extra):
        data = {"file": (io.BytesIO(POSITIONS.encode()), "Alpha Joint-Positions.csv"), "format": "schwab", **extra}
        return client.post("/api/import/transactions?profile_id=901", data=data, content_type="multipart/form-data")

    try:
        refused = post()
        assert refused.status_code == 400 and "Beta Test" in refused.get_json()["error"] and not parsed
        assert post(confirm_account="true").status_code == 400 and not parsed      # a click is not enough
        assert post(confirm_account="112").status_code == 400 and not parsed       # wrong digits
        accepted = post(confirm_account="...111")            # typed ending: parser reached, link moved
        assert accepted.get_json()["error"] == "stop here" and parsed
        conn = get_connection()
        assert conn.execute("SELECT profile_id FROM broker_accounts WHERE account_ref='111'").fetchone()[0] == 901
        conn.close()
    finally:
        conn = get_connection()
        conn.execute("DELETE FROM broker_accounts WHERE profile_id IN (901, 902)")
        conn.execute("DELETE FROM profiles WHERE id IN (901, 902)")
        conn.commit()
        conn.close()
