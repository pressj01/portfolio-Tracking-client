import tempfile
import sys
import unittest
import csv
import sqlite3
from pathlib import Path
import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
from database import ensure_tables_exist
from transaction_import import (
    _classify_account_activity,
    parse_etrade_transactions_xlsx,
    parse_etrade_csv,
    parse_fidelity_positions_xlsx,
    parse_fidelity_transactions_xlsx,
    parse_generic_transactions,
    parse_robinhood_transactions_csv,
    parse_schwab_csv,
    parse_schwab_transactions_csv,
    parse_shear_group_activity,
    parse_shear_group_positions,
    parse_snowball_holdings_csv,
    parse_snowball_categories_csv,
)


class TransactionImportParserTest(unittest.TestCase):
    def test_snowball_holdings_reads_category_heading(self):
        content = "\n".join([
            "Holding,Holdings' name,Shares,Cost basis,Current value,Share price,Sector,Category",
            "ARCC,Ares Capital,10,200,220,22,Financial Services,BDC",
            "ADX,Adams Diversified Equity Fund,5,100,110,22,Funds,CORE EQUITY",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Snowball_Export_Holdings.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_snowball_holdings_csv(str(path), path.name)

        self.assertEqual(
            {position["ticker"]: position["category"] for position in result["positions"]},
            {"ARCC": "BDC", "ADX": "CORE EQUITY"},
        )

    def test_snowball_categories_nests_subcategories_under_parents(self):
        content = "\n".join([
            "Holding,Category",
            "ARCC,GROWTH / Growth-Stocks",
            "ADX,GROWTH / Growth-Stocks",
            "WMT,GROWTH / Growth-Funds",
            "KSLV,INCOME / Income-CC Silver",
            "ICSH,CASH",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Snowball_Export_Holdings.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_snowball_categories_csv(str(path), path.name)

        self.assertEqual(result["format_type"], "categories")
        self.assertEqual(
            result["summary"],
            {
                "categories": 3,
                "subcategories": 3,
                "assignments": 5,
                "filtered": 0,
                "duplicates_skipped": 1,
            },
        )
        self.assertEqual(
            result["assignments"],
            [
                {"ticker": "ARCC", "category": "GROWTH", "subcategory": "Growth-Stocks"},
                {"ticker": "ADX", "category": "GROWTH", "subcategory": "Growth-Stocks"},
                {"ticker": "WMT", "category": "GROWTH", "subcategory": "Growth-Funds"},
                {"ticker": "KSLV", "category": "INCOME", "subcategory": "Income-CC Silver"},
                {"ticker": "ICSH", "category": "CASH", "subcategory": ""},
            ],
        )
        self.assertEqual(
            result["categories"],
            [
                {"name": "GROWTH", "subcategories": ["Growth-Stocks", "Growth-Funds"]},
                {"name": "INCOME", "subcategories": ["Income-CC Silver"]},
                {"name": "CASH", "subcategories": []},
            ],
        )

    def _write_etrade_all_transactions_csv(self, path):
        rows = [
            ["All Transactions Activity Types"],
            [],
            ["Account Activity for Trading -7113 from LAST 30 Days"],
            [],
            ["Total:", "1833.93"],
            [],
            ["Activity/Trade Date", "Transaction Date", "Settlement Date", "Activity Type", "Description", "Symbol", "Cusip", "Quantity #", "Price $", "Amount $", "Commission", "Category", "Note"],
            ["06/03/26", "06/03/26", "", "Bought", "NEOS BOOSTED BITCOIN HIGH INCM UNSOLICITED TRADE", "XBCI", "--", "3.0", "35.517", "-106.55", "0.0", "--", "--"],
            ["06/02/26", "06/02/26", "06/02/26", "Dividend", "INCOMESTKD 1X BTC AND 1X GP", "ISBG", "--", "", "", "1.39", "0.0", "--", "--"],
            ["05/28/26", "05/28/26", "05/28/26", "Bought", "KURV TECH TITANS SELECT ETF DIVIDEND REINVESTMENT", "KQQQ", "--", "0.223", "31.272", "-6.97", "0.0", "--", "--"],
            ["05/12/26", "05/12/26", "05/12/26", "Dividend", "TAPPALPHA S&P 500 GROWTH & DLY DIVIDEND REINVESTMENT", "TSPY", "--", "0.046", "25.329", "-1.16", "0.0", "--", "--"],
            ["05/08/26", "05/08/26", "05/08/26", "Sold", "YIELDMAX ULTRA OPTION INC UNSOLICITED TRADE", "ULTY", "--", "-4.242", "31.991", "135.70", "0.0", "--", "--"],
            ["05/08/26", "05/08/26", "05/08/26", "Transfer", "TRNSFR CASH TO MARGIN", "--", "--", "", "", "33.37", "0.0", "--", "--"],
        ]
        with open(path, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(rows)

    def _write_etrade_all_transactions_xlsx(self, path):
        rows = []
        with tempfile.NamedTemporaryFile("w+", newline="", encoding="utf-8", delete=False) as fh:
            temp_csv = Path(fh.name)
        try:
            self._write_etrade_all_transactions_csv(temp_csv)
            with open(temp_csv, newline="", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
        finally:
            temp_csv.unlink(missing_ok=True)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "DownloadTxnHistory"
        for row in rows:
            ws.append(row)
        wb.save(path)
        wb.close()

    def _assert_etrade_all_transactions_result(self, result):
        self.assertEqual(result["account_name"], "Trading -7113")
        self.assertEqual(result["summary"]["buys"], 3)
        self.assertEqual(result["summary"]["sells"], 1)
        self.assertEqual(result["summary"]["dividends"], 1)
        self.assertEqual(result["summary"]["filtered"], 0)
        self.assertEqual(result["summary"]["account_activity"], 1)
        self.assertEqual(result["summary"]["drip_detected"], 2)

        by_type = [(t["type"], t["ticker"], t["notes"]) for t in result["transactions"]]
        self.assertIn(("BUY", "XBCI", ""), by_type)
        self.assertIn(("DIVIDEND", "ISBG", "Dividend"), by_type)
        self.assertIn(("SELL", "ULTY", ""), by_type)
        drip_tickers = {t["ticker"] for t in result["transactions"] if "[DRIP]" in (t["notes"] or "")}
        self.assertEqual(drip_tickers, {"KQQQ", "TSPY"})

        # Cash-to-margin moves stay inside the account: not an external flow.
        self.assertEqual(result["account_activity"][0]["activity_type"], "INTERNAL_TRANSFER")
        self.assertEqual(result["account_activity"][0]["performance_treatment"], "NEUTRAL")

    def test_etrade_all_transactions_csv_imports_trades_dividends_and_drips(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "renamed-export.csv"
            self._write_etrade_all_transactions_csv(path)

            result = parse_etrade_transactions_xlsx(str(path), path.name)

        self._assert_etrade_all_transactions_result(result)

    def test_etrade_all_transactions_xlsx_imports_by_content_not_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "not-an-etrade-name.xlsx"
            self._write_etrade_all_transactions_xlsx(path)

            result = parse_etrade_transactions_xlsx(str(path), path.name)

        self._assert_etrade_all_transactions_result(result)

    def test_etrade_downloadable_positions_template_imports_and_reconciles(self):
        path = Path(__file__).resolve().parent.parent / "templates" / "etrade_positions_template.csv"
        result = parse_etrade_csv(str(path), path.name)

        self.assertEqual(result["summary"]["holdings"], 1)
        self.assertEqual(result["positions"][0]["ticker"], "JEPI")
        self.assertEqual(result["summary"]["account_value"], 6553.45)
        self.assertEqual(result["positions"][0]["purchase_value"], 5550.0)
        self.assertEqual(result["positions"][0]["gain_or_loss"], 170.0)
        self.assertEqual(result["positions"][0]["description"], "JPMorgan Equity Premium Income ETF")

    def test_etrade_dividend_correction_stays_negative_and_unpriced_trade_is_filtered(self):
        content = "\n".join([
            "Activity/Trade Date,Activity Type,Description,Symbol,Quantity #,Price $,Amount $,Commission",
            "06/02/26,Dividend,Cash dividend correction,ISBG,,,-1.39,0",
            "06/02/26,Bought,Unpriced buy,ISBG,2,,-20,0",
            "06/02/26,Dividend,Cash dividend,ISBG,,,2.00,0",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "etrade.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_etrade_transactions_xlsx(str(path), path.name)

        self.assertEqual(result["summary"]["dividends"], 2)
        self.assertEqual(result["summary"]["filtered"], 1)
        self.assertEqual([t["dividend_amount"] for t in result["transactions"]], [-1.39, 2.0])

    def test_schwab_dividend_correction_stays_negative_and_unpriced_trade_is_filtered(self):
        content = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            "06/02/2026,Cash Dividend,SCHD,Correction,,,,-1.39",
            "06/02/2026,Buy,SCHD,Unpriced buy,2,,0,-20",
            "06/02/2026,Cash Dividend,SCHD,Payment,,,,2.00",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_schwab_transactions_csv(str(path), path.name)

        self.assertEqual(result["summary"]["dividends"], 2)
        self.assertEqual(result["summary"]["filtered"], 1)
        self.assertEqual([t["dividend_amount"] for t in result["transactions"]], [-1.39, 2.0])

    def test_schwab_qualified_stock_dividends_and_reinvested_cash_are_imported(self):
        content = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            "02/02/2026,Qualified Dividend,CVS,CVS HEALTH CORP,,,,13.30",
            "03/10/2026,Qual Div Reinvest,JNJ,JOHNSON & JOHNSON,,,,63.62",
            "03/10/2026,Reinvest Shares,JNJ,JOHNSON & JOHNSON,0.2608,243.94,0,-63.62",
            "01/09/2026,Qual Div Reinvest,MO,ALTRIA GROUP,,,,92.59",
            "04/01/2026,Special Qual Div,ABC,Special qualified dividend,,,,4.00",
            "04/02/2026,Pr Yr Non-Qual Div,ABC,Prior year dividend,,,,1.50",
            "04/03/2026,qualified dividend,ABC,Lowercase export label,,,,2.50",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab-qualified.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_schwab_transactions_csv(str(path), path.name)

        dividends = [t for t in result["transactions"] if t["type"] == "DIVIDEND"]
        self.assertEqual([(t["ticker"], t["date"], t["dividend_amount"]) for t in dividends], [
            ("CVS", "2026-02-02", 13.30), ("JNJ", "2026-03-10", 63.62),
            ("MO", "2026-01-09", 92.59),
            ("ABC", "2026-04-01", 4.00), ("ABC", "2026-04-02", 1.50),
            ("ABC", "2026-04-03", 2.50),
        ])
        buys = [t for t in result["transactions"] if t["type"] == "BUY"]
        self.assertEqual(len(buys), 1)
        self.assertEqual(buys[0]["ticker"], "JNJ")
        self.assertEqual(buys[0]["shares"], 0.2608)
        self.assertIn("DRIP", buys[0]["notes"])
        self.assertEqual(result["summary"]["filtered"], 0)

    def test_schwab_cash_return_of_capital_special_and_short_term_gain_are_dividends(self):
        # These used to fall through to account activity, outside dividend
        # history: STRC pays return of capital, CSWC a quarterly special.
        content = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            "11/14/2026,Return Of Capital,STRC,STRATEGY INC VAR RATE SER A PERP STR,,,,$9.00",
            "09/25/2026,Special Dividend,CSWC,CAPITAL SOUTHWEST CORP,,,,$30.00",
            "09/25/2026,Cash Dividend,CSWC,CAPITAL SOUTHWEST CORP,,,,$120.00",
            "12/27/2024,Short Term Cap Gain,MAXI,SIMPLIFY BITCOIN STRATEGY PLUS,,,,$2.25",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab-distributions.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_schwab_transactions_csv(str(path), path.name)

        self.assertEqual(
            [(t["type"], t["ticker"], t["date"], t["dividend_amount"], t["notes"]) for t in result["transactions"]],
            [
                ("DIVIDEND", "STRC", "2026-11-14", 9.0, "Return Of Capital"),
                ("DIVIDEND", "CSWC", "2026-09-25", 30.0, "Special Dividend"),
                ("DIVIDEND", "CSWC", "2026-09-25", 120.0, "Cash Dividend"),
                ("DIVIDEND", "MAXI", "2024-12-27", 2.25, "Short Term Cap Gain"),
            ],
        )
        self.assertEqual(result["account_activity"], [])
        self.assertEqual(result["summary"]["dividends"], 4)

    def test_schwab_captures_optional_account_activity_without_changing_trades(self):
        content = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            "09/01/2026,MoneyLink Transfer,,Deposit from bank,,,,1000.00",
            "09/02/2026,Service Fee,,Account maintenance fee,,,,-5.00",
            "09/03/2026,Foreign Tax Paid,SCHD,Foreign tax withheld,,,,-2.50",
            "09/04/2026,Electronic Transfer,,Withdrawal to bank,,,,-100.00",
            "09/05/2026,Security Transfer,SCHD,Position transfer,5,,0,",
            "09/06/2026,Buy,SCHD,Normal trade,2,25.00,0,-50.00",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab-activity.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_schwab_transactions_csv(str(path), path.name)

        self.assertEqual(result["summary"]["buys"], 1)
        self.assertEqual(result["summary"]["account_activity"], 5)
        self.assertEqual(result["summary"]["filtered"], 0)
        self.assertEqual(
            [row["activity_type"] for row in result["account_activity"]],
            ["DEPOSIT", "FEE", "TAX", "WITHDRAWAL", "SECURITY_TRANSFER_IN"],
        )
        self.assertEqual(
            [row["performance_treatment"] for row in result["account_activity"]],
            ["EXTERNAL_FLOW", "EXPENSE", "EXPENSE", "EXTERNAL_FLOW", "EXTERNAL_FLOW"],
        )

    def test_account_activity_import_is_optional_and_idempotent(self):
        conn = sqlite3.connect(":memory:")
        try:
            ensure_tables_exist(conn)
            rows = [{
                "date": "2026-09-01",
                "activity_type": "DEPOSIT",
                "direction": "IN",
                "performance_treatment": "EXTERNAL_FLOW",
                "amount": 1000.0,
                "base_amount": 1000.0,
                "currency": "USD",
                "raw_type": "MoneyLink Transfer",
                "description": "Deposit from bank",
            }]
            first = app_module._import_account_activity_rows(
                conn, 1, rows, "schwab_transactions"
            )
            second = app_module._import_account_activity_rows(
                conn, 1, rows, "schwab_transactions"
            )
            empty = app_module._import_account_activity_rows(
                conn, 1, None, "schwab_transactions"
            )
            count = conn.execute("SELECT COUNT(*) FROM account_activity").fetchone()[0]
        finally:
            conn.close()

        self.assertEqual(first, (1, 0))
        self.assertEqual(second, (0, 1))
        self.assertEqual(empty, (0, 0))
        self.assertEqual(count, 1)

    def test_schwab_real_cash_movements_are_signed_external_flows(self):
        # Wording from real Schwab exports: none of the transfers say "in" or
        # "out", so only the sign of the amount can give the direction.
        content = "\n".join([
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            '04/01/2026,MoneyLink Transfer,,"Tfr BANK OF AMERICA, JANE DOE",,,,-$600.00',
            '04/02/2026,MoneyLink Transfer,,"Tfr JPMORGAN CHASE BA, JANE DOE",,,,"$3,000.00"',
            "04/03/2026,Journal,,JOURNAL TO ...123,,,,-$300.00",
            "04/04/2026,Wire Sent,,JANE DOE DISBURSED,,,,-$100.00",
            "04/05/2026,Tax Withholding,,FED INC TAX WHLD IRA,,,,-$76.20",
            "04/06/2026,Journaled Shares,CATX,JOURNAL - TRANSFER SHARES OUT (CATX),-11300,,,",
            "04/07/2026,Buy to Open,SPY 05/15/2026 500.00 P,PUT SPDR S&P500 ETF $500 EXP 05/15/26,1,$4.10,$0.66,-$410.66",
            "04/08/2026,Futures MM Sweep,,Sweep to Futures,,,,-$544.96",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab-cash.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_schwab_transactions_csv(str(path), path.name)

        self.assertEqual(
            [
                (row["activity_type"], row["direction"], row["performance_treatment"])
                for row in result["account_activity"]
            ],
            [
                ("TRANSFER_OUT", "OUT", "EXTERNAL_FLOW"),
                ("TRANSFER_IN", "IN", "EXTERNAL_FLOW"),
                ("TRANSFER_OUT", "OUT", "EXTERNAL_FLOW"),
                ("WITHDRAWAL", "OUT", "EXTERNAL_FLOW"),
                # Owner's income tax on an IRA distribution: a withdrawal.
                ("TAX_WITHHOLDING", "OUT", "EXTERNAL_FLOW"),
                ("SECURITY_TRANSFER_OUT", "OUT", "EXTERNAL_FLOW"),
                # Options trade inside the account.
                ("OPTION_TRADE", "OUT", "NEUTRAL"),
                # A sweep to a separate futures account is left for a decision.
                ("FUTURES_SWEEP", "OUT", "REVIEW"),
            ],
        )
        self.assertEqual(result["account_activity"][1]["base_amount"], 3000.0)

    def test_robinhood_codes_classify_by_meaning(self):
        content = "\n".join([
            "Activity Date,Instrument,Description,Trans Code,Quantity,Price,Amount",
            "06/03/2026,,Instant bank transfer - account ending in 1234,RTP,,,$723.89",
            "06/04/2026,SPYI,Stock Lending,SLIP,,,$0.01",
            "06/05/2026,,Aggregated Margin Rate,MINT,,,($6.34)",
            "06/06/2026,,ACAT OUT FEE A/C 123456789,FEE,,,($100.00)",
            # Robinhood reports transfer-out quantities as positive numbers.
            "06/07/2026,SNOY,YieldMax SNOW Option Income Strategy ETF,ACATO,27,,",
            "06/08/2026,OPEN,OPEN 10/31/2025 Call $9.00,BTO,1,$2.27,($227.04)",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "robinhood-activity.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_robinhood_transactions_csv(str(path), path.name)

        self.assertEqual(
            [
                (row["activity_type"], row["direction"], row["performance_treatment"])
                for row in result["account_activity"]
            ],
            [
                ("TRANSFER_IN", "IN", "EXTERNAL_FLOW"),
                ("DISTRIBUTION", "IN", "INCOME"),
                ("INTEREST", "OUT", "EXPENSE"),
                ("FEE", "OUT", "EXPENSE"),
                ("SECURITY_TRANSFER_OUT", "OUT", "EXTERNAL_FLOW"),
                ("OPTION_TRADE", "OUT", "NEUTRAL"),
            ],
        )

    def test_generic_transactions_record_money_and_share_movements(self):
        content = "\n".join([
            "Date,Type,Ticker,Shares,Price Per Share,Fees,Amount,Notes",
            "2026-01-14,DEPOSIT,,,,,5000,From checking",
            "2026-01-15,BUY,SCHD,10,27.50,0,,Initial purchase",
            "2026-02-20,TRANSFER IN,JEPI,20,,,,From another broker",
            "2026-03-01,TRANSFER OUT,SCHD,2,29.00,,,To IRA",
            # Typed with or without a minus sign, a withdrawal is money out.
            "2026-03-12,WITHDRAWAL,,,,,250,To checking",
            "2026-03-13,WITHDRAWAL,,,,,-100,To checking",
            "2026-03-31,INTEREST,,,,,-4.20,Margin interest",
            "2026-03-31,FEE,,,,,15,Account fee",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generic.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_generic_transactions(str(path), path.name)

        self.assertEqual(result["summary"]["buys"], 1)
        self.assertEqual(result["summary"]["filtered"], 0)
        self.assertEqual(
            [
                (row["activity_type"], row["performance_treatment"], row["amount"], row["ticker"], row["quantity"])
                for row in result["account_activity"]
            ],
            [
                ("DEPOSIT", "EXTERNAL_FLOW", 5000.0, None, None),
                ("SECURITY_TRANSFER_IN", "EXTERNAL_FLOW", None, "JEPI", 20.0),
                ("SECURITY_TRANSFER_OUT", "EXTERNAL_FLOW", None, "SCHD", 2.0),
                ("WITHDRAWAL", "EXTERNAL_FLOW", -250.0, None, None),
                ("WITHDRAWAL", "EXTERNAL_FLOW", -100.0, None, None),
                ("INTEREST", "EXPENSE", -4.2, None, None),
                ("FEE", "EXPENSE", -15.0, None, None),
            ],
        )

    def test_generic_file_of_only_deposits_imports_and_old_header_still_works(self):
        content = "\n".join([
            "Date,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes",
            "2026-01-14,DEPOSIT,,,,,5000,From checking",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generic-deposits.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_generic_transactions(str(path), path.name)

        self.assertEqual(result["transactions"], [])
        self.assertEqual(result["account_activity"][0]["amount"], 5000.0)

    def test_account_activity_matches_whole_words_not_fund_names(self):
        # Substring matching read these as an ATM withdrawal and a deposit.
        self.assertEqual(
            _classify_account_activity("Cash In Lieu", "ATMOS ENERGY CORP", ticker="ATO", amount=3.10),
            ("CORPORATE_ACTION", "IN", "NEUTRAL"),
        )
        self.assertEqual(
            _classify_account_activity(
                "FOREIGN TAX WITHHELD",
                "TAIWAN SEMICONDUCTOR MFG AMERICAN DEPOSITARY SHARES",
                ticker="TSM",
                amount=-12.10,
            ),
            ("TAX", "OUT", "EXPENSE"),
        )
        # On a security row the description is only the fund name.
        self.assertEqual(
            _classify_account_activity(
                "Stock Plan Activity", "WISDOMTREE US QUALITY DIVIDEND GROWTH",
                ticker="DGRW", quantity=5,
            ),
            ("OTHER", "UNKNOWN", "REVIEW"),
        )
        # An IRA distribution leaves the account; it is not income.
        self.assertEqual(
            _classify_account_activity("NORMAL DISTRIBUTION PARTIAL", "", amount=-2000.0),
            ("WITHDRAWAL", "OUT", "EXTERNAL_FLOW"),
        )
        # A refunded fee keeps its expense treatment but moves money in.
        self.assertEqual(
            _classify_account_activity("Misc Cash Entry", "ADR MGMT FEE", amount=15.0),
            ("FEE", "IN", "EXPENSE"),
        )

    def test_account_activity_reimport_refreshes_classification_without_duplicating(self):
        conn = sqlite3.connect(":memory:")
        try:
            ensure_tables_exist(conn)
            original = {
                "date": "2026-04-08",
                "activity_type": "TRANSFER",
                "direction": "UNKNOWN",
                "performance_treatment": "REVIEW",
                "amount": -52500.0,
                "currency": "USD",
                "raw_type": "MoneyLink Transfer",
                "description": "Tfr BANK OF AMERICA",
            }
            first = app_module._import_account_activity_rows(conn, 1, [original], "schwab_transactions")
            improved = dict(
                original,
                activity_type="TRANSFER_OUT",
                direction="OUT",
                performance_treatment="EXTERNAL_FLOW",
            )
            second = app_module._import_account_activity_rows(conn, 1, [improved], "schwab_transactions")
            # The same withdrawal read from another export's wording.
            other_export = dict(
                improved,
                activity_type="WITHDRAWAL",
                raw_type="Deposits & Withdrawals",
                description="Disbursement Initiated by Jane Doe",
            )
            third = app_module._import_account_activity_rows(
                conn, 1, [other_export], "interactive_brokers_transactions"
            )
            stored = conn.execute(
                "SELECT activity_type, performance_treatment, raw_type FROM account_activity"
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual((first, second, third), ((1, 0), (0, 1), (0, 1)))
        self.assertEqual(stored, [("TRANSFER_OUT", "EXTERNAL_FLOW", "MoneyLink Transfer")])

    def test_schwab_positions_accepts_total_cost_basis_without_cost_per_share(self):
        content = "\n".join([
            '"Positions for account Custodial Brokerage ...843 as of 05:35 PM ET, 2026/05/26",,,,,,,,,,,,,,,,,,',
            ",,,,,,,,,,,,,,,,,,",
            "Symbol,Description,Qty (Quantity),Price,Price Chng $ (Price Change $),Price Chng % (Price Change %),Mkt Val (Market Value),Day Chng $ (Day Change $),Day Chng % (Day Change %),Cost Basis,Gain $ (Gain/Loss $),Gain % (Gain/Loss %),Reinvest?,Reinvest Capital Gains?,% of Acct (% of Account),Ex-Div (Ex-Dividend Date),Div Pay Date,Div $,Asset Type",
            "BLOX,NICHOLAS CRYPTO INCOME ETF,31.9129,17.25,0.3,1.77%,$550.50 ,$9.57 ,1.77%,$674.28 ,($126.93),-18.82%,Yes,N/A,18.94%,5/22/2026,5/26/2026,6.3254,ETFs & Closed End Funds",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab-positions.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_schwab_csv(str(path), path.name)

        self.assertEqual(result["summary"]["holdings"], 1)
        position = result["positions"][0]
        self.assertEqual(position["ticker"], "BLOX")
        self.assertAlmostEqual(position["quantity"], 31.9129)
        self.assertEqual(position["purchase_value"], 674.28)
        self.assertAlmostEqual(position["cost_per_share"], 674.28 / 31.9129)

    def test_schwab_positions_prefers_total_cost_basis_when_both_basis_fields_exist(self):
        content = "\n".join([
            '"Positions for account Custodial Brokerage ...843 as of 05:35 PM ET, 2026/05/26",,,,,,,,,,,,',
            ",,,,,,,,,,,,",
            "Symbol,Description,Qty (Quantity),Cost/Share,Price,Mkt Val (Market Value),Cost Basis,Gain $ (Gain/Loss $),Reinvest?,Asset Type",
            "BLOX,NICHOLAS CRYPTO INCOME ETF,10,50,17.25,$172.50 ,$600.00 ,($427.50),Yes,ETFs & Closed End Funds",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab-positions-both.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_schwab_csv(str(path), path.name)

        position = result["positions"][0]
        self.assertEqual(position["purchase_value"], 600.00)
        self.assertEqual(position["cost_per_share"], 60.00)

    def test_schwab_positions_captures_cash_for_account_value(self):
        content = "\n".join([
            '"Positions for account Brokerage ...843 as of 04:00 PM ET, 2026/06/29",,,,,,,,,',
            ",,,,,,,,,",
            "Symbol,Description,Qty (Quantity),Price,Mkt Val (Market Value),Cost Basis,Gain $ (Gain/Loss $),Reinvest?,Asset Type",
            "BLOX,NICHOLAS CRYPTO INCOME ETF,10,$17.25,$172.50,$200.00,($27.50),Yes,ETFs & Closed End Funds",
            'Cash & Cash Investments,,,,\"$6,425.39\",,,,Cash and Money Market',
            'Positions Total,,,,\"$6,597.89\",,,,',
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schwab-positions-with-cash.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_schwab_csv(str(path), path.name)

        self.assertEqual(result["summary"]["cash"], 6425.39)
        self.assertEqual(result["summary"]["account_value"], 6597.89)
        self.assertEqual(result["source_format"], "schwab")

    def test_fidelity_positions_removes_export_footer_before_account_validation(self):
        content = "\n".join([
            "Account number,Account name,Symbol,Description,Last Price,Current value,Cost basis total,Average cost basis,Total gain/loss $,Quantity,Dist. yield",
            ",ROTH IRA,SPAXX**,HELD IN MONEY MARKET,,$11.10,,,,,3.32%",
            ',ROTH IRA,AVDV,AVANTIS INTERNATIONAL SMALL CAP VAL ETF,$102.22,"$1,581.03","$1,635.52",$105.74,($54.49),15.467,2.84%',
            "",
            '"The data and information in this spreadsheet is provided solely for informational purposes.",,,,,,,,,,',
            '"Brokerage services are provided by Fidelity Brokerage Services LLC.",,,,,,,,,,',
            "Date downloaded Jul-29-2026 9:33 p.m ET,,,,,,,,,,",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Portfolio_Positions.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_fidelity_positions_xlsx(str(path), path.name)

        self.assertEqual(result["account_name"], "ROTH IRA")
        self.assertEqual(result["summary"]["holdings"], 1)
        self.assertEqual(result["summary"]["filtered"], 4)
        self.assertEqual(result["summary"]["cash"], 11.10)
        self.assertEqual(result["summary"]["account_value"], 1592.13)
        position = result["positions"][0]
        self.assertEqual(position["ticker"], "AVDV")
        self.assertEqual(position["description"], "AVANTIS INTERNATIONAL SMALL CAP VAL ETF")
        self.assertEqual(position["purchase_value"], 1635.52)

    def test_fidelity_positions_keeps_purchased_money_market_funds(self):
        content = "\n".join([
            "Account number,Account name,Symbol,Description,Last Price,Current value,Cost basis total,Average cost basis,Total gain/loss $,Quantity,Type,Dist. yield,Est. annual income",
            ",ROTH IRA,SPAXX**,HELD IN MONEY MARKET,,$11.10,,,,,Cash,3.32%,",
            ',ROTH IRA,FZDXX,FIDELITY TREASURY MONEY MARKET,$1.00,"$5,000.00","$5,000.00",$1.00,$0.00,5000,Cash,3.51%,175.50',
            ',ROTH IRA,AVDV,AVANTIS INTERNATIONAL SMALL CAP VAL ETF,$102.22,"$1,581.03","$1,635.52",$105.74,($54.49),15.467,ETF,2.84%,',
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Portfolio_Positions.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_fidelity_positions_xlsx(str(path), path.name)

        tickers = {row["ticker"] for row in result["positions"]}
        self.assertEqual(tickers, {"FZDXX", "AVDV"})
        self.assertEqual(result["summary"]["cash"], 11.10)
        fzdxx = next(row for row in result["positions"] if row["ticker"] == "FZDXX")
        self.assertEqual(fzdxx["quantity"], 5000)
        self.assertEqual(fzdxx["estim_payment_per_year"], 175.50)

    def test_fidelity_positions_handles_named_cash_with_no_share_quantity(self):
        content = "\n".join([
            "Account number,Account name,Symbol,Description,Last Price,Current value,Cost basis total,Average cost basis,Quantity,Type",
            "Z111,Fidelity IRA,CORE,CASH BALANCE,,$125.00,,,,Cash",
            'Z111,Fidelity IRA,AVDV,AVANTIS ETF,$100.00,"$1,000.00",$900.00,$90.00,10,ETF',
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Positions.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_fidelity_positions_xlsx(str(path), path.name)

        self.assertEqual(result["summary"]["cash"], 125.0)
        self.assertEqual(result["summary"]["holdings"], 1)
        self.assertEqual(result["positions"][0]["ticker"], "AVDV")

    def test_fidelity_downloadable_positions_sample_reconciles(self):
        path = Path(__file__).resolve().parent.parent / "templates" / "fidelity_positions_template.xlsx"
        result = parse_fidelity_positions_xlsx(str(path), path.name)
        aapl = next(position for position in result["positions"] if position["ticker"] == "AAPL")
        self.assertEqual(aapl["purchase_value"], 6796.28)
        self.assertEqual(aapl["gain_or_loss"], 677.95)
        self.assertAlmostEqual(aapl["current_value"] - aapl["purchase_value"], aapl["gain_or_loss"], places=2)

    def test_fidelity_positions_accepts_file_that_is_already_clean(self):
        content = "\n".join([
            "Account number,Account name,Symbol,Description,Last Price,Current value,Cost basis total,Average cost basis,Total gain/loss $,Quantity,Dist. yield",
            ',ROTH IRA,AVDV,AVANTIS INTERNATIONAL SMALL CAP VAL ETF,$102.22,"$1,581.03","$1,635.52",$105.74,($54.49),15.467,2.84%',
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Already_Clean.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_fidelity_positions_xlsx(str(path), path.name)

        self.assertEqual(result["summary"]["holdings"], 1)
        self.assertEqual(result["summary"]["filtered"], 0)
        self.assertEqual(result["positions"][0]["ticker"], "AVDV")

    def test_fidelity_transactions_keeps_closed_position_dividend_history(self):
        content = "\n".join([
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)",
            '04/02/2025,Trust - Fidelity - No MM*,DIVIDEND RECEIVED as of 04/02/2025,OXLC,OXFORD LANE CAPITAL CORP,Cash,,,0,0,356.40',
            '05/01/2025,Trust - Fidelity - No MM*,DIVIDEND RECEIVED as of 05/01/2025,OXLC,OXFORD LANE CAPITAL CORP,Cash,,,0,0,882.49',
            '02/03/2026,Trust - Fidelity - No MM*,YOU SOLD SRV,SRV,S RV INC,Cash,-798,40.95,0,0,32678.10',
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "History.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_fidelity_transactions_xlsx(str(path), path.name)

        self.assertEqual(result["summary"]["dividends"], 2)
        self.assertEqual(result["summary"]["sells"], 1)
        dividends = [txn for txn in result["transactions"] if txn["type"] == "DIVIDEND"]
        self.assertEqual([txn["ticker"] for txn in dividends], ["OXLC", "OXLC"])
        self.assertEqual([txn["date"] for txn in dividends], ["2025-04-02", "2025-05-01"])
        self.assertEqual([txn["dividend_amount"] for txn in dividends], [356.40, 882.49])

    def test_fidelity_transactions_tag_each_row_with_its_account(self):
        # An All Accounts history download lists every account's trades in one
        # file. The rows have to say which account they belong to, or the
        # importer cannot keep one account's sales out of another's ledger.
        content = "\n".join([
            "Run Date,Account,Account Number,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)",
            "01/05/2026,ROTH IRA,222222222,YOU BOUGHT,KSLV,KURV SILVER,Cash,100,20.00,0,0,-2000.00",
            "03/02/2026,ROTH IRA,222222222,YOU SOLD,KSLV,KURV SILVER,Cash,-100,30.00,0,0,3000.00",
            "01/06/2026,Individual - TOD,X11111111,YOU BOUGHT,KSLV,KURV SILVER,Cash,50,21.00,0,0,-1050.00",
            "01/07/2026,Individual - TOD,X11111111,Electronic Funds Transfer Received,,,Cash,,,0,0,500.00",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Accounts_History.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_fidelity_transactions_xlsx(str(path), path.name)

        self.assertEqual(
            [(txn["type"], txn["_account_name"], txn["_account_number"]) for txn in result["transactions"]],
            [
                ("BUY", "ROTH IRA", "222222222"),
                ("SELL", "ROTH IRA", "222222222"),
                ("BUY", "Individual - TOD", "X11111111"),
            ],
        )
        self.assertEqual(
            {txn["_account_label"] for txn in result["transactions"]},
            {"ROTH IRA ...2222", "Individual - TOD ...1111"},
        )
        self.assertEqual(
            [row.get("_account_name") for row in result["account_activity"]],
            ["Individual - TOD"],
        )

    def test_fidelity_single_account_history_rows_stay_untagged(self):
        content = "\n".join([
            "Run Date,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)",
            "01/05/2026,YOU BOUGHT,KSLV,KURV SILVER,Cash,100,20.00,0,0,-2000.00",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "History.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_fidelity_transactions_xlsx(str(path), path.name)

        self.assertEqual(len(result["transactions"]), 1)
        self.assertFalse(
            [key for key in result["transactions"][0] if key.startswith("_account")]
        )

    def test_fidelity_transactions_imports_cap_gain_and_return_of_capital(self):
        # Roundhill-style payouts arrive as several Fidelity action lines on
        # the same day. The calendar uses shares × full DPS ($2,315.81); the
        # payments ledger previously kept only DIVIDEND RECEIVED ($1,519.25).
        content = "\n".join([
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)",
            '08/25/2026,ROTH IRA,DIVIDEND RECEIVED as of 08/25/2026,GDXW,ROUNDHILL ETF TRUST,Cash,,,0,0,1519.25',
            '08/25/2026,ROTH IRA,LONG-TERM CAP GAIN as of 08/25/2026,GDXW,ROUNDHILL ETF TRUST,Cash,,,0,0,500.00',
            '08/25/2026,ROTH IRA,SHORT-TERM CAP GAIN as of 08/25/2026,GDXW,ROUNDHILL ETF TRUST,Cash,,,0,0,200.00',
            '08/25/2026,ROTH IRA,RETURN OF CAPITAL as of 08/25/2026,GDXW,ROUNDHILL ETF TRUST,Cash,,,0,0,96.56',
            '08/25/2026,ROTH IRA,REINVESTMENT as of 08/25/2026,GDXW,ROUNDHILL ETF TRUST,Cash,10,50.00,0,0,-500.00',
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "History.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_fidelity_transactions_xlsx(str(path), path.name)

        dividends = [txn for txn in result["transactions"] if txn["type"] == "DIVIDEND"]
        drips = [txn for txn in result["transactions"] if txn["type"] == "BUY"]
        self.assertEqual(result["summary"]["dividends"], 4)
        self.assertEqual(result["summary"]["drip_detected"], 1)
        self.assertAlmostEqual(sum(txn["dividend_amount"] for txn in dividends), 2315.81, places=2)
        self.assertEqual({txn["notes"] for txn in dividends}, {
            "[acct:ROTH IRA] Dividend Received",
            "[acct:ROTH IRA] Long-Term Cap Gain",
            "[acct:ROTH IRA] Short-Term Cap Gain",
            "[acct:ROTH IRA] Return of Capital",
        })
        self.assertEqual(drips[0]["notes"], "[DRIP] Reinvestment")
        self.assertEqual(drips[0]["shares"], 10)

    def test_fidelity_transactions_captures_foreign_tax_withheld(self):
        content = "\n".join([
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)",
            '08/25/2026,ROTH IRA,FOREIGN TAX WITHHELD as of 08/25/2026,GDXW,ROUNDHILL ETF TRUST,Cash,,,0,0,-12.10',
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "History.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_fidelity_transactions_xlsx(str(path), path.name)
        self.assertEqual(result["summary"]["dividends"], 0)
        self.assertEqual(result["transactions"], [])
        self.assertEqual(result["summary"]["account_activity"], 1)
        self.assertEqual(result["account_activity"][0]["activity_type"], "TAX")
        self.assertEqual(result["account_activity"][0]["amount"], -12.10)

    def test_fidelity_transactions_preserves_corrections_and_filters_unpriced_trades(self):
        content = "\n".join([
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)",
            "08/25/2026,Fidelity IRA,DIVIDEND RECEIVED,AVDV,AVANTIS ETF,Cash,,,0,0,-12.10",
            "08/25/2026,Fidelity IRA,DIVIDEND RECEIVED,AVDV,AVANTIS ETF,Cash,,,0,0,0",
            "08/25/2026,Fidelity IRA,DIVIDEND RECEIVED,AVDV,AVANTIS ETF,Cash,,,0,0,12.10",
            "08/25/2026,Fidelity IRA,YOU BOUGHT,AVDV,AVANTIS ETF,Cash,2,,0,0,-200",
            "08/25/2026,Fidelity IRA,REINVESTMENT,AVDV,AVANTIS ETF,Cash,0.1,,0,0,-10",
            "08/25/2026,Fidelity IRA,YOU SOLD,AVDV,AVANTIS ETF,Cash,-1,105,-1,-0.25,103.75",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "History.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_fidelity_transactions_xlsx(str(path), path.name)

        self.assertEqual(result["summary"]["dividends"], 2)
        self.assertEqual(result["summary"]["sells"], 1)
        self.assertEqual(result["summary"]["buys"], 0)
        self.assertEqual(result["summary"]["filtered"], 3)
        self.assertEqual([t["dividend_amount"] for t in result["transactions"][:2]], [-12.10, 12.10])
        self.assertEqual(result["transactions"][2]["fees"], 1.25)

    def test_generic_dividend_correction_stays_negative(self):
        content = "\n".join([
            "Date,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes",
            "2026-02-03,DIVIDEND,SCHD,,,,-8.25,Correction",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generic-transactions.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_generic_transactions(str(path), path.name)

        self.assertEqual(result["transactions"][0]["dividend_amount"], -8.25)

    def test_generic_transactions_csv_parses_trades_dividends_and_drips(self):
        content = "\n".join([
            "Date,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes",
            "2026-01-15,BUY,SCHD,10,27.50,0,,Initial purchase",
            "2026-02-03,DIVIDEND,SCHD,,,,8.25,Cash dividend",
            "2026-02-03,DRIP,SCHD,0.30,27.50,0,,Reinvested shares",
            "2026-03-10,SELL,SCHD,2,29.00,0.05,,Partial sale",
            "not-a-date,BUY,SCHD,1,30.00,0,,Invalid row",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generic-transactions.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_generic_transactions(str(path), path.name)

        self.assertEqual(result["summary"]["buys"], 2)
        self.assertEqual(result["summary"]["sells"], 1)
        self.assertEqual(result["summary"]["dividends"], 1)
        self.assertEqual(result["summary"]["drip_detected"], 1)
        self.assertEqual(result["summary"]["filtered"], 1)
        self.assertEqual(result["source_format"], "generic_transactions")
        self.assertEqual(result["transactions"][0]["date"], "2026-01-15")
        self.assertEqual(result["transactions"][1]["dividend_amount"], 8.25)
        self.assertEqual(result["transactions"][2]["notes"], "[DRIP] Reinvested shares")
        self.assertEqual(result["transactions"][3]["fees"], 0.05)

    def test_generic_transactions_parses_ex_date_and_declared_coverage(self):
        content = "\n".join([
            "Date,Ex Date,Coverage Start,Coverage End,Type,Ticker,Dividend Amount",
            "2026-02-10,2026-02-02,2026-01-01,2026-03-31,DIVIDEND,SCHD,8.25",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generic-transactions.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_generic_transactions(str(path), path.name)

        self.assertEqual(result["transactions"][0]["ex_date"], "2026-02-02")
        self.assertEqual(
            result["distribution_coverage"],
            {"start_date": "2026-01-01", "end_date": "2026-03-31"},
        )

    def test_generic_transactions_xlsx_accepts_friendly_header_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generic-transactions.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Transactions"
            ws.append([
                "Transaction Date", "Action", "Symbol", "Quantity",
                "Price/Share", "Commission", "Cash Amount", "Memo",
            ])
            ws.append([
                "04/15/2026", "capital gain distribution", "JEPI",
                None, None, None, 12.34, "Long-term capital gain",
            ])
            wb.save(path)
            wb.close()

            result = parse_generic_transactions(str(path), path.name)

        self.assertEqual(result["summary"]["dividends"], 1)
        txn = result["transactions"][0]
        self.assertEqual(txn["type"], "DIVIDEND")
        self.assertEqual(txn["ticker"], "JEPI")
        self.assertEqual(txn["dividend_amount"], 12.34)

    def test_robinhood_unpriced_trade_is_filtered_but_acat_transfer_is_kept(self):
        content = "\n".join([
            "Activity Date,Instrument,Description,Trans Code,Quantity,Price,Amount",
            "06/02/2026,SCHD,Unpriced buy,BUY,2,,",
            "06/02/2026,SCHD,Transfer in,ACATI,2,,",
            "06/02/2026,SCHD,Priced buy,BUY,2,25,-50",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "robinhood.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_robinhood_transactions_csv(str(path), path.name)

        self.assertEqual(result["summary"]["filtered"], 1)
        self.assertEqual([t["price_per_share"] for t in result["transactions"]], [0.0, 25.0])
        self.assertEqual(result["summary"]["account_activity"], 1)
        self.assertEqual(
            result["account_activity"][0]["activity_type"],
            "SECURITY_TRANSFER_IN",
        )

    def test_shear_group_unpriced_trade_is_filtered(self):
        content = "\n".join([
            "Date,Activity,Symbol,Description,Quantity,Unit Price,Value",
            "06/02/2026,buy,SCHD,Unpriced buy,2,,",
            "06/02/2026,buy,SCHD,Priced buy,2,$25,-$50",
            "06/03/2026,withdrawal,,Cash withdrawal,,,-$100",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shear.csv"
            path.write_text(content, encoding="utf-8")
            result = parse_shear_group_activity(str(path), path.name)

        self.assertEqual(result["summary"]["filtered"], 1)
        self.assertEqual(result["transactions"][0]["price_per_share"], 25.0)
        self.assertEqual(result["summary"]["account_activity"], 1)
        self.assertEqual(result["account_activity"][0]["activity_type"], "WITHDRAWAL")

    def test_shear_group_positions_accepts_csv_export(self):
        content = "\n".join([
            "Account Number,Account Name,Account Nick Name,Symbol/CUSIP,Description,Quantity,Price ($),Day Change ($),Value ($),Price as Of,Unit Cost,Cost Basis ($),Unrealized G/L ($),Unrealized G/L (%),Held In,Security Type Description",
            '45514950,PRESSER JAMES,PRESSER JAMES,DGRW,WISDOMTREE U S QUALITY DIVIDEND GROWTH ETF,57.00 ,$96.33 ,$3.14,"$5,490.81 ",04:15 PM ET,$60.27 ,"$3,435.25 ","$2,055.56",59.84%,CASH,Mutual Fund - Closed-end',
            '45514950,PRESSER JAMES,PRESSER JAMES,9999227,Insured Cash Account,"1,661.34 ",$1.00 ,-,"$1,661.34 ",5/22/26 03:00 AM ET,-,-,-,-,CASH,Money Market',
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Positions.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_shear_group_positions(str(path), path.name)

        self.assertEqual(result["summary"]["holdings"], 1)
        self.assertEqual(result["summary"]["cash"], 1661.34)
        position = result["positions"][0]
        self.assertEqual(position["ticker"], "DGRW")
        self.assertEqual(position["purchase_value"], 3435.25)
        self.assertAlmostEqual(position["cost_per_share"], 3435.25 / 57.0)

    def test_shear_group_positions_cleans_excel_line_breaks_from_fund_names(self):
        content = "\n".join([
            "Account Number,Account Name,Account Nick Name,Symbol/CUSIP,Description,Quantity,Price ($),Value ($),Unit Cost,Cost Basis ($),Unrealized G/L ($),Security Type Description",
            '45514950,PRESSER JAMES,PRESSER JAMES,JPME,"JPMORGAN_x000d_\nDIVERSIFIED RETURN U S_x000D_\nMID CAP EQUITY ETF",10,$114.00,"$1,140.00",$104.00,"$1,040.00",$100.00,ETF',
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Positions.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_shear_group_positions(str(path), path.name)

        self.assertEqual(
            result["positions"][0]["description"],
            "JPMORGAN DIVERSIFIED RETURN U S MID CAP EQUITY ETF",
        )

    def test_shear_group_activity_feeds_gains_losses_transactions(self):
        content = "\n".join([
            "Date,Activity,Symbol,Description,Quantity,Unit Price,Value,Held In,Account Nickname,Account Number",
            "1/07/2026,buy,RSP,INVESCO S&P 500 EQUAL WEIGHT ETF,122,$195.83,-$23891.11,cash,PRESSER JAMES,45514950",
            "1/07/2026,sell,KOMP,STATE STREET SPDR S&P KENSHO NEW ECONOMIES COMPOSITE ETF,-11,$63.77,$701.47,cash,PRESSER JAMES,45514950",
            "4/29/2026,cash dividend,DHS,WISDOMTREE U S HIGH DIVIDEND ETF,-,-,$56.30,cash,PRESSER JAMES,45514950",
            "4/29/2026,dividend reinvest,WOBDX,JPMORGAN CORE BOND CL I,12.392,$10.33,-$128.01,cash,PRESSER JAMES,45514950",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Activity.csv"
            path.write_text(content, encoding="utf-8")

            result = parse_shear_group_activity(str(path), path.name)

        self.assertEqual(result["summary"]["buys"], 2)
        self.assertEqual(result["summary"]["sells"], 1)
        self.assertEqual(result["summary"]["dividends"], 1)
        sell = [t for t in result["transactions"] if t["type"] == "SELL"][0]
        self.assertEqual(sell["ticker"], "KOMP")
        self.assertEqual(sell["shares"], 11)
        self.assertEqual(sell["price_per_share"], 63.77)


class ImportedDividendReplaceTest(unittest.TestCase):
    def test_larger_same_day_import_replaces_partial_broker_row(self):
        replace = app_module._should_replace_imported_dividend
        self.assertTrue(replace("fidelity_transactions", 1519.25, 2315.81))
        self.assertFalse(replace("fidelity_transactions", 2315.81, 1519.25))
        self.assertFalse(replace("fidelity_transactions", 2315.81, 2315.81))
        self.assertTrue(replace("refresh_estimate", 2315.81, 1519.25))

    def test_smaller_same_day_import_from_another_fidelity_account_is_added(self):
        additional = app_module._imported_dividend_is_additional
        self.assertTrue(additional(
            "[acct:ROTH IRA] Dividend Received", 1519.25,
            "[acct:INDIVIDUAL] Dividend Received", 796.56,
        ))
        self.assertFalse(additional(
            "[acct:ROTH IRA] Dividend Received", 1519.25,
            "[acct:ROTH IRA] Dividend Received", 1519.25,
        ))
        self.assertFalse(additional(
            "[acct:ROTH IRA] Dividend Received", 2315.81,
            "[acct:ROTH IRA] Dividend Received", 1519.25,
        ))


if __name__ == "__main__":
    unittest.main()
