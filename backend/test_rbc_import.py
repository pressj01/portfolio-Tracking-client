"""RBC Direct Investing Holdings and Account Activity imports.

RBC exports a CAD account. The app keeps every amount in USD and prices from
Yahoo, so holdings convert at the export's own rate, activity converts at each
date's USD/CAD rate, and each RBC symbol imports under its US listing: a bare
Toronto symbol can be a different US security (PEY is an Invesco ETF on
Yahoo, CCO is Clear Channel).
"""

import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import config
import database
from transaction_import import parse_rbc_activity, parse_rbc_holdings

HOLDINGS = '''"Holdings Export as of Nov 27, 2026 4:00:00 PM ET"
"Balances as of Nov 27, 2026"

,Trailing 12 Mo Return,Unrealized Gain/Loss in CAD,Unrealized Gain/Loss in CAD (%),Combined Book Cost in CAD,Combined Book Cost in USD,Combined Total in CAD,Combined Total in USD
,"10.00%","1000.00","5.00","20000.00","14000.00","21000.00","14700.00"

Currency,Cash,Investments,Total,Exchange Rate to CAD
CAD,"1000.00","20000.00","21000.00",1

,Product,Symbol,Name,Quantity,Last Price,Currency,Change $,Change %,Total Book Cost,Total Market Value,Unrealized Gain/Loss $,Unrealized Gain/Loss %,Average Cost,Annual Dividend Amount $,Dividend Ex Date,Load Type,RSP Eligibility,Automatic Investment Plan,DRIP Eligibility,Coupon Rate,Maturity Date,Expiration Date,Open Interest
CAD Holdings,"Common Shares",ENB,ENBRIDGE INC,"100","70.00",CAD,"0.1","0.1%","6000.00","7000.00","1000.00","16.6%","60.00","3.88","Nov 13, 2026","","","","",,,,
CAD Holdings,"Common Shares",PEY,PEYTO EXPLORATION AND DEVELOPMENT CORP,"200","25.00",CAD,"0.1","0.1%","5000.00","5000.00","0.00","0%","25.00","1.56","Nov 30, 2026","","","","",,,,
CAD Holdings,"Common Shares",CCO,CAMECO CORP,"50","100.00",CAD,"0.1","0.1%","5000.00","5000.00","0.00","0%","100.00","0.24","Nov 30, 2026","","","","",,,,
CAD Holdings,"ETFs and ETNs",VOO,VANGUARD S&P 500 ETF,"5","600.00",CAD,"0.1","0.1%","4000.00","3000.00","-1000.00","-25%","800.00",,,"","","","Yes",,,,
CAD Holdings,"Equity Options",ENB DEC 70 C,ENB CALL,"1","1.00",CAD,"0","0%","100.00","100.00","0","0%","1.00",,,"","","","",,,,

Important Information
"Quotes are delayed."
'''

