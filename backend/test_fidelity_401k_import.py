"""Fidelity NetBenefits (401(k)) history: parsing, fund tickers, and import."""

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import config
import database
from transaction_import import parse_fidelity_positions_xlsx, parse_fidelity_transactions_xlsx

PLAN_HISTORY = """ACME CORP 401(K) PLAN
Date,Investment,Transaction Type,Shares/Unit,Amount ($)
01/15/2026,FID 500 INDEX,CONTRIBUTION,2.5,"500.00"
01/15/2026,FID 500 INDEX,EMPLOYER MATCH,1.25,"250.00"
01/15/2026,VANG TARGET RET 2050 (VFIFX),CONTRIBUTION,10,"500.00"
02/01/2026,FID 500 INDEX,Exchange Out,-1,"-205.00"
02/01/2026,VANG TARGET RET 2050 (VFIFX),Exchange In,4,"205.00"
03/31/2026,FID 500 INDEX,DIVIDEND,0.05,"10.50"
03/31/2026,FID 500 INDEX,RECORDKEEPING FEE,-0.02,"-4.10"
04/10/2026,VANG TARGET RET 2050 (VFIFX),LOAN,-20,"-1,020.00"
04/24/2026,VANG TARGET RET 2050 (VFIFX),LOAN REPAYMENT,2,"102.40"
04/30/2026,FID 500 INDEX,REALIZED G/L,0,"12.00"

Date downloaded 11/26/2026. Information is provided for informational purposes only.
"""


def parse(text=PLAN_HISTORY):
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as handle:
        handle.write(text)
        path = handle.name
    try:
        return parse_fidelity_transactions_xlsx(path, "history.csv")
    finally:
        os.remove(path)


def rows_for(result, investment_key, kind=None):
    return [
        t for t in result["transactions"]
        if t["_investment_key"] == investment_key and (kind is None or t["type"] == kind)
    ]


