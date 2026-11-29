"""Records check: gaps in imported transaction and dividend history."""

import datetime
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import config
import database
import records_check

TODAY = datetime.date(2026, 11, 27)
ESTIMATES = {"refresh_estimate"}


class _Db(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = self.connect()
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        for pid, name, owner in [(1, "Owner", 0), (2, "Brokerage", 1), (3, "IRA", 1), (4, "Positions only", 0)]:
            conn.execute(
                "INSERT INTO profiles (id, name, include_in_owner, display_order) VALUES (?, ?, ?, ?)",
                (pid, name, owner, pid),
            )
        conn.commit()
        conn.close()

    def tearDown(self):
        Path(self.db_path).unlink(missing_ok=True)

    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def seed(self, holdings=(), trades=(), payments=()):
        conn = self.connect()
        for pid, ticker, qty, freq, div in holdings:
            conn.execute(
                "INSERT INTO all_account_info (ticker, profile_id, quantity, div_frequency, div) VALUES (?, ?, ?, ?, ?)",
                (ticker, pid, qty, freq, div),
            )
        for pid, ticker, kind, day, shares in trades:
            conn.execute(
                "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share) "
                "VALUES (?, ?, ?, ?, ?, 10)",
                (ticker, pid, kind, day, shares),
            )
        for pid, ticker, day, amount, *source in payments:
            conn.execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?, ?, ?, ?, ?)",
                (ticker, pid, day, amount, source[0] if source else "schwab_transactions"),
            )
        conn.commit()
        conn.close()

    def check(self, pid):
        conn = self.connect()
        try:
            return records_check.check_portfolio(conn, pid, TODAY, ESTIMATES)
        finally:
            conn.close()


def monthly(pid, ticker, months, day=15, amount=10.0):
    return [(pid, ticker, f"{ym}-{day:02d}", amount) for ym in months]