ACTIVITY = '''"Activity Export as of Nov 27, 2026 at 4:05:00 pm ET"

"Trades this month: 0"

"9 Activities"

"Date","Activity","Symbol","Symbol Description","Quantity","Price","Settlement Date","Account","Value","Currency","Description"
"October 22, 2026","Dividends","PEY","PEYTO EXPLORATION AND DEVELOPMENT CORP","3","","October 22, 2026","12345678","-75.00","CAD","REI - PEYTO EXPLORATION AND DEVELOPMENT CORP REINV@C$25.00 REC 10/09/26 PAY 10/22/26"
"October 22, 2026","Dividends","PEY","PEYTO EXPLORATION AND DEVELOPMENT CORP","","","October 22, 2026","12345678","78.00","CAD","DIV - PEYTO EXPLORATION AND DEVELOPMENT CORP CASH DIV  ON     900 SHS REC 10/09/26 PAY 10/22/26"
"April 21, 2026","Sell","POET","POET TECHNOLOGIES INC COMMON SHARES","-1000","10.00","April 22, 2026","12345678","13400.00","CAD","POET TECHNOLOGIES INC COMMON SHARES UNSOLICITED CA EXCHANGE RATE       1.35000000"
"April 21, 2026","Buy","PEY","PEYTO EXPLORATION AND DEVELOPMENT CORP","800","25.00","April 22, 2026","12345678","-20009.95","CAD","PEYTO EXPLORATION AND DEVELOPMENT CORP UNSOLICITED"
"January 15, 2026","Dividends","ENB","ENBRIDGE INC","5","","January 16, 2026","12345678","-250.11","CAD","REI - ENBRIDGE INC AS OF 01/15/26 REINV@C$50.0213 REC 12/31/25 PAY 01/15/26 UPDATED DRIP PRICE"
"January 15, 2026","Dividends","ENB","ENBRIDGE INC","5","","January 15, 2026","12345678","-250.10","CAD","REI - ENBRIDGE INC REINV@C$50.02 REC 12/31/25 PAY 01/15/26"
"January 15, 2026","Dividends","ENB","ENBRIDGE INC","","","January 15, 2026","12345678","282.00","CAD","DIV - ENBRIDGE INC CASH DIV  ON     300 SHS REC 12/31/25 PAY 01/15/26"
"January 15, 2026","Dividends","ENB","ENBRIDGE INC","-5","","January 16, 2026","12345678","250.10","CAD","REI - ENBRIDGE INC AS OF 01/15/26 REINV@C$50.02 REC 12/31/25 PAY 01/15/26 INCORRECT DRIP PRICE"
"November 18, 2025","Deposits & Contributions","","","","","November 18, 2025","12345678","500.00","CAD","CONTRIBUTION"

"Disclaimers"
"Account Activity displays up to 15 months of transactions that have occurred on your account."
'''


def _write(tmp, name, text):
    path = Path(tmp) / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def holdings():
    with tempfile.TemporaryDirectory() as tmp:
        return parse_rbc_holdings(_write(tmp, "Holdings 12345678 November 27, 2026.csv", HOLDINGS),
                                  "Holdings 12345678 November 27, 2026.csv")


def activity():
    with tempfile.TemporaryDirectory() as tmp:
        return parse_rbc_activity(_write(tmp, "Activity.csv", ACTIVITY), "Activity.csv")


class HoldingsParseTest(unittest.TestCase):
    def setUp(self):
        self.result = holdings()

    def test_converts_cad_at_the_exports_own_rate(self):
        self.assertAlmostEqual(self.result["usd_per_cad"], 0.7)
        enb = next(p for p in self.result["positions"] if p["_investment_key"] == "ENB")
        self.assertEqual(
            (enb["quantity"], enb["purchase_value"], enb["current_value"], enb["current_price"]),
            (100.0, 4200.0, 4900.0, 49.0),
        )
        self.assertEqual(self.result["summary"]["cash"], 700.0)
        self.assertEqual(self.result["summary"]["account_value"], 14700.0)

    def test_tickers_wait_for_the_us_listing_choice(self):
        self.assertEqual({p["ticker"] for p in self.result["positions"]}, {None})
        self.assertEqual(
            [(i["key"], i["native_price"]) for i in self.result["investments"]],
            [("ENB", 70.0), ("PEY", 25.0), ("CCO", 100.0), ("VOO", 600.0)],
        )

    def test_options_are_not_holdings(self):
        self.assertEqual(self.result["summary"]["filtered"], 1)
        self.assertEqual(len(self.result["positions"]), 4)

    def test_reads_the_export_date_and_account(self):
        self.assertEqual(self.result["as_of"], "2026-11-27")
        self.assertEqual(self.result["account_number"], "12345678")

    def test_an_activity_file_is_redirected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "Activity export"):
                parse_rbc_holdings(_write(tmp, "a.csv", ACTIVITY), "a.csv")