class Fidelity401kParseTest(unittest.TestCase):
    def setUp(self):
        self.result = parse()

    def test_is_recognized_as_a_plan_history_under_the_fidelity_format(self):
        self.assertEqual(self.result["source_format"], "fidelity_transactions")
        self.assertEqual(self.result["source_variant"], "fidelity_401k")

    def test_units_in_are_buys_and_units_out_are_sells_priced_from_the_amount(self):
        contribution = rows_for(self.result, "FID 500 INDEX", "BUY")[0]
        self.assertEqual((contribution["shares"], contribution["price_per_share"]), (2.5, 200.0))
        exchange_out = rows_for(self.result, "FID 500 INDEX", "SELL")[0]
        self.assertEqual((exchange_out["shares"], exchange_out["price_per_share"]), (1.0, 205.0))
        loan = rows_for(self.result, "VANG TARGET RET 2050 (VFIFX)", "SELL")[0]
        self.assertEqual((loan["shares"], loan["price_per_share"]), (20.0, 51.0))

    def test_a_dividend_row_is_the_payout_and_its_reinvestment(self):
        dividend = rows_for(self.result, "FID 500 INDEX", "DIVIDEND")
        self.assertEqual([d["dividend_amount"] for d in dividend], [10.5])
        drip = [t for t in rows_for(self.result, "FID 500 INDEX", "BUY") if "[DRIP]" in t["notes"]]
        self.assertEqual([(d["shares"], d["price_per_share"]) for d in drip], [(0.05, 210.0)])

    def test_money_crossing_the_plan_boundary_is_account_activity(self):
        activity = [
            (a["activity_type"], a["performance_treatment"], a["amount"], a["raw_type"])
            for a in self.result["account_activity"]
        ]
        self.assertEqual(activity, [
            ("DEPOSIT", "EXTERNAL_FLOW", 500.0, "CONTRIBUTION"),
            ("DEPOSIT", "EXTERNAL_FLOW", 250.0, "EMPLOYER MATCH"),
            ("DEPOSIT", "EXTERNAL_FLOW", 500.0, "CONTRIBUTION"),
            ("FEE", "EXPENSE", -4.1, "RECORDKEEPING FEE"),
            ("WITHDRAWAL", "EXTERNAL_FLOW", -1020.0, "LOAN"),
            ("DEPOSIT", "EXTERNAL_FLOW", 102.4, "LOAN REPAYMENT"),
        ])

    def test_each_cash_flow_names_its_fund_so_a_skip_can_take_it_along(self):
        self.assertEqual(
            [a["_investment_key"] for a in self.result["account_activity"]][:2],
            ["FID 500 INDEX", "FID 500 INDEX"],
        )

    def test_exchanges_between_funds_move_no_money_in_or_out(self):
        self.assertFalse(any("Exchange" in a["raw_type"] for a in self.result["account_activity"]))

    def test_realized_gain_lines_and_footer_text_are_skipped(self):
        self.assertEqual(self.result["summary"]["filtered"], 2)

    def test_each_fund_is_listed_with_any_ticker_its_name_carries(self):
        funds = {i["investment"]: (i["suggested_ticker"], i["rows"]) for i in self.result["investments"]}
        self.assertEqual(funds, {
            # 2 contributions, exchange out, dividend + reinvestment, fee.
            "FID 500 INDEX": (None, 6),
            "VANG TARGET RET 2050 (VFIFX)": ("VFIFX", 4),
        })

    def test_the_downloadable_template_is_a_plan_history(self):
        template = Path(__file__).resolve().parent.parent / "templates" / "fidelity_401k_history_template.csv"
        result = parse(template.read_text(encoding="utf-8"))
        self.assertEqual(result["source_variant"], "fidelity_401k")
        self.assertEqual(
            [(t["type"], t["_investment_key"]) for t in result["transactions"]],
            [
                ("BUY", "FID 500 INDEX"), ("BUY", "FID 500 INDEX"),
                ("BUY", "VANG TARGET RET 2050 (VFIFX)"), ("BUY", "STABLE VALUE FUND"),
                ("SELL", "FID 500 INDEX"), ("BUY", "VANG TARGET RET 2050 (VFIFX)"),
                ("DIVIDEND", "FID 500 INDEX"), ("BUY", "FID 500 INDEX"),
                ("SELL", "VANG TARGET RET 2050 (VFIFX)"),
            ],
        )
        self.assertEqual(
            [(a["activity_type"], a["amount"]) for a in result["account_activity"]],
            [("DEPOSIT", 352.0), ("DEPOSIT", 176.0), ("DEPOSIT", 352.0), ("DEPOSIT", 100.0), ("FEE", -5.7)],
        )

    def test_a_reversed_dividend_comes_back_out_of_income(self):
        result = parse(
            "Date,Investment,Transaction Type,Shares/Unit,Amount ($)\n"
            "03/31/2026,FXAIX,Dividend,0.05,10.50\n"
            "04/02/2026,FXAIX,Dividend,-0.05,-10.50\n"
            "04/03/2026,FXAIX,Dividend,0,-2.00\n"
        )
        self.assertEqual(
            [(t["type"], t["date"], t["dividend_amount"], t["shares"]) for t in result["transactions"]],
            [
                ("DIVIDEND", "2026-03-31", 10.5, None), ("BUY", "2026-03-31", None, 0.05),
                ("DIVIDEND", "2026-04-02", -10.5, None), ("SELL", "2026-04-02", None, 0.05),
                ("DIVIDEND", "2026-04-03", -2.0, None),
            ],
        )
        self.assertEqual(result["account_activity"], [])

    def test_loan_interest_is_a_repayment_not_fund_income(self):
        result = parse(
            "Date,Investment,Transaction Type,Shares/Unit,Amount ($)\n"
            "05/01/2026,FXAIX,LOAN INTEREST,0.1,20.00\n"
        )
        self.assertEqual([t["type"] for t in result["transactions"]], ["BUY"])
        self.assertEqual(result["investments"][0]["suggested_ticker"], "FXAIX")

    def test_the_positions_step_points_a_plan_history_to_transactions(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as handle:
            handle.write(PLAN_HISTORY)
            path = handle.name
        try:
            with self.assertRaisesRegex(ValueError, r"401\(k\) transaction history.*Fidelity \(Transactions\)"):
                parse_fidelity_positions_xlsx(path, "history.csv")
        finally:
            os.remove(path)

    def test_a_brokerage_history_still_uses_the_brokerage_parser(self):
        result = parse(
            "Run Date,Action,Symbol,Description,Type,Price ($),Quantity,Commission ($),Fees ($),Amount ($)\n"
            "01/02/2026,YOU BOUGHT SCHD,SCHD,SCHWAB US DIV,Cash,25.00,4,,,-100.00\n"
        )
        self.assertNotIn("source_variant", result)
        self.assertEqual(result["transactions"][0]["ticker"], "SCHD")


class Fidelity401kImportTest(unittest.TestCase):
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
            "VALUES (2, 'Fidelity 401k', 'fidelity', 1, 2)"
        )
        conn.commit()
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        self._orig_db_path = config.DB_PATH
        config.DB_PATH = self.db_path
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        app_module.get_connection = self._orig_get_connection
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        config.DB_PATH = self._orig_db_path
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _post(self, endpoint, **fields):
        data = {
            "file": (io.BytesIO(PLAN_HISTORY.encode("utf-8")), "history.csv"),
            "format": "fidelity_transactions",
        }
        data.update(fields)
        return self.client.post(
            f"{endpoint}?profile_id=2", data=data, content_type="multipart/form-data",
        )

    def _saved_tickers(self):
        conn = self._get_connection()
        try:
            return app_module._load_401k_investment_tickers(conn)
        finally:
            conn.close()

    def _imported(self):
        conn = self._get_connection()
        try:
            trades = conn.execute(
                "SELECT ticker FROM transactions "
                "WHERE profile_id = 2 AND transaction_type IN ('BUY', 'SELL') ORDER BY id"
            ).fetchall()
            activity = conn.execute(
                "SELECT activity_type FROM account_activity WHERE profile_id = 2 ORDER BY id"
            ).fetchall()
        finally:
            conn.close()
        return [row["ticker"] for row in trades], sorted(row["activity_type"] for row in activity)

    def test_preview_lists_funds_and_which_will_be_skipped(self):
        response = self._post("/api/import/transactions/preview")
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        data = response.get_json()
        self.assertEqual(data["skipped_investments"], ["FID 500 INDEX"])
        self.assertEqual(data["skipped_rows"], 6)
        vfifx = next(i for i in data["investments"] if i["key"].startswith("VANG"))
        self.assertEqual((vfifx["ticker"], vfifx["ticker_source"], vfifx["skipped"]), ("VFIFX", "name", False))

    def test_a_fund_without_a_ticker_is_skipped_with_its_cash_flows(self):
        response = self._post("/api/import/transactions")
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        trades, activity = self._imported()
        # Only VFIFX: contribution, exchange in, loan, loan repayment.
        self.assertEqual(trades, ["VFIFX"] * 4)
        # FID 500 INDEX's contributions and recordkeeping fee went with it.
        self.assertEqual(activity, ["DEPOSIT", "DEPOSIT", "WITHDRAWAL"])

    def test_clearing_a_ticker_skips_the_fund_now_and_next_time(self):
        response = self._post(
            "/api/import/transactions",
            investment_tickers=json.dumps({
                "FID 500 INDEX": "FXAIX",
                "VANG TARGET RET 2050 (VFIFX)": "",
            }),
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        trades, _ = self._imported()
        self.assertEqual(set(trades), {"FXAIX"})
        self.assertEqual(
            self._saved_tickers(),
            {"FID 500 INDEX": "FXAIX", "VANG TARGET RET 2050 (VFIFX)": ""},
        )

        preview = self._post("/api/import/transactions/preview").get_json()
        self.assertEqual(preview["skipped_investments"], ["VANG TARGET RET 2050 (VFIFX)"])
        vfifx = next(i for i in preview["investments"] if i["key"].startswith("VANG"))
        self.assertEqual((vfifx["ticker"], vfifx["ticker_source"]), (None, "saved"))

    def test_skipping_every_fund_is_refused(self):
        response = self._post(
            "/api/import/transactions",
            investment_tickers=json.dumps({"VANG TARGET RET 2050 (VFIFX)": ""}),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("nothing to import", response.get_json()["error"])

    def test_an_invalid_ticker_is_refused(self):
        response = self._post(
            "/api/import/transactions",
            investment_tickers=json.dumps({"FID 500 INDEX": "not a ticker"}),
        )
        self.assertEqual(response.status_code, 400)

    def test_import_uses_the_entered_tickers_and_remembers_them(self):
        response = self._post(
            "/api/import/transactions",
            investment_tickers=json.dumps({"fid 500  index": "fxaix"}),
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))

        conn = self._get_connection()
        try:
            trades = conn.execute(
                "SELECT ticker, transaction_type, shares FROM transactions "
                "WHERE profile_id = 2 AND transaction_type IN ('BUY', 'SELL') ORDER BY id"
            ).fetchall()
            activity = conn.execute(
                "SELECT activity_type FROM account_activity WHERE profile_id = 2 ORDER BY id"
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual({row["ticker"] for row in trades}, {"FXAIX", "VFIFX"})
        # FXAIX: 2 contributions, exchange out, reinvestment, fee. VFIFX:
        # contribution, exchange in, loan, loan repayment.
        self.assertEqual(len(trades), 9)
        self.assertEqual(
            sorted(row["activity_type"] for row in activity),
            ["DEPOSIT", "DEPOSIT", "DEPOSIT", "DEPOSIT", "FEE", "WITHDRAWAL"],
        )
        self.assertEqual(self._saved_tickers(), {"FID 500 INDEX": "FXAIX"})

        # The next file from the plan needs no typing.
        preview = self._post("/api/import/transactions/preview").get_json()
        self.assertEqual(preview["skipped_investments"], [])
        fid = next(i for i in preview["investments"] if i["key"] == "FID 500 INDEX")
        self.assertEqual((fid["ticker"], fid["ticker_source"]), ("FXAIX", "saved"))


if __name__ == "__main__":
    unittest.main()
