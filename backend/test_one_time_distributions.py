"""A distribution marked one-time on the Holdings screen is never projected forward."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import one_time_distributions as otd  # noqa: E402

FORWARD = "estim_payment_per_year, approx_monthly_income, annual_yield_on_cost, current_annual_yield, current_month_income"


def _conn():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE all_account_info (ticker TEXT, profile_id INTEGER, div REAL, "
        "ex_div_date TEXT, ytd_divs REAL, total_divs_received REAL, "
        "estim_payment_per_year REAL, approx_monthly_income REAL, "
        "annual_yield_on_cost REAL, current_annual_yield REAL, current_month_income REAL)"
    )
    for pid, annual in ((14, 1509.18), (17, 442.95)):
        conn.execute(
            "INSERT INTO all_account_info VALUES ('BEGS', ?, 10.98, '12/16/25', 0, 1500, ?, ?, 0.45, 0.62, 0)",
            (pid, annual, annual / 12),
        )
    conn.execute(
        "INSERT INTO all_account_info VALUES ('JEPI', 14, 0.40, '11/03/26', 40, 400, 480, 40, 0.08, 0.07, 40)"
    )
    otd.ensure_schema(conn)
    return conn


def test_marking_zeroes_forward_income_in_every_account_and_keeps_received():
    conn = _conn()
    otd.set_flag(conn, "begs", True, "2025-12-16", 10.98)
    rows = conn.execute(f"SELECT {FORWARD}, total_divs_received, div FROM all_account_info WHERE ticker = 'BEGS'").fetchall()
    assert [r[:5] for r in rows] == [(0, 0, 0, 0, 0)] * 2
    assert all(r[5] == 1500 and r[6] == 10.98 for r in rows)
    # Other holdings are untouched.
    assert conn.execute("SELECT estim_payment_per_year FROM all_account_info WHERE ticker = 'JEPI'").fetchone()[0] == 480


def test_a_later_refresh_cannot_put_the_projection_back():
    conn = _conn()
    otd.set_flag(conn, "BEGS", True, "2025-12-16", 10.98)
    conn.execute("UPDATE all_account_info SET estim_payment_per_year = 1509, approx_monthly_income = 125 WHERE ticker = 'BEGS'")
    conn.execute(
        "INSERT INTO all_account_info VALUES ('BEGS', 20, 10.98, '12/16/25', 0, 0, 900, 75, 0.4, 0.6, 0)"
    )
    assert {r[0] for r in conn.execute("SELECT estim_payment_per_year FROM all_account_info WHERE ticker = 'BEGS'")} == {0}


def test_clearing_lets_income_be_projected_again():
    conn = _conn()
    otd.set_flag(conn, "BEGS", True, "2025-12-16", 10.98)
    otd.set_flag(conn, "BEGS", False)
    conn.execute("UPDATE all_account_info SET estim_payment_per_year = 1509 WHERE ticker = 'BEGS'")
    assert {r[0] for r in conn.execute("SELECT estim_payment_per_year FROM all_account_info WHERE ticker = 'BEGS'")} == {1509}
    assert otd.flagged(conn) == {}


def test_calendar_drops_projections_after_the_flagged_payment_but_keeps_declared_ones():
    flags = {"BEGS": {"ex_date": "2025-12-16", "amount": 10.98}}
    events = [
        {"ticker": "BEGS", "date": "2025-12-16", "amount_estimated": False},
        {"ticker": "BEGS", "date": "2026-12-16", "amount_estimated": True},
        {"ticker": "BEGS", "date": "2026-12-22", "amount_estimated": False},
        {"ticker": "JEPI", "date": "2026-12-01", "amount_estimated": True},
    ]
    kept = otd.drop_projected_events(events, flags)
    assert [(e["ticker"], e["date"]) for e in kept] == [
        ("BEGS", "2025-12-16"), ("BEGS", "2026-12-22"), ("JEPI", "2026-12-01"),
    ]


def test_schema_setup_is_idempotent():
    conn = _conn()
    otd.ensure_schema(conn)
    otd.ensure_schema(conn)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    assert names == {"trg_one_time_distribution_after_insert", "trg_one_time_distribution_after_update"}


def test_api_marks_and_clears_across_accounts_and_reports_on_holdings():
    import app as app_module
    from config import get_connection

    conn = get_connection()
    conn.execute("DELETE FROM all_account_info WHERE ticker = 'ZZOT'")
    for pid in (1, 2):
        conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, purchase_value, current_value, "
            "current_price, div, div_frequency, ex_div_date, estim_payment_per_year, approx_monthly_income, "
            "total_divs_received) VALUES ('ZZOT', ?, 100, 2000, 1800, 18, 10.0, 'A', '12/16/25', 1000, 83.33, 1000)",
            (pid,),
        )
    conn.commit()
    conn.close()
    client = app_module.app.test_client()
    try:
        res = client.put("/api/holdings/zzot/one-time-distribution", json={"one_time": True})
        assert res.status_code == 200, res.get_json()
        body = res.get_json()
        assert body["one_time_distribution"] is True
        assert body["one_time_ex_date"] == "2025-12-16"
        assert body["profile_ids"] == [1, 2]
        conn = get_connection()
        rows = conn.execute(
            "SELECT estim_payment_per_year, total_divs_received FROM all_account_info WHERE ticker = 'ZZOT'"
        ).fetchall()
        conn.close()
        assert [tuple(r) for r in rows] == [(0, 1000), (0, 1000)]

        res = client.put("/api/holdings/ZZOT/one-time-distribution", json={"one_time": False})
        assert res.status_code == 200
        conn = get_connection()
        annual = {r[0] for r in conn.execute("SELECT estim_payment_per_year FROM all_account_info WHERE ticker = 'ZZOT'")}
        conn.close()
        assert annual == {1000}  # 100 shares x $10 x 1 a year, as before
    finally:
        conn = get_connection()
        conn.execute("DELETE FROM all_account_info WHERE ticker = 'ZZOT'")
        conn.execute("DELETE FROM one_time_distributions WHERE ticker = 'ZZOT'")
        conn.commit()
        conn.close()