class ActivityParseTest(unittest.TestCase):
    def setUp(self):
        self.result = activity()
        self.txns = self.result["transactions"]

    def rows(self, key, kind=None):
        return [t for t in self.txns if t["_investment_key"] == key and (kind is None or t["type"] == kind)]

    def test_a_dividend_is_the_cash_row_plus_a_drip_buy(self):
        self.assertEqual([d["dividend_amount"] for d in self.rows("PEY", "DIVIDEND")], [78.0])
        drip = [t for t in self.rows("PEY", "BUY") if t["notes"] == "[DRIP] Reinvestment"]
        self.assertEqual([(t["shares"], t["price_per_share"]) for t in drip], [(3.0, 25.0)])

    def test_a_corrected_drip_price_keeps_the_rebooked_reinvestment(self):
        drip = self.rows("ENB", "BUY")
        self.assertEqual([(t["shares"], t["price_per_share"]) for t in drip], [(5.0, 50.0213)])
        self.assertEqual(self.result["summary"]["drip_reversals_cancelled"], 1)

    def test_a_buy_carries_its_commission(self):
        buy = [t for t in self.rows("PEY", "BUY") if not t["notes"]][0]
        self.assertEqual((buy["shares"], buy["price_per_share"], buy["_currency"]), (800.0, 25.0, "CAD"))
        self.assertAlmostEqual(buy["fees"], 9.95)

    def test_a_us_listing_sold_from_the_cad_account_uses_rbcs_rate(self):
        sell = self.rows("POET", "SELL")[0]
        # 1,000 x US$10 = US$10,000; C$13,400 / 1.35 = US$9,925.93 after fees.
        self.assertEqual((sell["shares"], sell["price_per_share"], sell["_currency"]), (1000.0, 10.0, "USD"))
        self.assertAlmostEqual(sell["fees"], 74.07, places=2)

    def test_cash_movements_are_account_activity(self):
        self.assertEqual(len(self.result["account_activity"]), 1)
        row = self.result["account_activity"][0]
        self.assertEqual((row["amount"], row["currency"], row["date"]), (500.0, "CAD", "2025-11-18"))

    def test_a_holdings_file_is_redirected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "Holdings export"):
                parse_rbc_activity(_write(tmp, "h.csv", HOLDINGS), "h.csv")

    def test_reversals_withholding_and_share_transfers(self):
        header = ACTIVITY.split("\n\n")[3].split("\n")[0]
        text = "\n".join([
            header,
            '"November 20, 2026","Dividends","PEY","PEYTO","","","November 20, 2026","12345678","-78.00","CAD",'
            '"DIV - PEYTO EXPLORATION AND DEVELOPMENT CORP REVERSAL"',
            '"November 20, 2026","Dividends","VOO","VANGUARD S&P 500","","","November 20, 2026","12345678","-3.15","USD",'
            '"DIV - VANGUARD S&P 500 NON-RES TAX WITHHELD"',
            '"November 21, 2026","Transfers","ENB","ENBRIDGE INC","50","","November 21, 2026","12345678","","CAD",'
            '"ENBRIDGE INC TRANSFER IN"',
        ])
        with tempfile.TemporaryDirectory() as tmp:
            result = parse_rbc_activity(_write(tmp, "a.csv", text), "a.csv")
        self.assertEqual(
            [(t["_investment_key"], t["type"], t["dividend_amount"], t["notes"]) for t in result["transactions"]],
            [("PEY", "DIVIDEND", -78.0, "Dividend reversal")],
        )
        self.assertEqual(
            [(a["_investment_key"], a["activity_type"], a["performance_treatment"]) for a in result["account_activity"]],
            [("VOO", "TAX", "EXPENSE"), ("ENB", "SECURITY_TRANSFER_IN", "EXTERNAL_FLOW")],
        )



