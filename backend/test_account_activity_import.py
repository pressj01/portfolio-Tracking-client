"""Account-level broker activity recorded for whole-account performance."""

import datetime
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import config
import database


SCHWAB_CASH_ACTIVITY = "\n".join([
    "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
    '04/01/2026,MoneyLink Transfer,,"Tfr BANK OF AMERICA, JANE DOE",,,,"$5,000.00"',
    "04/02/2026,Service Fee,,Account maintenance fee,,,,-$5.00",
    "04/03/2026,Wire Sent,,JANE DOE DISBURSED,,,,-$1000.00",
]).encode("utf-8")


class AccountActivityImportEndpointTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
            "VALUES (1, 'Owner', '', 1, 1), (2, 'Schwab Brokerage', 'schwab', 1, 2)"
        )
        conn.commit()
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_backup = app_module._create_import_backup
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        self._orig_db_path = config.DB_PATH
        config.DB_PATH = self.db_path
        app_module.get_connection = self._get_connection
        app_module._create_import_backup = lambda profile_id=None: None
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        app_module.get_connection = self._orig_get_connection
        app_module._create_import_backup = self._orig_backup
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        config.DB_PATH = self._orig_db_path
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _import(self):
        data = {
            "file": (io.BytesIO(SCHWAB_CASH_ACTIVITY), "Schwab_Transactions.csv"),
            "format": "schwab_transactions",
        }
        response = self.client.post(
            "/api/import/transactions?profile_id=2",
            data=data,
            content_type="multipart/form-data",
        )
        payload = response.get_json()
        self.assertEqual(response.status_code, 200, payload)
        return payload

    def test_resolve_schwab_and_remember_only_for_selected_member(self):
        csv = (b"Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount\n"
               b"09/03/2026,Futures MM Sweep,,Sweep to Futures,,,,-$42.00\n"
               b"09/04/2026,Dist Rights Trans,,New rights,30,,,\n")
        def upload(contents):
            response = self.client.post("/api/import/transactions?profile_id=2", data={
                "file": (io.BytesIO(contents), "Schwab_Transactions.csv"), "format": "schwab_transactions"})
            self.assertEqual(response.status_code, 200, response.get_json())
        upload(csv)
        conn = self._get_connection()
        conn.execute("UPDATE profiles SET owner_active=1 WHERE id=1")
        conn.commit()
        rows = conn.execute("SELECT * FROM account_activity ORDER BY activity_date").fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["performance_treatment"], "REVIEW")
        self.assertEqual(rows[1]["activity_type"], "CORPORATE_ACTION")
        self.assertEqual(rows[1]["performance_treatment"], "NEUTRAL")
        url = f"/api/account-activity/{rows[0]['id']}/review?profile_id=1"
        payload = dict(profile_id=2, classification="external", remember=True)
        self.assertEqual(self.client.post(url, json={**payload, "profile_id": 999}).status_code, 403)
        self.assertEqual(self.client.post(url, json={**payload, "classification": "corporate"}).status_code, 400)
        self.assertEqual(self.client.post(url, json=payload).status_code, 200)
        self.assertEqual(self.client.post(url, json=payload).status_code, 409)
        upload(csv + b"09/05/2026,Futures MM Sweep,,Sweep from Futures,,,,$12.00\n")
        rows = conn.execute("SELECT * FROM account_activity ORDER BY activity_date").fetchall()
        self.assertEqual(len(rows), 3)
        self.assertIsNotNone(rows[0]["reviewed_at"])
        self.assertEqual([(r["direction"],r["performance_treatment"]) for r in rows],
                         [("OUT","EXTERNAL_FLOW"),("NONE","NEUTRAL"),("IN","EXTERNAL_FLOW")])
        self.assertEqual(conn.execute("SELECT futures_sweep_treatment FROM profiles WHERE id=1").fetchone()[0], "REVIEW")
        self.assertEqual(conn.execute("SELECT count(*) FROM transactions").fetchone()[0], 0)
        conn.close()

    def test_import_records_each_signed_flow_once(self):
        first = self._import()
        second = self._import()

        self.assertEqual(first["account_activity_inserted"], 3)
        self.assertEqual(second["account_activity_inserted"], 0)
        self.assertEqual(second["account_activity_duplicates_skipped"], 3)
        self.assertIn("Nothing new to import", second["message"])

        conn = self._get_connection()
        try:
            rows = [
                tuple(row) for row in conn.execute(
                    "SELECT activity_date, activity_type, performance_treatment, base_amount "
                    "FROM account_activity WHERE profile_id = 2 ORDER BY activity_date"
                ).fetchall()
            ]
            owner_rows = conn.execute(
                "SELECT COUNT(*) FROM account_activity WHERE profile_id = 1"
            ).fetchone()[0]
        finally:
            conn.close()

        self.assertEqual(rows, [
            ("2026-04-01", "TRANSFER_IN", "EXTERNAL_FLOW", 5000.0),
            ("2026-04-02", "FEE", "EXPENSE", -5.0),
            ("2026-04-03", "WITHDRAWAL", "EXTERNAL_FLOW", -1000.0),
        ])
        self.assertEqual(owner_rows, 0)

    def test_only_files_that_carry_account_activity_record_coverage(self):
        # A dividends-only export is silent about deposits because it filtered
        # them out; its span must not read as "no deposits happened".
        dividends_only = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            "03/02/2026,Cash Dividend,SCHD,SCHWAB US DIVIDEND EQUITY ETF,,,,$12.00",
        ]).encode("utf-8")
        response = self.client.post(
            "/api/import/transactions?profile_id=2",
            data={"file": (io.BytesIO(dividends_only), "Divs.csv"), "format": "schwab_transactions"},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self._import()

        conn = self._get_connection()
        try:
            spans = [
                tuple(row) for row in conn.execute(
                    "SELECT start_date, end_date FROM account_activity_coverage WHERE profile_id = 2"
                ).fetchall()
            ]
        finally:
            conn.close()
        self.assertEqual(spans, [("2026-04-01", "2026-04-03")])

    def test_qualified_stock_dividends_reach_confirmed_distribution_history(self):
        conn = self._get_connection()
        try:
            for ticker, payment_date, estimate in [("CVS", "2026-02-03", 13.30), ("JNJ", "2026-03-11", 60), ("MO", "2026-01-10", 90)]:
                conn.execute("INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, current_price, current_value, div_frequency, import_date) VALUES (?, 2, 20, 100, 2000, 100, 2000, 'Q', '2026-04-01')", (ticker,))
                conn.execute("INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?, 2, ?, ?, 'refresh_estimate')", (ticker, payment_date, estimate))
            conn.commit()
        finally:
            conn.close()

        content = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            "01/09/2026,Qual Div Reinvest,MO,ALTRIA GROUP,,,,$92.59",
            "02/02/2026,Qualified Dividend,CVS,CVS HEALTH CORP,,,,$13.30",
            "03/10/2026,Qual Div Reinvest,JNJ,JOHNSON & JOHNSON,,,,$63.62",
            "03/10/2026,Reinvest Shares,JNJ,JOHNSON & JOHNSON,0.2608,243.94,0,-63.62",
        ]).encode("utf-8")

        def import_file():
            response = self.client.post("/api/import/transactions?profile_id=2", data={
                "file": (io.BytesIO(content), "Schwab_Qualified_Transactions.csv"), "format": "schwab_transactions",
            }, content_type="multipart/form-data")
            self.assertEqual(response.status_code, 200, response.get_json())
            return response.get_json()

        import_file()
        import_file()  # safe to re-import previously processed statements
        conn = self._get_connection()
        try:
            rows = [tuple(row) for row in conn.execute(
                "SELECT ticker, payment_date, amount, source FROM dividend_payments WHERE profile_id=2 ORDER BY ticker"
            )]
            buys = conn.execute("SELECT COUNT(*) FROM transactions WHERE profile_id=2 AND ticker='JNJ' AND transaction_type='BUY'").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(rows, [
            ("CVS", "2026-02-02", 13.30, "schwab_transactions"),
            ("JNJ", "2026-03-10", 63.62, "schwab_transactions"),
            ("MO", "2026-01-09", 92.59, "schwab_transactions"),
        ])
        self.assertEqual(buys, 1)
        result = self.client.get("/api/portfolio-distributions?profile_id=2&year=2026")
        self.assertEqual(result.status_code, 200)
        history = {row["ticker"]: row for row in result.get_json()["rows"]}
        for ticker, month, amount in [("CVS", 1, 13.30), ("JNJ", 2, 63.62), ("MO", 0, 92.59)]:
            self.assertEqual(history[ticker]["actual"][month], amount)
            self.assertEqual(sum(value or 0 for value in history[ticker]["estimated"]), 0)

    def _call(self, method, url, body=None):
        response = getattr(self.client, method)(url, json=body)
        return response.status_code, response.get_json()

    def test_hand_entries_list_delete_and_guard(self):
        deposit = {"kind": "deposit", "date": "2026-04-01", "amount": "5,000", "note": "From checking"}
        self.assertEqual(self._call("post", "/api/account-activity?profile_id=2", deposit)[0], 200)
        # The same money on the same day again is refused unless confirmed.
        status, payload = self._call("post", "/api/account-activity?profile_id=2", deposit)
        self.assertEqual((status, payload.get("duplicate")), (409, True))
        status, _ = self._call("post", "/api/account-activity?profile_id=2", {**deposit, "allow_duplicate": True})
        self.assertEqual(status, 200)
        status, _ = self._call("post", "/api/account-activity?profile_id=2", {
            "kind": "transfer_in", "date": "2026-04-02", "ticker": "SCHD",
        })
        self.assertEqual(status, 400)
        status, added = self._call("post", "/api/account-activity?profile_id=2", {
            "kind": "transfer_out", "date": "2026-04-02", "ticker": "jepi", "quantity": 5,
        })
        self.assertEqual(status, 200)
        status, _ = self._call("post", "/api/account-activity/coverage?profile_id=2", {
            "start_date": "2026-04-01", "end_date": "2026-04-30",
        })
        self.assertEqual(status, 200)
        # Owner is a rollup here; writes must name the real account.
        status, _ = self._call("post", "/api/account-activity?profile_id=1", deposit)
        self.assertEqual(status, 400)

        status, listing = self._call("get", "/api/account-activity?profile_id=2")
        self.assertEqual(status, 200)
        self.assertTrue(listing["editable"])
        self.assertEqual(
            sorted((row["activity_type"], row["base_amount"], row["ticker"]) for row in listing["flows"]),
            [("DEPOSIT", 5000.0, None), ("DEPOSIT", 5000.0, None), ("SECURITY_TRANSFER_OUT", None, "JEPI")],
        )
        self.assertEqual(
            [(run["start_date"], run["end_date"]) for run in listing["covered_runs"]],
            [("2026-04-01", "2026-04-30")],
        )

        self.assertEqual(self._call("delete", f"/api/account-activity/{added['id']}?profile_id=2")[0], 200)
        self.assertEqual(self._call("delete", f"/api/account-activity/{added['id']}?profile_id=2")[0], 404)
        coverage_id = listing["coverage"][0]["id"]
        self.assertEqual(
            self._call("delete", f"/api/account-activity/coverage/{coverage_id}?profile_id=2")[0], 200,
        )

    def test_hand_entered_deposit_and_later_broker_import_stay_one_flow(self):
        self._call("post", "/api/account-activity?profile_id=2", {
            "kind": "deposit", "date": "2026-04-01", "amount": 5000,
        })

        payload = self._import()

        self.assertEqual(payload["account_activity_inserted"], 2)
        self.assertEqual(payload["account_activity_duplicates_skipped"], 1)

    def test_export_workbook_round_trips_activity_and_completed_periods(self):
        import openpyxl

        self._import()
        self._call("post", "/api/account-activity/coverage?profile_id=2", {
            "start_date": "2026-03-01", "end_date": "2026-03-31",
        })
        response = self.client.get("/api/export/holdings-transactions?profile_id=2")
        self.assertEqual(response.status_code, 200)
        workbook_bytes = response.data
        wb = openpyxl.load_workbook(io.BytesIO(workbook_bytes), read_only=True)
        try:
            self.assertIn("Account Activity", wb.sheetnames)
            self.assertIn("Activity Coverage", wb.sheetnames)
        finally:
            wb.close()

        conn = self._get_connection()
        try:
            conn.execute("DELETE FROM account_activity")
            conn.execute("DELETE FROM account_activity_coverage")
            conn.commit()
        finally:
            conn.close()

        restored = self.client.post(
            "/api/import/transactions?profile_id=2",
            data={
                "file": (io.BytesIO(workbook_bytes), "portfolio_with_transactions.xlsx"),
                "format": "portfolio_export",
                "export_scope": "transactions",
            },
            content_type="multipart/form-data",
        )
        payload = restored.get_json()
        self.assertEqual(restored.status_code, 200, payload)
        self.assertEqual(payload["account_activity_inserted"], 3)

        conn = self._get_connection()
        try:
            flows = [
                tuple(row) for row in conn.execute(
                    "SELECT activity_date, activity_type, base_amount FROM account_activity "
                    "WHERE profile_id = 2 ORDER BY activity_date"
                ).fetchall()
            ]
            spans = [
                tuple(row) for row in conn.execute(
                    "SELECT start_date, end_date FROM account_activity_coverage "
                    "WHERE profile_id = 2 ORDER BY start_date"
                ).fetchall()
            ]
        finally:
            conn.close()
        self.assertEqual(flows, [
            ("2026-04-01", "TRANSFER_IN", 5000.0),
            ("2026-04-02", "FEE", -5.0),
            ("2026-04-03", "WITHDRAWAL", -1000.0),
        ])
        self.assertEqual(spans, [("2026-03-01", "2026-03-31"), ("2026-04-01", "2026-04-03")])