def month_list(first, last):
    out, year, month = [], *map(int, first.split("-"))
    while f"{year}-{month:02d}" <= last:
        out.append(f"{year}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


class RecordsCheckTest(_Db):
    def test_a_missed_year_shows_as_an_empty_period_and_per_payer_gaps(self):
        paid = month_list("2024-01", "2024-12") + month_list("2026-01", "2026-11")
        self.seed(
            holdings=[(2, "PFFA", 100, "M", 0.15)],
            trades=[(2, "PFFA", "BUY", "2023-12-01", 100)],
            payments=monthly(2, "PFFA", paid),
        )
        report = self.check(2)
        self.assertEqual(
            [(r["from"], r["to"], r["months"], r["likely_missing"]) for r in report["empty_months"]],
            [("2025-01", "2025-12", 12, True)],
        )
        self.assertEqual(
            [(g["ticker"], g["last_before"], g["next_after"], g["missed"]) for g in report["dividend_gaps"]],
            [("PFFA", "2024-12-15", "2026-01-15", 12)],
        )

    def test_a_late_payment_is_not_a_gap(self):
        days = ["2026-06-15", "2026-07-20", "2026-08-14", "2026-09-30", "2026-10-15", "2026-11-14"]
        self.seed(holdings=[(2, "JEPI", 50, "M", 0.4)], payments=[(2, "JEPI", d, 20.0) for d in days])
        report = self.check(2)
        self.assertEqual((report["dividend_gaps"], report["overdue"], report["issues"]), ([], [], 0))

    def test_no_payment_is_owed_while_the_position_was_sold_out(self):
        self.seed(
            holdings=[(2, "SGOV", 45, "M", 0.4)],
            trades=[
                (2, "SGOV", "BUY", "2024-06-03", 90),
                (2, "SGOV", "SELL", "2024-11-04", 90),
                (2, "SGOV", "BUY", "2026-10-26", 45),
            ],
            payments=monthly(2, "SGOV", month_list("2024-07", "2024-11"), day=6) + [(2, "SGOV", "2026-11-04", 8.5)],
        )
        self.assertEqual(self.check(2)["dividend_gaps"], [])

    def test_a_payer_gone_quiet_is_overdue(self):
        self.seed(
            holdings=[(2, "JNJ", 10, "Q", 1.3)],
            payments=[(2, "JNJ", d, 13.0) for d in ("2025-12-16", "2026-03-17", "2026-06-16")],
        )
        overdue = self.check(2)["overdue"]
        self.assertEqual([(o["ticker"], o["last_payment"]) for o in overdue], [("JNJ", "2026-06-16")])

    def test_a_payer_with_no_payments_is_listed_once_held_long_enough(self):
        self.seed(
            holdings=[(2, "STRC", 10, "M", 0.9), (2, "NEWX", 10, "M", 0.2), (2, "BRKB", 5, "", 0)],
            trades=[(2, "STRC", "BUY", "2026-05-04", 10), (2, "NEWX", "BUY", "2026-11-11", 10)],
        )
        report = self.check(2)
        self.assertEqual([(n["ticker"], n["held_since"]) for n in report["never_paid"]], [("STRC", "2026-05-04")])

    def test_estimates_are_listed_and_never_count_as_paid(self):
        self.seed(
            holdings=[(2, "PFFA", 100, "M", 0.15)],
            payments=monthly(2, "PFFA", month_list("2026-06", "2026-10")) + [(2, "PFFA", "2026-11-15", 15.0, "refresh_estimate")],
        )
        report = self.check(2)
        self.assertEqual([(e["ticker"], e["payment_date"]) for e in report["estimates"]], [("PFFA", "2026-11-15")])
        self.assertEqual(report["dividends"], 5)

    def test_quiet_months_are_not_issues(self):
        self.seed(
            holdings=[(2, "VTI", 10, "Q", 3.5)],
            payments=[(2, "VTI", d, 9.0) for d in ("2026-03-27", "2026-06-26", "2026-09-25")],
        )
        report = self.check(2)
        self.assertTrue(report["empty_months"])
        self.assertTrue(all(not r["likely_missing"] for r in report["empty_months"]))
        self.assertEqual(report["issues"], 0)

    def test_a_payment_covering_a_longer_stretch_is_not_a_gap(self):
        # CSWC paid quarterly (three months' worth) before going monthly.
        self.seed(
            holdings=[(2, "CSWC", 100, "M", 0.19)],
            trades=[(2, "CSWC", "BUY", "2025-01-15", 100)],
            payments=[(2, "CSWC", "2025-03-27", 58.0), (2, "CSWC", "2025-06-27", 58.0)]
            + monthly(2, "CSWC", month_list("2025-07", "2026-10"), day=28, amount=19.3),
        )
        self.assertEqual(self.check(2)["dividend_gaps"], [])

    def test_older_history_is_judged_by_the_cadence_it_had(self):
        quarterly = [(2, "QTOM", d, 30.0) for d in ("2024-03-29", "2024-06-28", "2024-09-30", "2024-12-31")]
        self.seed(
            holdings=[(2, "QTOM", 100, "M", 0.1)],
            payments=quarterly + monthly(2, "QTOM", month_list("2025-01", "2026-10"), day=28, amount=10.0),
        )
        self.assertEqual(self.check(2)["dividend_gaps"], [])

    def test_a_payer_now_paying_daily_is_not_held_to_daily(self):
        daily = [(2, "DLYX", f"2026-11-{d:02d}", 1.0) for d in (2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 16, 17)]
        self.seed(
            holdings=[(2, "DLYX", 40, "M", 0.9)],
            payments=monthly(2, "DLYX", month_list("2026-06", "2026-10"), day=28, amount=28.0) + daily,
        )
        self.assertEqual(self.check(2)["dividend_gaps"], [])

    def test_distributions_kept_as_account_activity_count_as_paid_but_are_listed(self):
        self.seed(holdings=[(2, "ROCX", 150, "M", 0.9)], trades=[(2, "ROCX", "BUY", "2026-05-04", 150)])
        conn = self.connect()
        for day, amount in (("2026-06-30", 140.00), ("2026-07-31", 140.00), ("2026-08-31", 140.00),
                            ("2026-09-30", 140.00), ("2026-10-31", 140.00), ("2026-11-14", 140.00)):
            conn.execute(
                "INSERT INTO account_activity (profile_id, activity_date, activity_type, direction, "
                "performance_treatment, amount, currency, ticker, raw_type, dedupe_hash) "
                "VALUES (2, ?, 'DISTRIBUTION', 'IN', 'INCOME', ?, 'USD', 'ROCX', 'Return Of Capital', ?)",
                (day, amount, f"rocx-{day}"),
            )
        conn.commit()
        conn.close()
        report = self.check(2)
        self.assertEqual((report["never_paid"], report["overdue"], report["dividend_gaps"]), ([], [], []))
        self.assertEqual(
            [(o["ticker"], o["payments"], o["total"], o["kinds"]) for o in report["other_distributions"]],
            [("ROCX", 6, 840.0, ["Return Of Capital"])],
        )
        self.assertEqual(report["dividends"], 0)
        self.assertEqual(report["issues"], 1)

    def test_a_biweekly_payer_is_checked(self):
        days = ["2026-09-04", "2026-09-18", "2026-10-02", "2026-11-13"]
        self.seed(holdings=[(2, "BIWK", 100, "BW", 0.1)], payments=[(2, "BIWK", d, 10.0) for d in days])
        self.assertEqual(
            [(g["ticker"], g["last_before"], g["next_after"], g["missed"]) for g in self.check(2)["dividend_gaps"]],
            [("BIWK", "2026-10-02", "2026-11-13", 2)],
        )

    def test_a_positions_only_portfolio_has_no_history_to_check(self):
        self.seed(holdings=[(4, "ENB", 100, "Q", 0.9)])
        report = self.check(4)
        self.assertTrue(report["no_history"])
        self.assertEqual(report["issues"], 0)


class RecordsCheckEndpointTest(_Db):
    def setUp(self):
        super().setUp()
        self._saved = (app_module.get_connection, app_module.app.testing,
                       getattr(app_module.app, "_db_initialized", False), config.DB_PATH)
        config.DB_PATH = self.db_path
        app_module.get_connection = self.connect
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        (app_module.get_connection, app_module.app.testing,
         app_module.app._db_initialized, config.DB_PATH) = self._saved
        super().tearDown()

    def ids(self, query):
        res = self.client.get(f"/api/records-check?{query}")
        self.assertEqual(res.status_code, 200, res.get_json())
        return [p["profile_id"] for p in res.get_json()["portfolios"]]

    def test_scopes(self):
        self.assertEqual(self.ids("profile_id=3"), [3])
        # Owner switched off is an ordinary portfolio of its own.
        self.assertEqual(self.ids("profile_id=1"), [1])
        conn = self.connect()
        conn.execute("UPDATE profiles SET owner_active = 1 WHERE id = 1")
        conn.commit()
        conn.close()
        # Owner rolls up its member accounts, which is where the imports live.
        self.assertEqual(self.ids("profile_id=1"), [2, 3])
        self.assertEqual(self.ids("profile_id=3&scope=all"), [2, 3, 4])
        # A switched-on Owner with no member accounts holds its own records.
        conn = self.connect()
        conn.execute("UPDATE profiles SET include_in_owner = 0")
        conn.commit()
        conn.close()
        self.assertEqual(self.ids("profile_id=3&scope=all"), [1, 2, 3, 4])


if __name__ == "__main__":
    unittest.main()