class TemplateTest(unittest.TestCase):
    templates = Path(__file__).resolve().parent.parent / "templates"

    def test_the_holdings_template_imports_its_holdings_and_skips_the_option(self):
        result = parse_rbc_holdings(str(self.templates / "rbc_holdings_template.csv"), "rbc_holdings_template.csv")
        self.assertAlmostEqual(result["usd_per_cad"], 0.72)
        self.assertEqual([i["key"] for i in result["investments"]], ["RY", "BCE", "FTS", "QQQ"])
        self.assertEqual((result["summary"]["filtered"], result["summary"]["account_value"]), (1, 8640.0))

    def test_the_activity_template_covers_each_kind_of_row(self):
        result = parse_rbc_activity(str(self.templates / "rbc_activity_template.csv"), "rbc_activity_template.csv")
        self.assertEqual(
            [(t["_investment_key"], t["type"]) for t in result["transactions"]],
            [("BCE", "DIVIDEND"), ("BCE", "BUY"), ("QQQ", "DIVIDEND"), ("FTS", "DIVIDEND"),
             ("QQQ", "SELL"), ("RY", "BUY")],
        )
        self.assertEqual(
            [(a["activity_type"], a["amount"], a["currency"]) for a in result["account_activity"]],
            [("DEPOSIT", 1000.0, "CAD"), ("TAX", -0.63, "USD")],
        )


def _closes_frame(prices):
    dates = pd.bdate_range("2026-11-20", periods=3)
    close = pd.DataFrame({s: [p, p, p] for s, p in prices.items()}, index=dates)
    return pd.concat({"Close": close}, axis=1)


# Yahoo today: bare PEY and CCO are other US securities; .TO are the Toronto
# listings; VOO and POET have no Toronto listing.
YAHOO = {
    "ENB": 49.2, "ENB.TO": 70.0, "PEY": 24.5, "PEYUF": 17.4, "PEY.TO": 25.0,
    "CCO": 2.4, "CCJ": 70.1, "CCO.TO": 100.0, "VOO": 420.0, "POET": 3.9, "CAD=X": 1 / 0.7,
}


def fake_download(tickers, **kwargs):
    symbols = tickers if isinstance(tickers, list) else str(tickers).split()
    if kwargs.get("start"):  # the USD/CAD history
        dates = pd.date_range("2025-11-10", "2026-11-27", freq="D")
        close = pd.DataFrame({"CAD=X": [1.25] * len(dates)}, index=dates)
        return pd.concat({"Close": close}, axis=1)
    return _closes_frame({s: YAHOO[s] for s in symbols if s in YAHOO})