class AccountAlphaEndpointTest(unittest.TestCase):
    """Account alpha from recorded values and imported flows, end to end."""

    END = datetime.date(2026, 8, 28)

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
            "VALUES (1, 'Owner', '', 0, 1), (2, 'Plain', 'schwab', 0, 2), "
            "(3, 'With Deposit', 'schwab', 0, 3)"
        )
        conn.commit()
        conn.close()

        days = [
            d.date() for d in pd.bdate_range(end=self.END, periods=120)
            if app_module.is_nyse_trading_day(d.date())
        ][-80:]
        rng = np.random.default_rng(7)
        spy_r = rng.normal(0.0004, 0.01, len(days) - 1)
        qqq_r = 0.6 * spy_r + rng.normal(0, 0.008, len(days) - 1)
        acct_r = 0.8 * spy_r + 0.0003 + rng.normal(0, 0.002, len(days) - 1)
        grow = lambda r: np.concatenate([[1.0], np.cumprod(1 + r)])  # noqa: E731
        index = pd.DatetimeIndex(days)
        self.days = days
        self.spy = pd.Series(400 * grow(spy_r), index=index)
        self.qqq = pd.Series(350 * grow(qqq_r), index=index)
        self.nav = pd.Series(100_000 * grow(acct_r), index=index)

        self.download_calls = 0

        def fake_download(tickers, **kwargs):
            self.download_calls += 1
            frame = pd.DataFrame({"SPY": self.spy, "QQQ": self.qqq})
            wanted = [t for t in tickers if t in frame.columns]
            return pd.concat({"Close": frame[wanted]}, axis=1)

        self._orig = (
            app_module.get_connection, app_module._chunked_yf_download,
            app_module.app.testing, getattr(app_module.app, "_db_initialized", False),
            config.DB_PATH,
        )
        config.DB_PATH = self.db_path
        app_module.get_connection = self._get_connection
        app_module._chunked_yf_download = fake_download
        app_module.app.testing = True
        app_module.app._db_initialized = True
        app_module._ACCOUNT_ALPHA_CACHE.clear()
        self.client = app_module.app.test_client()

    def tearDown(self):
        (
            app_module.get_connection, app_module._chunked_yf_download,
            app_module.app.testing, app_module.app._db_initialized, config.DB_PATH,
        ) = self._orig
        app_module._ACCOUNT_ALPHA_CACHE.clear()
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _seed(self, profile_id, values, flows=(), covered=True):
        conn = self._get_connection()
        try:
            conn.executemany(
                "INSERT INTO portfolio_nav (profile_id, nav_date, total_value, source) VALUES (?, ?, ?, 'close')",
                [(profile_id, day.isoformat(), float(value)) for day, value in zip(self.days, values)],
            )
            for n, (day, amount) in enumerate(flows):
                conn.execute(
                    """INSERT INTO account_activity
                       (profile_id, activity_date, activity_type, direction, performance_treatment,
                        amount, base_amount, currency, dedupe_hash)
                       VALUES (?, ?, 'DEPOSIT', 'IN', 'EXTERNAL_FLOW', ?, ?, 'USD', ?)""",
                    (profile_id, day.isoformat(), amount, amount, f"test-{profile_id}-{n}"),
                )
            if covered:
                conn.execute(
                    "INSERT INTO account_activity_coverage (profile_id, start_date, end_date, source_format) "
                    "VALUES (?, ?, ?, 'schwab_transactions')",
                    (profile_id, self.days[0].isoformat(), self.days[-1].isoformat()),
                )
            conn.commit()
        finally:
            conn.close()

    def test_opportunity_matches_external_flows_and_handles_missing_benchmark(self):
        self._seed(2, self.nav.values, flows=[(self.days[10], 500)])
        app_module._chunked_yf_download = lambda *a, **kw: pd.DataFrame({
            ("Close", "SPY"): self.spy * 0 + 100,
            ("Dividends", "SPY"): self.spy * 0,
        })
        path = (f"/api/total-return/opportunity?profile_id=2&period=custom"
                f"&start_date={self.days[0]}&end_date={self.days[-1]}")
        data = self.client.get(path).get_json()
        self.assertTrue(data["available"], data)
        self.assertEqual(data["alternatives"]["SPY"]["ending"], 100500)
        self.assertIn("error", data["alternatives"]["SCHD"])
        self.assertIn("error", data["alternatives"]["Blend"])
        self.assertEqual(data["net"], 500)
        self.assertIsNone(data["account"]["income"])
        self.assertEqual(self.client.get(path + "&spy=101").status_code, 400)

    def test_opportunity_custom_allocations_and_cash_distributions(self):
        self._seed(2, self.nav.values)
        path = (f"/api/total-return/opportunity?profile_id=2&period=custom"
                f"&start_date={self.days[0]}&end_date={self.days[-1]}")
        for invalid in ("A:6000&fund=B:3000", "A:5000&fund=a:5000", "A:-1", "A!:10000",
                        "A:10001", "A:100.0", ":10000", "A:10000" + "&fund=B:0" * 20):
            self.assertEqual(self.client.get(path + "&fund=" + invalid).status_code, 400)
        self.assertEqual(self.download_calls, 0)
        prices = {}
        for i, ticker in enumerate(("SCHD", "JEPI", "JEPQ", "VOO")):
            prices["Close", ticker] = self.spy * 0 + 100
            prices["Dividends", ticker] = self.spy * 0
            prices["Dividends", ticker].iloc[-1] = i + 1
        app_module._chunked_yf_download = lambda *a, **kw: pd.DataFrame(prices)
        data = self.client.get(path + "&fund=SCHD:3000&fund=JEPI:2500&fund=JEPQ:2500&fund=VOO:2000").get_json()
        rows = data["alternatives"]
        self.assertEqual(set(rows), {"SCHD", "JEPI", "JEPQ", "VOO", "Blend"})
        self.assertEqual(rows["Blend"]["income"], 2350)
        self.assertEqual(rows["Blend"]["ending"], 102350)
        self.assertEqual(rows["VOO"]["ending"], 104000)
        missing = self.client.get(path + "&fund=VOO:10000&fund=XYZ:0").get_json()["alternatives"]
        self.assertIn("error", missing["XYZ"])
        self.assertEqual(missing["Blend"], missing["VOO"])
        app_module._chunked_yf_download = lambda *a, **kw: pd.DataFrame({
            "Close": self.spy * 0 + 100, "Dividends": self.spy * 0})
        single = self.client.get(path + "&fund=VOO:10000").get_json()["alternatives"]
        self.assertEqual(single["VOO"]["ending"], 100000)

    def test_attribution_adds_up_and_keeps_each_source_on_its_own_line(self):
        self._seed(2, self.nav.values, flows=[(self.days[10], 500)])
        conn = self._get_connection()
        try:
            rows = [
                # day index, raw type, treatment, amount
                (20, "Tax Withholding", "EXTERNAL_FLOW", -30.0),
                (25, "withholding", "EXPENSE", -5.0),
                (30, "Service Fee", "EXPENSE", -12.0),
                (35, "Bank Interest", "INCOME", 4.0),
                (36, "Dividend", "INCOME", 9.0),  # counted from the dividend ledger instead
                (0, "Bank Interest", "INCOME", 99.0),  # on the first day: before the window opens
            ]
            for n, (i, raw_type, treatment, amount) in enumerate(rows):
                conn.execute(
                    """INSERT INTO account_activity
                       (profile_id, activity_date, activity_type, direction, performance_treatment,
                        amount, base_amount, currency, raw_type, dedupe_hash)
                       VALUES (2, ?, 'OTHER', ?, ?, ?, ?, 'USD', ?, ?)""",
                    (self.days[i].isoformat(), "OUT" if amount < 0 else "IN", treatment, amount, amount,
                     raw_type, f"attr-{n}"))
            conn.executemany(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?, 2, ?, ?, ?)",
                [("ABC", self.days[40].isoformat(), 75.0, "schwab"),
                 ("ABC", self.days[50].isoformat(), 60.0, "estimate")])  # an estimate is not received
            conn.commit()
        finally:
            conn.close()
        path = (f"/api/total-return/attribution?profile_id=2&period=custom"
                f"&start_date={self.days[0]}&end_date={self.days[-1]}")
        data = self.client.get(path).get_json()
        self.assertTrue(data["available"], data)
        lines = {line["key"]: line["amount"] for line in data["lines"]}
        self.assertEqual(lines["deposits"], 500)
        self.assertEqual(lines["withdrawals"], 0, "withheld tax is not a withdrawal")
        self.assertEqual(lines["taxes"], -35)
        self.assertEqual(lines["fees"], -12)
        self.assertEqual(lines["interest"], 4)
        self.assertEqual(lines["distributions"], 75)
        self.assertEqual(lines["options"], 0)
        self.assertAlmostEqual(data["beginning"], round(self.nav.iloc[0], 2), places=2)
        self.assertAlmostEqual(data["ending"], round(self.nav.iloc[-1], 2), places=2)
        self.assertAlmostEqual(data["beginning"] + sum(lines.values()), data["ending"], places=1)
        self.assertAlmostEqual(lines["market"], data["ending"] - data["beginning"] - 500 + 30 + 5 + 12 - 4 - 75,
                               places=1)
        self.assertAlmostEqual(data["investment_result"], data["change"] - 500, places=1)

    def test_attribution_needs_imported_history(self):
        self._seed(2, self.nav.values, covered=False)
        data = self.client.get(
            f"/api/total-return/attribution?profile_id=2&period=custom"
            f"&start_date={self.days[0]}&end_date={self.days[-1]}").get_json()
        self.assertFalse(data["available"])
        self.assertEqual(data["reason"], "no_activity_history")

    def _alpha(self, profile_id):
        response = self.client.get(
            f"/api/account-alpha?profile_id={profile_id}&period=custom"
            f"&start_date={self.days[0].isoformat()}&end_date={self.days[-1].isoformat()}"
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_alpha_is_the_shared_regression_and_a_recorded_deposit_changes_nothing(self):
        self._seed(2, self.nav.values)
        # Same investment performance, plus $20k deposited on day 30 that then
        # grows with the account. Recorded as a flow, it must not read as return.
        deposit_day = self.days[30]
        growth = self.nav / self.nav.iloc[30]
        with_deposit = self.nav + (growth * 20_000).where(self.nav.index >= pd.Timestamp(deposit_day), 0)
        self._seed(3, with_deposit.values, flows=[(deposit_day, 20_000.0)])

        plain = self._alpha(2)
        deposited = self._alpha(3)

        expected = app_module._risk_profile(
            self.nav / self.nav.iloc[0], [("SPY", self.spy), ("QQQ", self.qqq)],
        )
        self.assertTrue(plain["available"], plain)
        self.assertEqual(plain["benchmark"], expected["beta_benchmark"])
        self.assertAlmostEqual(plain["alpha"], expected["alpha"], places=6)
        self.assertEqual(plain["observations"], len(self.days) - 1)
        self.assertAlmostEqual(deposited["alpha"], plain["alpha"], places=6)
        self.assertEqual(deposited["external_flow_count"], 1)

    def test_hidden_without_an_imported_activity_history(self):
        self._seed(2, self.nav.values, covered=False)

        payload = self._alpha(2)

        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "no_activity_history")
        self.assertEqual(self.download_calls, 0)

    def test_an_unrecorded_transfer_hides_the_number(self):
        jumped = self.nav.copy()
        jumped.iloc[40:] *= 1.6   # $60k arrives with no flow on file
        self._seed(2, jumped.values)

        payload = self._alpha(2)

        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "unexplained_jump")
        self.assertIn(self.days[40].isoformat(), payload["message"])


if __name__ == "__main__":
    unittest.main()
