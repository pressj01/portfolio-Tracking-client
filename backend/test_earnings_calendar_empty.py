"""The Earnings Calendar answers an empty portfolio with no events, not a 500.

Found by the page smoke tests (e2e/pages.spec.mjs): with no holdings the
lookup pool was sized min(5, 0) and ThreadPoolExecutor raised.
"""

import sqlite3

import app
import database


def test_empty_portfolio_has_no_earnings_events(tmp_path, monkeypatch):
    def connect():
        conn = sqlite3.connect(tmp_path / "empty.db")
        conn.row_factory = sqlite3.Row
        return conn

    conn = connect()
    database.ensure_tables_exist(conn)
    conn.execute("INSERT INTO profiles (id, name) VALUES (7, 'Empty')")
    conn.commit()
    conn.close()
    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    app._EARNINGS_CALENDAR_CACHE.clear()

    response = app.app.test_client().get("/api/earnings-calendar?profile_id=7")

    assert response.status_code == 200
    assert response.get_json()["events"] == []