class RbcImportTest(unittest.TestCase):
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
            "VALUES (3, 'RBC TFSA', 'rbc', 1, 3)"
        )
        conn.commit()
        conn.close()
        self._saved = (app_module.get_connection, app_module.app.testing,
                       getattr(app_module.app, "_db_initialized", False), config.DB_PATH)
        config.DB_PATH = self.db_path
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()
        self.nav_date = app_module.datetime.date.today().isoformat()
        patcher = patch.object(app_module, "_chunked_yf_download", side_effect=fake_download)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        (app_module.get_connection, app_module.app.testing,
         app_module.app._db_initialized, config.DB_PATH) = self._saved
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _post(self, endpoint, text, fmt, **fields):
        data = {"file": (io.BytesIO(text.encode("utf-8")), "rbc.csv"), "format": fmt}
        data.update(fields)
        return self.client.post(f"{endpoint}?profile_id=3", data=data, content_type="multipart/form-data")

    def _rows(self, sql):
        conn = self._get_connection()
        try:
            return [tuple(r) for r in conn.execute(sql).fetchall()]
        finally:
            conn.close()

    def test_preview_suggests_us_listings_whose_price_matches(self):
        res = self._post("/api/import/transactions/preview", HOLDINGS, "rbc", nav_date=self.nav_date)
        self.assertEqual(res.status_code, 200, res.get_json())
        data = res.get_json()
        tickers = {i["key"]: i["ticker"] for i in data["investments"]}
        # ENB is interlisted; PEY and CCO are other securities on Yahoo, so
        # their US listings are suggested instead; VOO is RBC showing a US ETF in CAD.
        self.assertEqual(tickers, {"ENB": "ENB", "PEY": "PEYUF", "CCO": "CCJ", "VOO": "VOO"})
        self.assertEqual(data["source_variant"], "rbc")
        self.assertEqual({p["ticker"] for p in data["positions"]}, {"ENB", "PEYUF", "CCJ", "VOO"})

    def test_a_symbol_with_no_matching_us_listing_is_left_for_the_user(self):
        with patch.dict(app_module._RBC_US_LISTING_HINTS, {"PEY": "NOPE"}):
            res = self._post("/api/import/transactions/preview", HOLDINGS, "rbc", nav_date=self.nav_date)
        pey = next(i for i in res.get_json()["investments"] if i["key"] == "PEY")
        self.assertIsNone(pey["ticker"])
        self.assertIn("No US listing matched", pey["note"])

    def test_holdings_import_under_the_chosen_tickers_and_remember_them(self):
        choices = json.dumps({"ENB": "ENB", "PEY": "PEYUF", "CCO": "CCJ", "VOO": ""})
        res = self._post("/api/import/transactions", HOLDINGS, "rbc",
                         nav_date=self.nav_date, investment_tickers=choices)
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(
            self._rows("SELECT ticker, quantity, purchase_value FROM all_account_info "
                       "WHERE profile_id = 3 ORDER BY ticker"),
            [("CCJ", 50.0, 3500.0), ("ENB", 100.0, 4200.0), ("PEYUF", 200.0, 3500.0)],
        )
        conn = self._get_connection()
        try:
            saved = app_module._load_investment_tickers(conn, app_module.RBC_US_LISTINGS_KEY)
        finally:
            conn.close()
        self.assertEqual(saved, {"CCO": "CCJ", "ENB": "ENB", "PEY": "PEYUF", "VOO": ""})

    def test_activity_converts_cad_at_each_dates_rate(self):
        res = self._post("/api/import/transactions/preview", ACTIVITY, "rbc_transactions")
        self.assertEqual(res.status_code, 200, res.get_json())
        data = res.get_json()
        self.assertIn("converted to USD", data["currency_note"])
        txns = data["transactions"]
        # USD/CAD is 1.25 on every date in the fake history: C$78 -> US$62.40.
        div = next(t for t in txns if t["ticker"] == "PEYUF" and t["type"] == "DIVIDEND")
        self.assertAlmostEqual(div["dividend_amount"], 62.4)
        self.assertIn("C$78.00", div["notes"])
        drip = next(t for t in txns if t["ticker"] == "ENB" and t["type"] == "BUY")
        self.assertAlmostEqual(drip["price_per_share"], 50.0213 / 1.25, places=4)
        # The POET sale was already in USD at RBC's own rate.
        poet = next(t for t in txns if t["ticker"] == "POET")
        self.assertEqual((poet["type"], poet["price_per_share"]), ("SELL", 10.0))
        self.assertEqual(data["account_activity"][0]["base_amount"], 400.0)

    def test_without_yahoo_history_the_saved_rate_is_used(self):
        conn = self._get_connection()
        conn.execute("INSERT INTO settings (key, value) VALUES ('usd_cad_rate', '1.6')")
        conn.commit()
        conn.close()

        def no_history(tickers, **kwargs):
            return pd.DataFrame() if kwargs.get("start") else fake_download(tickers, **kwargs)

        with patch.object(app_module, "_chunked_yf_download", side_effect=no_history):
            res = self._post("/api/import/transactions/preview", ACTIVITY, "rbc_transactions")
        data = res.get_json()
        div = next(t for t in data["transactions"] if t["ticker"] == "PEYUF" and t["type"] == "DIVIDEND")
        self.assertAlmostEqual(div["dividend_amount"], 48.75)
        self.assertIn("saved USD/CAD rate", data["currency_note"])


if __name__ == "__main__":
    unittest.main()
