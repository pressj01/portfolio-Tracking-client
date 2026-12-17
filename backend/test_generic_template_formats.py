"""The generic templates download as Excel (default) or CSV, and both import."""
import csv
import io
import os
import tempfile
import unittest

import pandas as pd

import app as app_module
from routes.imports import _read_generic_positions_csv
from transaction_import import parse_generic_transactions

TEMPLATES = os.path.join(os.path.dirname(__file__), "..", "templates")


def _write_temp(data, suffix):
    fh = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    fh.write(data)
    fh.close()
    return fh.name


class GenericTemplateFormatTest(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.paths = []

    def tearDown(self):
        for path in self.paths:
            try:
                os.remove(path)
            except OSError:
                pass

    def _download(self, route):
        response = self.client.get(route)
        try:
            if response.status_code != 200:
                self.fail(f"{route}: {response.status_code} {response.data[:300]!r}")
            return response.headers, response.data
        finally:
            response.close()

    def _temp(self, data, suffix):
        path = _write_temp(data, suffix)
        self.paths.append(path)
        return path

    def test_excel_is_the_default_download(self):
        for route, name in [
            ("/api/template/download", "generic_positions_template.xlsx"),
            ("/api/template/generic-transactions-download", "generic_transactions_template.xlsx"),
        ]:
            with self.subTest(route=route):
                headers, data = self._download(route)
                self.assertIn(name, headers.get("Content-Disposition", ""))
                self.assertTrue(data.startswith(b"PK"), "an .xlsx file is a zip archive")

    def test_csv_downloads_carry_the_excel_headers_and_sample_rows(self):
        for route, xlsx, sheet, name in [
            ("/api/template/download?format=csv", "portfolio_upload_template.xlsx",
             "Portfolio", "generic_positions_template.csv"),
            ("/api/template/generic-transactions-download?format=csv", "generic_transactions_template.xlsx",
             "Transactions", "generic_transactions_template.csv"),
        ]:
            with self.subTest(route=route):
                headers, data = self._download(route)
                self.assertIn(name, headers.get("Content-Disposition", ""))
                self.assertTrue(headers.get("Content-Type", "").startswith("text/csv"))
                rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
                expected = pd.read_excel(os.path.join(TEMPLATES, xlsx), sheet_name=sheet, engine="openpyxl")
                self.assertEqual(rows[0], [str(c) for c in expected.columns])
                self.assertEqual(len(rows) - 1, len(expected.dropna(how="all")))

    def test_positions_csv_reads_like_the_excel_template(self):
        _, data = self._download("/api/template/download?format=csv")
        from_csv = _read_generic_positions_csv(self._temp(data, ".csv"))
        from_xlsx = pd.read_excel(os.path.join(TEMPLATES, "portfolio_upload_template.xlsx"), engine="openpyxl")
        self.assertEqual(list(from_csv.columns), list(from_xlsx.columns))
        self.assertEqual(list(from_csv["Ticker"]), list(from_xlsx["Ticker"]))
        self.assertEqual(list(from_csv["Shares"]), list(from_xlsx["Shares"]))
        self.assertTrue(pd.api.types.is_numeric_dtype(from_csv["Price Paid"]))

    def test_positions_csv_keeps_tickers_pandas_would_read_as_blank_or_boolean(self):
        path = self._temp(b"Ticker,Shares\nNA,10\nTRUE,5\nSCHD,2.5\n", ".csv")
        df = _read_generic_positions_csv(path)
        self.assertEqual(list(df["Ticker"]), ["NA", "TRUE", "SCHD"])
        self.assertEqual(list(df["Shares"]), [10, 5, 2.5])

    def test_transactions_csv_parses_the_same_as_the_excel_template(self):
        _, data = self._download("/api/template/generic-transactions-download?format=csv")
        csv_path = self._temp(data, ".csv")
        xlsx_path = os.path.join(TEMPLATES, "generic_transactions_template.xlsx")
        from_csv = parse_generic_transactions(csv_path, "generic_transactions_template.csv")
        from_xlsx = parse_generic_transactions(xlsx_path, "generic_transactions_template.xlsx")
        self.assertEqual(from_csv["summary"], from_xlsx["summary"])
        self.assertEqual(len(from_csv["transactions"]), len(from_xlsx["transactions"]))

    def test_the_two_templates_download_under_different_names(self):
        names = set()
        for route in (
            "/api/template/download", "/api/template/download?format=csv",
            "/api/template/generic-transactions-download",
            "/api/template/generic-transactions-download?format=csv",
        ):
            headers, _ = self._download(route)
            names.add(headers.get("Content-Disposition", "").split("filename=")[-1])
        self.assertEqual(names, {
            "generic_positions_template.xlsx", "generic_positions_template.csv",
            "generic_transactions_template.xlsx", "generic_transactions_template.csv",
        })

    def test_column_guide_covers_every_column_in_the_csv(self):
        for kind, route in (
            ("positions", "/api/template/download?format=csv"),
            ("transactions", "/api/template/generic-transactions-download?format=csv"),
        ):
            with self.subTest(kind=kind):
                response = self.client.get(f"/api/template/guide/{kind}")
                self.assertEqual(response.status_code, 200)
                guide = response.get_json()
                self.assertEqual(guide["headers"][0], "Column")
                self.assertIn("Required", guide["headers"])
                guided = {row["Column"] for row in guide["columns"]}
                _, data = self._download(route)
                csv_header = next(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
                self.assertEqual(set(csv_header) - guided, set(), "columns with no guide entry")
                self.assertTrue(all(row["Required"] for row in guide["columns"]))

    def test_transactions_guide_keeps_its_intro_and_notes(self):
        guide = self.client.get("/api/template/guide/transactions").get_json()
        self.assertIn("one portfolio at a time", " ".join(guide["intro"]))
        self.assertEqual(len(guide["notes"]), 2)
        self.assertIn("Account Alpha", guide["notes"][1])

    def test_unknown_guide_is_not_found(self):
        self.assertEqual(self.client.get("/api/template/guide/nope").status_code, 404)


class GenericPositionsPreviewTest(unittest.TestCase):
    def setUp(self):
        import sqlite3

        self.conn = sqlite3.connect(":memory:")
        self.conn.execute(
            "CREATE TABLE all_account_info (ticker TEXT, profile_id INTEGER, quantity REAL, price_paid REAL)"
        )
        self.conn.executemany(
            "INSERT INTO all_account_info VALUES (?, ?, ?, ?)",
            [("SCHD", 7, 50, 78.2), ("JEPI", 7, 80, 55.5), ("VTI", 7, 3, 200)],
        )

    def tearDown(self):
        self.conn.close()

    def _preview(self, csv_text, profile_id=7):
        from import_data import preview_upload

        path = _write_temp(csv_text.encode(), ".csv")
        try:
            return preview_upload(_read_generic_positions_csv(path), profile_id, self.conn)
        finally:
            os.remove(path)

    def test_rows_are_compared_with_current_holdings(self):
        result = self._preview(
            "Ticker,Shares,Price Paid,Category\n"
            "SCHD,50,78.2,Growth\n"   # same shares and price
            "JEPI,100,55.5,\n"        # more shares
            "O,25,,Boosters\n"        # not held yet
        )
        actions = {r["ticker"]: r["action"] for r in result["rows"]}
        self.assertEqual(actions, {"SCHD": "unchanged", "JEPI": "update", "O": "new"})
        jepi = next(r for r in result["rows"] if r["ticker"] == "JEPI")
        self.assertEqual((jepi["current_shares"], jepi["shares"]), (80, 100))
        self.assertIsNone(next(r for r in result["rows"] if r["ticker"] == "O")["price_paid"])
        self.assertEqual(result["summary"]["current_holdings"], 3)

    def test_rows_the_import_would_drop_are_listed_as_skipped(self):
        result = self._preview(
            "Ticker,Shares\n"
            "SCHD,10\n"
            ",5\n"            # no ticker
            "123,4\n"         # not a ticker
            "JEPI,0\n"        # no shares
            "O,abc\n"         # shares not a number
            ",\n"             # blank row: ignored, not reported
        )
        self.assertEqual([r["ticker"] for r in result["rows"]], ["SCHD"])
        self.assertEqual([s["row"] for s in result["skipped"]], [3, 4, 5, 6])

    def test_repeated_tickers_are_flagged(self):
        result = self._preview("Ticker,Shares\nSCHD,10\nschd,5\n")
        self.assertEqual(result["summary"]["duplicates"], ["SCHD"])
        self.assertEqual([r["duplicate"] for r in result["rows"]], [False, True])

    def test_missing_required_columns_are_reported(self):
        from import_data import preview_upload

        with self.assertRaisesRegex(ValueError, "Shares"):
            preview_upload(pd.DataFrame({"Ticker": ["SCHD"]}), 7, self.conn)


if __name__ == "__main__":
    unittest.main()
