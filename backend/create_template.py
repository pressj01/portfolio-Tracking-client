"""Generate downloadable import templates."""
import csv
from datetime import date
import os

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation

TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'portfolio_upload_template.xlsx')
GENERIC_TRANSACTIONS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'generic_transactions_template.xlsx')
ETRADE_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'etrade_positions_template.csv')
SCHWAB_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'schwab_positions_template.csv')
SCHWAB_TRANSACTIONS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'schwab_transactions_template.csv')
ETRADE_TRANSACTIONS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'etrade_transactions_template.xlsx')
SNOWBALL_HOLDINGS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'snowball_holdings_template.csv')
FIDELITY_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'fidelity_positions_template.xlsx')
FIDELITY_TRANSACTIONS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'fidelity_transactions_template.xlsx')
FIDELITY_401K_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'fidelity_401k_history_template.csv')
ROBINHOOD_TRANSACTIONS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'robinhood_transactions_template.csv')
ROBINHOOD_HOLDINGS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'robinhood_holdings_template.csv')
IB_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'interactive_brokers_positions_template.csv')
IB_TRANSACTIONS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'interactive_brokers_transactions_template.csv')
RBC_HOLDINGS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'rbc_holdings_template.csv')
RBC_ACTIVITY_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'rbc_activity_template.csv')
WELLS_FARGO_POSITIONS_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'wells_fargo_positions_template.csv')
WELLS_FARGO_ACTIVITY_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), '..', 'templates', 'wells_fargo_activity_template.csv')


def _write_csv_template(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)
    return path


def _create_etrade_transaction_template(path, title, total_label, sample_rows, guidance_lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Transactions"

    ws["A1"] = title
    ws["A3"] = "Account Activity for <E*TRADE Account Name> from 03/01/2026 to 04/13/2026"
    ws["A5"] = total_label

    headers = [
        "Activity/Trade Date",
        "Transaction Date",
        "Settlement Date",
        "Activity Type",
        "Description",
        "Symbol",
        "Cusip",
        "Quantity #",
        "Price $",
        "Amount $",
        "Commission",
        "Category",
        "Note",
    ]

    header_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=7, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row_idx, row in enumerate(sample_rows, 8):
        for col_idx, value in enumerate(row, 1):
            ws.cell(row=row_idx, column=col_idx, value=value)

    widths = {
        "A": 18, "B": 18, "C": 18, "D": 18, "E": 46,
        "F": 12, "G": 12, "H": 12, "I": 12, "J": 12,
        "K": 12, "L": 12, "M": 12,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ins = wb.create_sheet("Instructions")
    ins["A1"] = "Field"
    ins["B1"] = "How the importer uses it"
    ins["C1"] = "Notes"
    for cell in ins[1]:
        cell.fill = header_fill
        cell.font = header_font

    instruction_rows = [
        ("Sheet layout", "The importer reads the first sheet only.", "Keep the E*TRADE transaction header row in the file."),
        ("Activity Type", "Required", "Used to detect buys, sells, dividends, DRIPs, and ignored cash rows."),
        ("Symbol", "Required", "Ticker symbol. Invalid or blank tickers are skipped."),
        ("Activity/Trade Date", "Required", "Accepts MM/DD/YY, MM/DD/YYYY, or YYYY-MM-DD."),
        ("Quantity #", "Used for buys, sells, and DRIP reinvestments", "Leave blank for cash-only dividend rows."),
        ("Price $", "Used for buys, sells, and DRIP reinvestments", "Leave blank for cash-only dividend rows."),
        ("Amount $", "Used for dividend cash amounts and for matching export totals", "Negative amounts usually indicate cash outflow / reinvestment."),
        ("Commission", "Imported as fees for buys, sells, dividends, and DRIPs", "Leave 0.00 if no commission was charged."),
    ]
    for row_idx, row in enumerate(instruction_rows, 2):
        for col_idx, value in enumerate(row, 1):
            ins.cell(row=row_idx, column=col_idx, value=value)

    extra_start = len(instruction_rows) + 3
    ins.cell(row=extra_start, column=1, value="Template guidance")
    ins.cell(row=extra_start, column=1).font = Font(bold=True)
    for offset, line in enumerate(guidance_lines, 1):
        ins.cell(row=extra_start + offset, column=1, value=f"- {line}")

    ins.column_dimensions["A"].width = 24
    ins.column_dimensions["B"].width = 34
    ins.column_dimensions["C"].width = 74

    wb.save(path)
    return path


def create_template():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Portfolio"

    # All columns the app supports — required columns first, then optional
    headers = [
        # Required
        "Ticker", "Shares",
        # Core pricing
        "Price Paid", "Current Price",
        # Holdings info
        "Description", "Type", "Date Purchased",
        # Gain/loss
        "Purchase Value", "Current Value", "Gain/Loss", "Gain/Loss %", "% Change",
        # Dividend info
        "Div/Share", "Frequency", "Ex-Div Date", "Pay Date", "DRIP",
        "Div Paid", "Est. Annual Pmt", "Monthly Income",
        # Yield
        "Yield On Cost", "Current Yield", "% of Account",
        # Dividend tracking
        "YTD Divs", "Total Divs Received", "Paid For Itself",
        # Reinvestment
        "Cash Not Reinvest", "Cash Reinvested",
        "Shares from Div", "Shares/Year", "Shares/Month",
        # Withdrawal
        "8% Annual Wdraw", "8% Monthly Wdraw",
        # Category
        "Category",
    ]

    header_font = Font(bold=True, color="FFFFFF", size=11)
    required_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    optional_fill = PatternFill(start_color="37474F", end_color="37474F", fill_type="solid")
    thin_border = Border(bottom=Side(style="thin", color="90CAF9"))

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = required_fill if col <= 2 else optional_fill
        cell.alignment = Alignment(horizontal="center")

    # Example rows (only filling key columns, leaving optional ones blank)
    examples = [
        {"Ticker": "JEPI", "Shares": 100, "Price Paid": 55.50, "Current Price": 57.20,
         "Description": "JPMorgan Equity Premium Income ETF", "Type": "ETF",
         "Div/Share": 0.45, "Frequency": "M", "Ex-Div Date": "03/01/25", "DRIP": "Y",
         "Date Purchased": "2024-01-15", "YTD Divs": 135.00, "Total Divs Received": 540.00,
         "Category": "Anchors"},
        {"Ticker": "SCHD", "Shares": 50, "Price Paid": 78.20, "Current Price": 82.50,
         "Description": "Schwab US Dividend Equity ETF", "Type": "ETF",
         "Div/Share": 0.62, "Frequency": "Q", "Ex-Div Date": "03/15/25", "DRIP": "N",
         "Date Purchased": "2023-06-01", "YTD Divs": 31.00, "Total Divs Received": 186.00,
         "Category": "Growth"},
        {"Ticker": "O", "Shares": 25, "Price Paid": 52.00, "Current Price": 55.80,
         "Description": "Realty Income Corp", "Type": "REIT",
         "Div/Share": 0.26, "Frequency": "M", "Ex-Div Date": "02/28/25", "DRIP": "Y",
         "Date Purchased": "2024-03-10", "YTD Divs": 19.50, "Total Divs Received": 78.00,
         "Category": "Boosters"},
    ]
    for row_idx, example in enumerate(examples, 2):
        for col_idx, header in enumerate(headers, 1):
            val = example.get(header)
            if val is not None:
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.border = thin_border

    # Column widths
    for i, header in enumerate(headers, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(len(header) + 4, 12)

    # ── Additional portfolio sheets (2-12) ─────────────────────────────────────
    for sheet_num in range(2, 13):
        ps = wb.create_sheet(f"Portfolio {sheet_num}")
        for col, header in enumerate(headers, 1):
            cell = ps.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = required_fill if col <= 2 else optional_fill
            cell.alignment = Alignment(horizontal="center")
        for i, header in enumerate(headers, 1):
            ps.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(len(header) + 4, 12)

    # ── Instructions sheet ─────────────────────────────────────────────────────
    ins = wb.create_sheet("Instructions")
    instructions = [
        ("Column", "Required", "Description"),
        ("Ticker", "YES", "Stock/ETF ticker symbol (e.g., JEPI, SCHD, O)"),
        ("Shares", "YES", "Number of shares owned"),
        ("Price Paid", "No", "Average cost basis per share (defaults to current market price if blank)"),
        ("Current Price", "No", "Current market price per share (auto-fetched from Yahoo Finance if blank)"),
        ("Description", "No", "Security name/description (auto-fetched if blank)"),
        ("Type", "No", "Asset type: ETF, EQUITY, CEF, BDC, REIT (auto-detected if blank)"),
        ("Date Purchased", "No", "Date the position was purchased (YYYY-MM-DD format)"),
        ("Purchase Value", "No", "Total cost basis (auto-calculated as Price Paid x Shares if blank)"),
        ("Current Value", "No", "Total current value (auto-calculated as Current Price x Shares if blank)"),
        ("Gain/Loss", "No", "Dollar gain or loss (auto-calculated if blank)"),
        ("Gain/Loss %", "No", "Percentage gain or loss (auto-calculated if blank)"),
        ("% Change", "No", "Price change percentage (auto-calculated if blank)"),
        ("Div/Share", "No", "Dividend per share amount (auto-fetched from Yahoo Finance if blank)"),
        ("Frequency", "No", "Dividend frequency: W=Weekly, M=Monthly, Q=Quarterly, SA=Semi-Annual, A=Annual"),
        ("Ex-Div Date", "No", "Last ex-dividend date (auto-fetched if blank)"),
        ("Pay Date", "No", "Dividend payment date (auto-estimated as ex-div + 3 weeks if blank)"),
        ("DRIP", "No", "Dividend reinvestment: Y=Yes, N=No (defaults to N)"),
        ("Div Paid", "No", "Cash amount of one dividend payment for your current share count"),
        ("Est. Annual Pmt", "No", "Estimated annual dividend payment (auto-calculated as Div/Share x Shares if blank)"),
        ("Monthly Income", "No", "Approximate monthly dividend income (auto-calculated if blank)"),
        ("Yield On Cost", "No", "Annual yield based on price paid (auto-calculated if blank)"),
        ("Current Yield", "No", "Annual yield based on current price (auto-calculated if blank)"),
        ("% of Account", "No", "Position weight as percentage of total portfolio"),
        ("YTD Divs", "No", "Year-to-date dividends received"),
        ("Total Divs Received", "No", "Total lifetime dividends received from this position"),
        ("Paid For Itself", "No", "Ratio of total dividends received to purchase value"),
        ("Cash Not Reinvest", "No", "Cash dividends not reinvested"),
        ("Cash Reinvested", "No", "Total cash dividends that were reinvested"),
        ("Shares from Div", "No", "Number of shares acquired through DRIP"),
        ("Shares/Year", "No", "Shares bought per year from dividends"),
        ("Shares/Month", "No", "Shares bought per month from dividends"),
        ("8% Annual Wdraw", "No", "Annual withdrawal amount at 8% rate"),
        ("8% Monthly Wdraw", "No", "Monthly withdrawal amount at 8% rate"),
        ("Category", "No", "Category name to assign this ticker to (e.g., Anchors, Boosters, Growth). Creates category if it doesn't exist."),
    ]
    for row_idx, (a, b, c) in enumerate(instructions, 1):
        cell_a = ins.cell(row=row_idx, column=1, value=a)
        cell_b = ins.cell(row=row_idx, column=2, value=b)
        cell_c = ins.cell(row=row_idx, column=3, value=c)
        if row_idx == 1:
            for cell in (cell_a, cell_b, cell_c):
                cell.font = header_font
                cell.fill = required_fill
        elif b == "YES":
            cell_b.font = Font(bold=True, color="FF6B6B")

    ins.column_dimensions['A'].width = 22
    ins.column_dimensions['B'].width = 10
    ins.column_dimensions['C'].width = 80

    os.makedirs(os.path.dirname(TEMPLATE_PATH), exist_ok=True)
    wb.save(TEMPLATE_PATH)
    return TEMPLATE_PATH


def create_generic_transactions_template():
    """Create the broker-neutral transaction history workbook."""
    os.makedirs(os.path.dirname(GENERIC_TRANSACTIONS_TEMPLATE_PATH), exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A2"

    headers = [
        "Date",
        "Ex Date",
        "Coverage Start",
        "Coverage End",
        "Type",
        "Ticker",
        "Shares",
        "Price Per Share",
        "Fees",
        "Amount",
        "Split Ratio",
        "Notes",
    ]
    coverage_start = date(2026, 1, 14)
    coverage_end = date(2026, 3, 12)
    sample_rows = [
        [date(2026, 1, 14), None, coverage_start, coverage_end, "DEPOSIT", None, None, None, None, 5000.00, None, "Transfer from checking"],
        [date(2026, 1, 15), None, coverage_start, coverage_end, "BUY", "SCHD", 10, 27.50, 0.00, None, None, "Initial purchase"],
        [date(2026, 2, 3), date(2026, 1, 30), coverage_start, coverage_end, "DIVIDEND", "SCHD", None, None, None, 8.25, None, "Cash dividend received"],
        [date(2026, 2, 3), None, coverage_start, coverage_end, "DRIP", "SCHD", 0.30, 27.50, 0.00, None, None, "Dividend reinvestment shares"],
        [date(2026, 2, 20), None, coverage_start, coverage_end, "TRANSFER IN", "JEPI", 20, None, None, None, None, "Shares moved from another broker"],
        [date(2026, 3, 10), None, coverage_start, coverage_end, "SELL", "SCHD", 2, 29.00, 0.05, None, None, "Partial sale"],
        [date(2026, 3, 12), None, coverage_start, coverage_end, "WITHDRAWAL", None, None, None, None, 250.00, None, "Transfer to checking"],
    ]

    header_fill = PatternFill(start_color="0F3D63", end_color="0F3D63", fill_type="solid")
    header_font = Font(name="Aptos", bold=True, color="FFFFFF", size=11)
    input_font = Font(name="Aptos", color="0000FF", size=10)
    bottom_border = Border(bottom=Side(style="thin", color="B8C7D1"))

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row_idx, row in enumerate(sample_rows, 2):
        for col_idx, value in enumerate(row, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.font = input_font
            cell.border = bottom_border
            cell.alignment = Alignment(
                horizontal="left" if col_idx in {5, 6, 12} else "right"
            )

    ws.auto_filter.ref = f"A1:L{len(sample_rows) + 1}"
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 16
    ws.column_dimensions["F"].width = 12
    ws.column_dimensions["G"].width = 14
    ws.column_dimensions["H"].width = 18
    ws.column_dimensions["I"].width = 12
    ws.column_dimensions["J"].width = 19
    ws.column_dimensions["K"].width = 14
    ws.column_dimensions["L"].width = 34
    ws.column_dimensions["A"].number_format = "yyyy-mm-dd"
    # Text, so a typed 20:1 stays a ratio instead of becoming the time 20:01.
    ws.column_dimensions["K"].number_format = "@"
    for row_idx in range(2, len(sample_rows) + 2):
        for col_idx in (1, 2, 3, 4):
            ws.cell(row=row_idx, column=col_idx).number_format = "yyyy-mm-dd"
        ws.cell(row=row_idx, column=7).number_format = "#,##0.0000"
        for col_idx in (8, 9, 10):
            ws.cell(row=row_idx, column=col_idx).number_format = "$#,##0.00;[Red]($#,##0.00);-"
        ws.cell(row=row_idx, column=11).number_format = "@"

    type_validation = DataValidation(
        type="list",
        formula1=(
            '"BUY,SELL,DIVIDEND,DRIP,DEPOSIT,WITHDRAWAL,TRANSFER IN,TRANSFER OUT,'
            'FEE,INTEREST,SPLIT,REVERSE SPLIT"'
        ),
        allow_blank=False,
    )
    type_validation.error = (
        "Choose BUY, SELL, DIVIDEND, DRIP, DEPOSIT, WITHDRAWAL, TRANSFER IN, "
        "TRANSFER OUT, FEE, INTEREST, SPLIT, or REVERSE SPLIT."
    )
    type_validation.errorTitle = "Invalid transaction type"
    type_validation.prompt = "Select the kind of transaction."
    type_validation.promptTitle = "Transaction type"
    ws.add_data_validation(type_validation)
    type_validation.add("E2:E1001")

    ins = wb.create_sheet("Instructions")
    ins.sheet_view.showGridLines = False
    ins.freeze_panes = "A6"
    ins.merge_cells("A1:D1")
    ins["A1"] = "Generic Transactions Import Template"
    ins["A1"].fill = header_fill
    ins["A1"].font = Font(name="Aptos Display", bold=True, color="FFFFFF", size=16)
    ins["A1"].alignment = Alignment(horizontal="left")
    ins.row_dimensions[1].height = 28

    ins.merge_cells("A3:D3")
    ins["A3"] = (
        "Import one portfolio at a time. Select the destination portfolio in the app, "
        "preview the file, then import it."
    )
    ins["A3"].fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    ins["A3"].font = Font(name="Aptos", bold=True, color="7F6000")
    ins["A3"].alignment = Alignment(wrap_text=True, vertical="center")
    ins.row_dimensions[3].height = 34

    instruction_headers = ["Column", "Required", "How it is used", "Accepted values / example"]
    instruction_rows = [
        ["Date", "Yes", "Transaction, trade, or payment date.", "2026-01-15 or 01/15/2026"],
        ["Ex Date", "Dividends (recommended)", "Ex-dividend date used for investment-performance timing; cash totals still use Date.", "2026-01-30"],
        ["Coverage Start", "Recommended", "First date for which this file contains complete broker activity and distributions.", "2026-01-01"],
        ["Coverage End", "Recommended", "Last date for which this file contains complete broker activity and distributions.", "2026-03-31"],
        [
            "Type", "Yes", "Determines how the row affects holdings, income, and account cash flows.",
            "BUY, SELL, DIVIDEND, DRIP, DEPOSIT, WITHDRAWAL, TRANSFER IN, TRANSFER OUT, FEE, "
            "INTEREST, SPLIT, or REVERSE SPLIT",
        ],
        [
            "Ticker", "Securities only",
            "Security ticker, trimmed and uppercased. Leave blank for DEPOSIT, WITHDRAWAL, FEE, and INTEREST.",
            "SCHD",
        ],
        [
            "Shares", "Trades and transfers",
            "Positive share quantity for BUY, SELL, DRIP, TRANSFER IN, and TRANSFER OUT.",
            "10 or 0.3250",
        ],
        [
            "Price Per Share", "Trades only",
            "Execution price for BUY, SELL, and DRIP. Optional for transfers; blank values them at that day's close.",
            "27.50",
        ],
        ["Fees", "No", "Commission or transaction fee; blank defaults to zero.", "0.00"],
        [
            "Amount", "Cash rows",
            "Total cash for DIVIDEND, DEPOSIT, WITHDRAWAL, FEE, and INTEREST rows. Enter it as a "
            "positive number; the type decides whether money came in or went out (INTEREST "
            "keeps its sign, so margin interest charged can be negative).",
            "8.25 or 5000",
        ],
        [
            "Split Ratio", "SPLIT rows",
            "New shares per old share. The cost-basis ledger does not adjust for splits, so a "
            "SPLIT row restates that ticker's earlier BUY, SELL, and DRIP rows in post-split "
            "shares: shares are multiplied by the ratio and the price divided by it, leaving the "
            "cost unchanged. Rows dated before the split are restated, as are rows on the same "
            "date listed above the SPLIT row. Dividends are left as they are. A REVERSE SPLIT "
            "row accepts the ratio either way round.",
            "20:1 or 20 (20-for-1); 1:10 or 0.1 (1-for-10)",
        ],
        ["Notes", "No", "Optional description saved with the transaction.", "Initial purchase"],
    ]
    for col_idx, value in enumerate(instruction_headers, 1):
        cell = ins.cell(row=5, column=col_idx, value=value)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row_idx, row in enumerate(instruction_rows, 6):
        for col_idx, value in enumerate(row, 1):
            cell = ins.cell(row=row_idx, column=col_idx, value=value)
            cell.font = Font(name="Aptos", size=10)
            cell.border = bottom_border
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    note_row = len(instruction_rows) + 7
    ins.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=4)
    ins.cell(row=note_row, column=1, value=(
        "BUY, SELL, and DRIP rows update positions when the transaction ledger is the "
        "portfolio's source of truth. If current holdings already exist, the import keeps "
        "those share counts and adds the transactions for history, cost-basis support, "
        "dividend tracking, and realized gains—matching broker transaction imports."
    ))
    ins.cell(row=note_row, column=1).fill = PatternFill(
        start_color="DDEBF7", end_color="DDEBF7", fill_type="solid"
    )
    ins.cell(row=note_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ins.row_dimensions[note_row].height = 58

    alpha_row = note_row + 2
    ins.merge_cells(start_row=alpha_row, start_column=1, end_row=alpha_row, end_column=4)
    ins.cell(row=alpha_row, column=1, value=(
        "Account Alpha on the Dashboard: DEPOSIT, WITHDRAWAL, TRANSFER IN, and TRANSFER OUT rows "
        "let the app separate money you added or took out from what the account earned. When a "
        "file contains any of these rows, the app treats the file's first-to-last date as a "
        "complete record of money in and out, so include every deposit and withdrawal for that "
        "stretch. A period with no money movements can be marked complete on the Holdings "
        "screen under Deposits & Withdrawals."
    ))
    ins.cell(row=alpha_row, column=1).fill = PatternFill(
        start_color="E2EFDA", end_color="E2EFDA", fill_type="solid"
    )
    ins.cell(row=alpha_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ins.row_dimensions[alpha_row].height = 72

    ins.column_dimensions["A"].width = 22
    ins.column_dimensions["B"].width = 16
    ins.column_dimensions["C"].width = 58
    ins.column_dimensions["D"].width = 34

    wb.save(GENERIC_TRANSACTIONS_TEMPLATE_PATH)
    return GENERIC_TRANSACTIONS_TEMPLATE_PATH


def create_etrade_template():
    """Create a CSV template that matches the exact E*TRADE positions import shape.

    E*TRADE's own download has no security name, so the template adds a
    Description column after Symbol: what is typed there becomes the holding's
    description, as Schwab's Description column does.
    """
    os.makedirs(os.path.dirname(ETRADE_TEMPLATE_PATH), exist_ok=True)

    rows = [
        ["Account Summary"],
        ["Account", "Net Account Value", "Day's Gain", "Day's Gain %", "Market Value", "Total Gain", "Total Gain %", "Cash Purchasing Power"],
        ["<E*TRADE Account Name>", "6553.45", "0.00", "0.00%", "5720.00", "170.00", "3.06%", "833.45"],
        [],
        ["View Summary - Dividends"],
        [
            "Symbol",
            "Description",
            "Price Paid $",
            "Last Price $",
            "Change %",
            "Day's Gain $",
            "Qty #",
            "Total Gain $",
            "Total Gain %",
            "Value $",
            "Ex-Div Date",
            "Dividend Pay Date",
            "Dividend Yield %",
            "Dividend",
            "Annual Dividend",
            "Total Cost",
        ],
        [
            "JEPI",
            "JPMorgan Equity Premium Income ETF",
            "55.5000",
            "57.2000",
            "0.45%",
            "25.00",
            "100.0000",
            "170.00",
            "3.06%",
            "5720.00",
            "04/01/2026",
            "04/05/2026",
            "7.50%",
            "0.55",
            "6.60",
            "5550.00",
        ],
        ["CASH", "", "", "", "", "", "", "", "", "833.45", "", "", "", "", "", ""],
        ["TOTAL", "", "", "", "", "", "", "", "", "6553.45", "", "", "", "", "", ""],
    ]

    with open(ETRADE_TEMPLATE_PATH, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)

    return ETRADE_TEMPLATE_PATH


def create_schwab_template():
    """Create a CSV template that matches the exact Schwab positions import shape."""
    os.makedirs(os.path.dirname(SCHWAB_TEMPLATE_PATH), exist_ok=True)

    rows = [
        ['Positions for account <Charles Schwab Account Name>'],
        [],
        [
            "Symbol",
            "Description",
            "Qty (Quantity)",
            "Price",
            "Price Change $",
            "Price Change %",
            "Mkt Val (Market Value)",
            "Day Change $",
            "Day Change %",
            "Cost Basis",
            "Gain $ (Gain/Loss $)",
            "Gain % (Gain/Loss %)",
            "Reinvest?",
            "Capital Gains?",
            "% Of Account",
            "Div Yld (Dividend Yield)",
            "Last Dividend",
            "Ex-Div Date",
            "P/E Ratio",
            "52 Week Low",
            "52 Week High",
            "Volume",
            "Intrinsic Value",
            "In The Money",
            "Security Type",
            "Asset Type",
            "Cost/Share",
        ],
        [
            "SCHD",
            "Schwab U.S. Dividend Equity ETF",
            "50",
            "$82.50",
            "$0.35",
            "0.43%",
            "$4,125.00",
            "$17.50",
            "0.43%",
            "$3,910.00",
            "$215.00",
            "5.50%",
            "No",
            "No",
            "10.92%",
            "3.01%",
            "$0.62",
            "03/27/2026",
            "",
            "$68.53",
            "$87.00",
            "1234567",
            "",
            "",
            "ETF",
            "ETF",
            "$78.20",
        ],
        [
            "JEPI",
            "JPMorgan Equity Premium Income ETF",
            "100",
            "$57.20",
            "$0.18",
            "0.32%",
            "$5,720.00",
            "$18.00",
            "0.32%",
            "$5,550.00",
            "$170.00",
            "3.06%",
            "Yes",
            "No",
            "15.15%",
            "7.50%",
            "$0.55",
            "04/01/2026",
            "",
            "$49.00",
            "$60.88",
            "2345678",
            "",
            "",
            "ETF",
            "ETF",
            "$55.50",
        ],
        [
            "Cash & Cash Investments",
            "",
            "",
            "",
            "",
            "",
            "$833.45",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "Cash",
            "Cash",
            "",
        ],
        [
            "Positions Total",
            "",
            "",
            "",
            "",
            "",
            "$10,678.45",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
    ]

    return _write_csv_template(SCHWAB_TEMPLATE_PATH, rows)


def create_schwab_transactions_template():
    """Create a CSV template that matches the Schwab transactions import shape."""
    rows = [
        ["Date", "Action", "Symbol", "Description", "Quantity", "Price", "Fees & Comm", "Amount"],
        ["03/06/2026", "Buy", "SCHD", "Schwab U.S. Dividend Equity ETF", "25", "$82.15", "$0.00", "($2,053.75)"],
        ["03/20/2026", "Cash Dividend", "SCHD", "Schwab U.S. Dividend Equity ETF", "", "", "$0.00", "$31.00"],
        ["03/20/2026", "Reinvest Shares", "JEPI", "JPMorgan Equity Premium Income ETF", "0.9621", "$57.20", "$0.00", "($55.05)"],
        ["03/27/2026", "Sell", "DIVO", "Amplify CWP Enhanced Dividend Income ETF", "10", "$41.25", "$0.00", "$412.50"],
        ["03/31/2026", "Reinvestment Adj", "JEPI", "JPMorgan Equity Premium Income ETF", "-0.0100", "$57.20", "$0.00", "$0.00"],
    ]
    return _write_csv_template(SCHWAB_TRANSACTIONS_TEMPLATE_PATH, rows)


def create_fidelity_template():
    """Create an XLSX template that matches the Fidelity positions import shape."""
    os.makedirs(os.path.dirname(FIDELITY_TEMPLATE_PATH), exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Position"

    headers = [
        "Account Number", "Account Name", "Symbol", "Description", "Last Price",
        " Change $", "Today's gain/loss $", " Today's gain/loss %", "Total gain/loss $",
        " Total gain/loss %", "Current value", "Cost basis total", " Average cost basis",
        "% of account", "Quantity", "Ex-date", "Amount per share", "Pay date", "Dist. yield",
        " Distribution yield as of", "SEC yield", " SEC yield as of", "Est. annual income",
        "Morningstar overall rating", "52-week high date",
    ]
    sample_rows = [
        ["XXXXXXXXX", "<Fidelity Account Name>", "SPAXX**", "HELD IN MONEY MARKET", "", "", "", "", "", "", 386.87, "", "", 0.0031, "", "", "", "", "--", "--", 0.0326, "Apr-14-2026", "--", "", ""],
        ["XXXXXXXXX", "<Fidelity Account Name>", "AAPL", "APPLE INC", 258.83, -0.37, -10.69, -0.0015, 677.95, 0.0997531, 7474.23, 6796.28, 235.3527, 0.0608, 28.877, "Feb-09-2026", 0.26, "Feb-12-2026", 0.004, "Apr-13-2026", "--", "--", 30.03, "", "Dec-03-2025"],
        ["XXXXXXXXX", "<Fidelity Account Name>", "AVGO", "BROADCOM INC COM", 380.78, 1.03, 11.87, 0.0027, 457.02, 0.1162, 4388.48, 3931.46, 341.12, 0.0357, 11.525, "Mar-23-2026", 0.65, "Mar-31-2026", 0.0068, "Apr-13-2026", "--", "--", 29.96, "", "Dec-10-2025"],
    ]

    header_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row_idx, row in enumerate(sample_rows, 2):
        for col_idx, value in enumerate(row, 1):
            ws.cell(row=row_idx, column=col_idx, value=value)

    widths = {
        "A": 16, "B": 18, "C": 12, "D": 42, "E": 12, "F": 11, "G": 17, "H": 18, "I": 17,
        "J": 17, "K": 14, "L": 15, "M": 17, "N": 12, "O": 12, "P": 14, "Q": 16, "R": 14,
        "S": 12, "T": 18, "U": 12, "V": 16, "W": 18, "X": 18, "Y": 16,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ins = wb.create_sheet("Instructions")
    ins["A1"] = "Field"
    ins["B1"] = "How the importer uses it"
    ins["C1"] = "Notes"
    for cell in ins[1]:
        cell.fill = header_fill
        cell.font = header_font

    instruction_rows = [
        ("Account Name", "Used for broker-specific portfolio validation", "Fidelity exports often show a generic account type such as IRA."),
        ("Symbol", "Required", "Ticker symbol. Cash rows like SPAXX** are filtered out."),
        ("Description", "Imported", "Security description shown in holdings."),
        ("Quantity", "Required for holdings rows", "Rows without a positive quantity are treated as cash/filtered."),
        ("Last Price", "Imported", "Current price per share."),
        ("Current value", "Required", "Current market value for the holding."),
        ("Cost basis total", "Imported", "Used as purchase value / cost basis."),
        ("Average cost basis", "Imported", "Used as cost per share when available."),
        ("Amount per share", "Imported when present", "Stored as the current dividend per share."),
        ("Dist. yield", "Imported when present", "Fidelity exports it as a fraction, which the importer converts to a percent."),
        ("Ex-date / Pay date / Est. annual income", "Imported when present", "Optional dividend metadata used only if the workbook includes it."),
    ]
    for row_idx, row in enumerate(instruction_rows, 2):
        for col_idx, value in enumerate(row, 1):
            ins.cell(row=row_idx, column=col_idx, value=value)

    ins.column_dimensions["A"].width = 24
    ins.column_dimensions["B"].width = 34
    ins.column_dimensions["C"].width = 84

    wb.save(FIDELITY_TEMPLATE_PATH)
    return FIDELITY_TEMPLATE_PATH


def create_fidelity_transactions_template():
    """Create an XLSX template that matches the Fidelity transactions import shape."""
    os.makedirs(os.path.dirname(FIDELITY_TRANSACTIONS_TEMPLATE_PATH), exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Transactions"

    headers = [
        "Run Date", "Action", "Symbol", "Description", "Type", "Price ($)", "Quantity",
        "Commission ($)", "Fees ($)", "Accrued Interest ($)", "Amount ($)",
        "Cash Balance ($)", "Settlement Date",
    ]
    sample_rows = [
        ["", "", "", "", "", "", "", "", "", "", "", "", ""],
        ["", "", "", "", "", "", "", "", "", "", "", "", ""],
        headers,
        ["04/13/2026", "YOU BOUGHT APPLE INC (AAPL) (Cash)", "AAPL", "APPLE INC", "Cash", 180.25, 5, 0.00, 0.00, "", -901.25, 1250.00, "04/14/2026"],
        ["04/10/2026", "DIVIDEND RECEIVED as of Apr-09-2026 APPLE INC (AAPL) (Cash)", "AAPL", "APPLE INC", "Cash", "", 0, 0.00, 0.00, "", 15.40, 2151.25, ""],
        ["04/10/2026", "REINVESTMENT as of Apr-09-2026 JPMORGAN EQUITY PREMIUM INCOME ETF (JEPI) (Cash)", "JEPI", "JPMORGAN EQUITY PREMIUM INCOME ETF", "Cash", 57.20, 0.2692, 0.00, 0.00, "", -15.40, 2166.65, ""],
    ]

    header_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)

    for row_idx, row in enumerate(sample_rows, 1):
        for col_idx, value in enumerate(row, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            if row_idx == 3:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center")

    widths = {
        "A": 14, "B": 58, "C": 12, "D": 42, "E": 12, "F": 12, "G": 12,
        "H": 15, "I": 12, "J": 18, "K": 14, "L": 16, "M": 16,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ins = wb.create_sheet("Instructions")
    ins["A1"] = "Field"
    ins["B1"] = "How the importer uses it"
    ins["C1"] = "Notes"
    for cell in ins[1]:
        cell.fill = header_fill
        cell.font = header_font

    instruction_rows = [
        ("Worksheet layout", "Required", "Keep the first two blank rows and the header row on row 3."),
        ("Action", "Required", "The importer reads YOU BOUGHT, YOU SOLD, REINVESTMENT, DIVIDEND RECEIVED, LONG-TERM/SHORT-TERM CAP GAIN, and RETURN OF CAPITAL rows. Same-day distribution lines are summed into one payment. Other dated rows (ELECTRONIC FUNDS TRANSFER, CONTRIBUTION, FOREIGN TAX WITHHELD, INTEREST, FEES, TRANSFER OF ASSETS) are kept as account activity."),
        ("Symbol", "Required for trades and dividends", "Trades and dividends need a valid symbol. Cash rows such as deposits and withdrawals usually have none and are still kept as account activity."),
        ("Run Date", "Required", "Imported as the transaction date."),
        ("Quantity / Price ($)", "Required for buys, sells, and DRIP", "Dividend cash rows can leave Price blank and Quantity at 0."),
        ("Commission ($) + Fees ($)", "Imported", "Combined into transaction fees."),
        ("Amount ($)", "Imported for dividends and cash activity", "Positive amounts become cash DIVIDEND history entries. Deposits, withdrawals, and transfers keep their sign, which tells money in from money out."),
        ("Account Alpha", "Export everything", "Export all activity types for the full date range. The Dashboard's Account Alpha needs every deposit and withdrawal; a file filtered to trades or dividends only cannot supply them."),
    ]
    for row_idx, row in enumerate(instruction_rows, 2):
        for col_idx, value in enumerate(row, 1):
            ins.cell(row=row_idx, column=col_idx, value=value)

    ins.column_dimensions["A"].width = 24
    ins.column_dimensions["B"].width = 34
    ins.column_dimensions["C"].width = 84

    wb.save(FIDELITY_TRANSACTIONS_TEMPLATE_PATH)
    return FIDELITY_TRANSACTIONS_TEMPLATE_PATH


def create_fidelity_401k_template():
    """Create a CSV template matching a NetBenefits workplace-plan history export."""
    rows = [
        ["SAMPLE COMPANY 401(K) PLAN"],
        ["Date", "Investment", "Transaction Type", "Shares/Unit", "Amount ($)"],
        ["01/16/2026", "FID 500 INDEX", "CONTRIBUTION", "1.6", "352.00"],
        ["01/16/2026", "FID 500 INDEX", "EMPLOYER MATCH", "0.8", "176.00"],
        ["01/16/2026", "VANG TARGET RET 2050 (VFIFX)", "CONTRIBUTION", "6.4", "352.00"],
        ["02/13/2026", "STABLE VALUE FUND", "CONTRIBUTION", "100", "100.00"],
        ["03/02/2026", "FID 500 INDEX", "Exchange Out", "-2", "-450.00"],
        ["03/02/2026", "VANG TARGET RET 2050 (VFIFX)", "Exchange In", "8", "450.00"],
        ["03/31/2026", "FID 500 INDEX", "DIVIDEND", "0.06", "13.80"],
        ["03/31/2026", "VANG TARGET RET 2050 (VFIFX)", "RECORDKEEPING FEE", "-0.1", "-5.70"],
        [],
        ["Date downloaded 04/01/2026. Information is provided for informational purposes only."],
    ]
    return _write_csv_template(FIDELITY_401K_TEMPLATE_PATH, rows)


def create_snowball_holdings_template():
    """Create a CSV template matching the Snowball holdings migration parser."""
    rows = [
        [
            "Holding",
            "Holdings' name",
            "Shares",
            "Cost basis",
            "Current value",
            "Share price",
            "Dividends",
            "Dividends per share",
            "Ex-dividend date",
            "Date of the next payment",
            "Div. received",
            "Category",
            "Country",
            "Sector",
            "ISIN",
            "Currency",
        ],
        [
            "SCHD",
            "Schwab U.S. Dividend Equity ETF",
            "50",
            "3910.00",
            "4125.00",
            "82.50",
            "124.00",
            "2.48",
            "Thu Mar 27 2026 00:00:00 GMT-0700 (Mountain Standard Time)",
            "Mon Mar 31 2026 00:00:00 GMT-0700 (Mountain Standard Time)",
            "620.00",
            "Growth",
            "United States of America",
            "Funds",
            "US8085247976",
            "USD",
        ],
        [
            "O",
            "Realty Income Corp",
            "25",
            "1300.00",
            "1395.00",
            "55.80",
            "78.00",
            "3.12",
            "Fri Feb 28 2026 00:00:00 GMT-0700 (Mountain Standard Time)",
            "Fri Mar 14 2026 00:00:00 GMT-0700 (Mountain Standard Time)",
            "156.00",
            "Anchors",
            "United States of America",
            "Real Estate",
            "US7561091049",
            "USD",
        ],
    ]
    return _write_csv_template(SNOWBALL_HOLDINGS_TEMPLATE_PATH, rows)


def create_etrade_transactions_template():
    """Create an XLSX template matching the E*TRADE all-transactions parser."""
    sample_rows = [
        ["04/13/2026", "04/13/2026", "", "Bought", "Schwab U.S. Dividend Equity ETF UNSOLICITED TRADE", "SCHD", "--", 25, 82.15, -2053.75, 0.00, "--", "--"],
        ["04/12/2026", "04/12/2026", "04/13/2026", "Sold", "Amplify CWP Enhanced Dividend Income ETF UNSOLICITED TRADE", "DIVO", "--", -10, 41.25, 412.50, 0.00, "--", "--"],
        ["04/10/2026", "04/10/2026", "04/10/2026", "Dividend", "Schwab U.S. Dividend Equity ETF", "SCHD", "--", "", "", 31.00, 0.00, "--", "--"],
        ["04/10/2026", "04/10/2026", "04/10/2026", "Bought", "JPMorgan Equity Premium Income ETF DIVIDEND REINVESTMENT", "JEPI", "--", 0.9621, 57.20, -55.05, 0.00, "--", "--"],
        ["04/09/2026", "04/09/2026", "04/09/2026", "Transfer", "TRNSFR CASH TO MARGIN", "--", "--", "", "", -100.00, 0.00, "--", "--"],
    ]
    guidance_lines = [
        "Use the All Transactions export from E*TRADE Transaction History.",
        "Bought rows import as BUY, Sold rows import as SELL, and positive Dividend or Capital Gain rows import as DIVIDEND.",
        "Dividend reinvestment rows with shares import as [DRIP] BUY entries.",
        "Online transfers, interest, fees, and other dated cash rows are kept as account activity "
        "for the Dashboard's Account Alpha; TRNSFR CASH TO MARGIN moves stay inside the account "
        "and are not counted as deposits or withdrawals.",
    ]
    return _create_etrade_transaction_template(
        ETRADE_TRANSACTIONS_TEMPLATE_PATH,
        "All Transactions Activity Types",
        "Total:",
        sample_rows,
        guidance_lines,
    )


def create_robinhood_transactions_template():
    """Create a CSV template matching the Robinhood activity/transactions export."""
    rows = [
        ["Activity Date", "Process Date", "Settle Date", "Instrument", "Description", "Trans Code", "Quantity", "Price", "Amount"],
        # Buy
        ["4/8/2026", "4/8/2026", "4/9/2026", "JEPI", "JPMorgan Equity Premium Income ETF\nCUSIP: 46641Q332", "Buy", "10", "$57.20", "($572.00)"],
        # Sell
        ["4/6/2026", "4/6/2026", "4/7/2026", "SCHD", "Schwab U.S. Dividend Equity ETF\nCUSIP: 808524797", "Sell", "5", "$82.50", "$412.50"],
        # Cash dividend
        ["4/8/2026", "4/8/2026", "4/8/2026", "JEPI", "Cash Div: R/D 2026-04-07 P/D 2026-04-08 - 10 shares at 0.4500", "CDIV", "", "", "$4.50"],
        # Manufactured dividend
        ["4/1/2026", "4/1/2026", "4/1/2026", "TSPY", "Manufactured Div: R/D 2026-03-31 P/D 2026-04-01 - 5 shares at 0.2807", "MDIV", "", "", "$1.40"],
        # Short-term capital gain
        ["1/7/2026", "1/7/2026", "1/7/2026", "SHLD", "Cap Gains: R/D 2025-12-30 P/D 2026-01-07 - 6 shares at 0.0778", "SCAP", "", "", "$0.47"],
        # Long-term capital gain
        ["1/7/2026", "1/7/2026", "1/7/2026", "SHLD", "Cap Gains: R/D 2025-12-30 P/D 2026-01-07 - 6 shares at 0.0130", "LCAP", "", "", "$0.08"],
        # ACAT transfer in (shares transferred from another broker)
        ["7/25/2025", "7/25/2025", "7/25/2025", "O", "Realty Income Corp\nCUSIP: 756109104", "ACATI", "25", "", ""],
        # Kept as account activity for Account Alpha: margin interest is an
        # expense, the ACH withdrawal is money leaving the account.
        ["4/7/2026", "4/7/2026", "4/7/2026", "", "Aggregated Margin Rate", "MINT", "", "", "($6.34)"],
        ["12/3/2025", "12/3/2025", "12/4/2025", "", "ACH Withdrawal", "ACH", "", "", "($31.40)"],
        # The export's disclaimer footer is skipped.
        ["", "", "", "", "The data provided is for informational purposes only.", "", "", "", ""],
    ]
    return _write_csv_template(ROBINHOOD_TRANSACTIONS_TEMPLATE_PATH, rows)


def create_robinhood_holdings_template():
    """Create a CSV template showing the columns parsed from the Robinhood holdings PDF.

    Robinhood does not offer a CSV positions export — holdings come from the
    Portfolio Summary PDF. This template shows the exact field order the PDF
    parser extracts so users can understand the source data format.
    """
    rows = [
        # NOTE: this mirrors the PDF layout — do not change column order
        ["Securities Held in Account", "Estimated Yield %", "Sym/Cusip", "Acct Type", "Qty", "Price", "Mkt Value", "Est. Dividend Yield", "% of Total Portfolio"],
        ["JPMorgan Equity Premium Income ETF", "7.50%", "JEPI", "Margin", "100", "$57.20", "$5,720.00", "$429.00", "15.15%"],
        ["Schwab U.S. Dividend Equity ETF",    "3.01%", "SCHD", "Margin",  "50", "$82.50", "$4,125.00", "$124.00", "10.92%"],
        ["Realty Income Corp",                 "5.89%", "O",    "Margin",  "25", "$55.80", "$1,395.00",  "$82.20",  "3.69%"],
        ["Amazon.com Inc",                     "0.00%", "AMZN", "Margin",   "5", "$185.00", "$925.00",   "$0.00",   "2.45%"],
    ]
    return _write_csv_template(ROBINHOOD_HOLDINGS_TEMPLATE_PATH, rows)


def create_interactive_brokers_template():
    """Create a CSV template matching an IBKR Activity Statement positions export."""
    rows = [
        ["Statement", "Header", "Field Name", "Field Value"],
        ["Statement", "Data", "BrokerName", "Interactive Brokers LLC"],
        ["Statement", "Data", "Title", "Activity Statement"],
        ["Statement", "Data", "Period", "July 1, 2026 - July 31, 2026"],
        ["Account Information", "Header", "Field Name", "Field Value"],
        ["Account Information", "Data", "Name", "Sample Account"],
        ["Account Information", "Data", "Account", "U0000000"],
        ["Account Information", "Data", "Base Currency", "USD"],
        ["Cash Report", "Header", "Currency Summary", "Currency", "Total"],
        ["Cash Report", "Data", "Ending Cash", "Base Currency Summary", "1500.00"],
        ["Forex Balances", "Header", "Asset Category", "Currency", "Description", "Quantity", "Cost Price", "Cost Basis in USD", "Close Price", "Value in USD", "Unrealized P/L in USD", "Code"],
        ["Forex Balances", "Data", "Forex", "USD", "CAD", "-100", "0.72", "72", "0.71", "-71", "1", ""],
        ["Open Positions", "Header", "DataDiscriminator", "Asset Category", "Currency", "Symbol", "Quantity", "Mult", "Cost Price", "Cost Basis", "Close Price", "Value", "Unrealized P/L", "Code"],
        ["Open Positions", "Data", "Summary", "Stocks", "USD", "JEPI", "100", "1", "55.50", "5550.00", "57.20", "5720.00", "170.00", ""],
        ["Open Positions", "Data", "Summary", "Stocks", "USD", "SCHD", "50", "1", "78.20", "3910.00", "82.50", "4125.00", "215.00", ""],
        ["Open Positions", "Data", "Summary", "Stocks", "USD", "CIM PRB", "20", "1", "21.00", "420.00", "24.00", "480.00", "60.00", ""],
        ["Open Positions", "Data", "Summary", "Stocks", "CAD", "PGDC", "100", "1", "0.50", "50.00", "0.40", "40.00", "-10.00", ""],
        ["Open Positions", "Total", "", "Stocks", "CAD", "", "", "", "", "50.00", "", "40.00", "-10.00", ""],
        ["Open Positions", "Total", "", "Stocks", "USD", "", "", "", "", "35.50", "", "28.40", "-7.10", ""],
        ["Open Positions", "Header", "DataDiscriminator", "Asset Category", "Currency", "Symbol", "Quantity", "Mult", "Cost Price", "Cost Basis", "Close Price", "Value", "Unrealized P/L", "Code"],
        ["Open Positions", "Data", "Summary", "Equity and Index Options", "USD", "AGQ 15JAN27 60 P", "-1", "100", "7.95", "-795.00", "12.10", "-1210.00", "-415.00", ""],
        ["Financial Instrument Information", "Header", "Asset Category", "Symbol", "Description", "Conid", "Security ID", "Underlying", "Listing Exch", "Multiplier", "Type", "Code"],
        ["Financial Instrument Information", "Data", "Stocks", "JEPI", "JPMorgan Equity Premium Income ETF", "", "", "JEPI", "NYSE", "1", "ETF", ""],
        ["Financial Instrument Information", "Data", "Stocks", "SCHD", "Schwab U.S. Dividend Equity ETF", "", "", "SCHD", "NYSE", "1", "ETF", ""],
        ["Financial Instrument Information", "Data", "Stocks", "CIM PRB", "CIM 8 PERP PD", "", "", "CIM PRB", "NYSE", "1", "PUBLIC", ""],
        ["Financial Instrument Information", "Data", "Stocks", "PGDC", "PATAGONIA GOLD CORP", "", "", "PGDC", "VENTURE", "1", "COMMON", ""],
    ]
    return _write_csv_template(IB_TEMPLATE_PATH, rows)


def create_interactive_brokers_transactions_template():
    """Create a CSV template matching an IBKR Transaction History export."""
    rows = [
        ["Statement", "Header", "Field Name", "Field Value"],
        ["Statement", "Data", "Title", "Transaction History"],
        ["Statement", "Data", "Period", "February 23, 2026 - August 25, 2026"],
        ["Account Information", "Header", "Field Name", "Field Value"],
        ["Account Information", "Data", "Account", "U0000000"],
        ["Transaction History", "Header", "Date", "Account", "Description", "Transaction Type", "Symbol", "Quantity", "Price", "Price Currency", "Gross Amount", "Commission", "Net Amount"],
        ["Transaction History", "Data", "2026-03-06", "U0000000", "JPMORGAN EQUITY PREMIUM INCOME ETF", "Buy", "JEPI", "25.0", "57.20", "USD", "-1430.00", "-0.35", "-1430.35"],
        ["Transaction History", "Data", "2026-03-20", "U0000000", "JEPI(US46641Q3320) Cash Dividend USD 0.45 per Share (Ordinary Dividend)", "Dividend", "JEPI", "-", "-", "-", "45.00", "-", "45.00"],
        ["Transaction History", "Data", "2026-03-20", "U0000000", "JPMORGAN EQUITY PREMIUM INCOME ETF", "Buy", "JEPI", "0.7867", "57.20", "USD", "-45.00", "0", "-45.00"],
        ["Transaction History", "Data", "2026-04-07", "U0000000", "SCHWAB US DIVIDEND EQUITY ETF", "Sell", "SCHD", "-10.0", "82.50", "USD", "825.00", "-0.45", "824.55"],
        ["Transaction History", "Data", "2026-04-15", "U0000000", "MLPI(US78433H4855) Payment in Lieu of Dividend (Ordinary Dividend)", "Payment in Lieu", "MLPI", "-", "-", "-", "26.74", "-", "26.74"],
        ["Transaction History", "Data", "2026-03-20", "U0000000", "Buy 200 PROSHARES ULTRA SILVER (Assignment)", "Assignment", "AGQ", "200.0", "100.0", "USD", "-20000.0", "-", "-20000.0"],
        ["Transaction History", "Data", "2026-05-05", "U0000000", "USD Debit Interest for Apr-2026", "Debit Interest", "-", "-", "-", "-", "-12.00", "-", "-12.00"],
    ]
    return _write_csv_template(IB_TRANSACTIONS_TEMPLATE_PATH, rows)


def create_rbc_holdings_template():
    """Create a CSV template matching an RBC Direct Investing Holdings export.

    Amounts are in CAD. The import converts them at the rate the export's
    combined CAD and USD totals give (0.72 here); the option is skipped.
    """
    holding_columns = [
        "", "Product", "Symbol", "Name", "Quantity", "Last Price", "Currency", "Change $", "Change %",
        "Total Book Cost", "Total Market Value", "Unrealized Gain/Loss $", "Unrealized Gain/Loss %",
        "Average Cost", "Annual Dividend Amount $", "Dividend Ex Date", "Load Type", "RSP Eligibility",
        "Automatic Investment Plan", "DRIP Eligibility", "Coupon Rate", "Maturity Date", "Expiration Date",
        "Open Interest",
    ]
    rows = [
        ["Holdings Export as of Mar 31, 2026 4:00:00 PM ET"],
        ["Balances as of Mar 31, 2026"],
        [],
        ["", "Trailing 12 Mo Return", "Unrealized Gain/Loss in CAD", "Unrealized Gain/Loss in CAD (%)",
         "Combined Book Cost in CAD", "Combined Book Cost in USD", "Combined Total in CAD", "Combined Total in USD"],
        ["", "9.50%", "800.00", "7.27", "11000.00", "7920.00", "12000.00", "8640.00"],
        [],
        ["Currency", "Cash", "Investments", "Total", "Exchange Rate to CAD"],
        ["CAD", "200.00", "11800.00", "12000.00", "1"],
        [],
        holding_columns,
        ["CAD Holdings", "Common Shares", "RY", "ROYAL BANK OF CANADA", "20", "160.00", "CAD", "1.20", "0.76%",
         "2800.00", "3200.00", "400.00", "14.29%", "140.00", "6.16", "Apr 24, 2026", "", "", "", "Yes", "", "", "", ""],
        ["CAD Holdings", "Common Shares", "BCE", "BCE INC", "100", "32.00", "CAD", "-0.10", "-0.31%",
         "4000.00", "3200.00", "-800.00", "-20.00%", "40.00", "1.75", "Mar 13, 2026", "", "", "", "Yes", "", "", "", ""],
        ["CAD Holdings", "Common Shares", "FTS", "FORTIS INC", "40", "65.00", "CAD", "0.35", "0.54%",
         "2200.00", "2600.00", "400.00", "18.18%", "55.00", "2.46", "May 19, 2026", "", "", "", "Yes", "", "", "", ""],
        ["CAD Holdings", "ETFs and ETNs", "QQQ", "INVESCO QQQ TRUST", "4", "700.00", "CAD", "5.00", "0.72%",
         "2000.00", "2800.00", "800.00", "40.00%", "500.00", "", "", "", "", "", "Yes", "", "", "", ""],
        ["CAD Holdings", "Equity Options", "RY JUN 170 C", "RY CALL", "1", "2.00", "CAD", "0", "0%",
         "200.00", "200.00", "0", "0%", "2.00", "", "", "", "", "", "", "", "", "", ""],
        [],
        ["Important Information"],
        ["Quotes are delayed."],
    ]
    return _write_csv_template(RBC_HOLDINGS_TEMPLATE_PATH, rows)


def create_rbc_activity_template():
    """Create a CSV template matching an RBC Direct Investing Account Activity export.

    Newest first, as RBC writes it: a CAD buy with its commission, a US
    listing sold at RBC's exchange rate, dividends with a reinvestment and
    US withholding tax, and a contribution.
    """
    account = "12345678"
    rows = [
        ["Activity Export as of Mar 31, 2026 at 4:00:00 pm ET"],
        [],
        ["Trades this month: 1"],
        [],
        ["8 Activities"],
        [],
        ["Date", "Activity", "Symbol", "Symbol Description", "Quantity", "Price", "Settlement Date", "Account",
         "Value", "Currency", "Description"],
        ["March 27, 2026", "Buy", "RY", "ROYAL BANK OF CANADA", "10", "160.00", "March 30, 2026", account,
         "-1609.95", "CAD", "ROYAL BANK OF CANADA UNSOLICITED"],
        ["March 16, 2026", "Sell", "QQQ", "INVESCO QQQ TRUST", "-2", "500.00", "March 17, 2026", account,
         "1370.05", "CAD", "INVESCO QQQ TRUST UNSOLICITED CA EXCHANGE RATE       1.38000000"],
        ["March 2, 2026", "Dividends", "FTS", "FORTIS INC", "", "", "March 2, 2026", account,
         "24.60", "CAD", "DIV - FORTIS INC CASH DIV  ON      40 SHS REC 02/17/26 PAY 03/02/26"],
        ["February 2, 2026", "Deposits & Contributions", "", "", "", "", "February 2, 2026", account,
         "1000.00", "CAD", "CONTRIBUTION"],
        ["January 30, 2026", "Dividends", "QQQ", "INVESCO QQQ TRUST", "", "", "January 30, 2026", account,
         "-0.63", "USD", "DIV - INVESCO QQQ TRUST NON-RES TAX WITHHELD"],
        ["January 30, 2026", "Dividends", "QQQ", "INVESCO QQQ TRUST", "", "", "January 30, 2026", account,
         "4.20", "USD", "DIV - INVESCO QQQ TRUST CASH DIV  ON       6 SHS REC 12/22/25 PAY 01/30/26"],
        ["January 15, 2026", "Dividends", "BCE", "BCE INC", "1", "", "January 15, 2026", account,
         "-32.00", "CAD", "REI - BCE INC REINV@C$32.00 REC 12/15/25 PAY 01/15/26"],
        ["January 15, 2026", "Dividends", "BCE", "BCE INC", "", "", "January 15, 2026", account,
         "43.75", "CAD", "DIV - BCE INC CASH DIV  ON     100 SHS REC 12/15/25 PAY 01/15/26"],
        [],
        ["Disclaimers"],
        ["Account Activity displays up to 15 months of transactions that have occurred on your account."],
    ]
    return _write_csv_template(RBC_ACTIVITY_TEMPLATE_PATH, rows)


def create_wells_fargo_positions_template():
    """Create a CSV template laid out like a Wells Fargo Portfolio Positions export.

    Wells Fargo stacks one table per asset class, each with its own header and
    a Total row: cash and the bank sweep, Stocks (with a preferred, written
    BAC.PRO), ETFs and Mutual Funds (with a closed-end fund).
    """
    stock_header = ["Description", "Symbol", "Last Price ($)", "Market Value", "Cost Basis",
                    "Shares", "Total Cost1", "Unrealized Gain/Loss ($)1", "Est. Annual Income"]
    rows = [
        ["Priced as of 16:00 ET on 04/10/2026"],
        ["Nick Name: <Account Nickname>"],
        ["Account Number: *1234"],
        [],
        ["Portfolio Positions View"],
        [],
        ["Cash/Cash Alternatives & Margin"],
        ["Description", "Market Value"],
        ["Cash Balance", "150.25"],
        ["Bank Deposit Sweep", "1200.00"],
        ["Total Cash/Cash Alternatives & Margin", "1350.25"],
        [],
        ["Stocks"],
        stock_header,
        ["Preferred Stock"],
        ["BANK AMER CORP 4.375%PFD", "BAC.PRO", "15.20", "1520.00", "18.00", "100", "1800.00", "-280.00", "109.38"],
        ["Total Stocks", "", "", "1520.00", "", "", "1800.00", "-280.00", "109.38"],
        [],
        ["ETFs"],
        stock_header,
        ["SCHWAB STRATEGIC TR US DIV ETF", "SCHD", "27.50", "5500.00", "25.00", "200", "5000.00", "500.00", "200.00"],
        ["JPMORGAN EQUITY PREMIUM INC ETF", "JEPI", "57.20", "5720.00", "55.50", "100", "5550.00", "170.00", "450.00"],
        ["Total ETFs", "", "", "11220.00", "", "", "10550.00", "670.00", "650.00"],
        [],
        ["Mutual Funds"],
        stock_header,
        ["Closed End"],
        ["NUVEEN AMT-FREE MUN", "NEA", "11.00", "1100.00", "12.00", "100", "1200.00", "-100.00", "91.20"],
        ["Total Mutual Funds", "", "", "1100.00", "", "", "1200.00", "-100.00", "91.20"],
        [],
        ["Total Portfolio"],
    ]
    return _write_csv_template(WELLS_FARGO_POSITIONS_TEMPLATE_PATH, rows)


def create_wells_fargo_activity_template():
    """Create a CSV template laid out like a Wells Fargo Account Activity export.

    Newest first, as Wells Fargo writes it: a buy and a sell, a dividend and
    the reinvestment it paid for, sweep interest, and an ACH deposit.
    """
    account = "<Account Nickname>(*1234)"
    rows = [
        ["Account Activity For: <Account Nickname> / *1234"],
        ["Time Period: Last 90 Days"],
        ["Date: As Of 16:00 ET on 04/10/2026"],
        [],
        ["Activity View"],
        [],
        ["Date ", "Account ", "Activity ", "Symbol ", "CUSIP ", "Description ", "Quantity ", "Price 1", "Amount 2"],
        ["04/09/2026", account, "Buy", "SCHD", "808524797", "SCHWAB STRATEGIC TR US DIVIDEND EQUITY ETF", "20", "27.50", "-550.00"],
        ["04/08/2026", account, "Sell", "JEPI", "46641Q332", "JPMORGAN EQUITY PREMIUM INCOME ETF", "-10", "57.25", "572.48"],
        ["04/01/2026", account, "Dividend ", "NEA", "670657105", "NUVEEN AMT FREE QUALITY MUNI INCOME FUND", "", "", "7.60"],
        ["04/01/2026", account, "Reinvest Dividend ", "NEA", "670657105", "NUVEEN AMT FREE QUALITY MUNI INCOME FUND", "0.691", "", "-7.60"],
        ["03/31/2026", account, "Interest ", "", "", "BANK DEPOSIT SWEEP", "", "", "0.45"],
        ["03/20/2026", account, "Ach Activity ", "", "", "AUTOMATED CREDIT ONLINE TRANSFER", "", "", "1000.00"],
        [],
        ["1   Price is the unit price without commission and fees factored in. "],
        ["2   Net amount with commission and fees factored in if applicable. "],
    ]
    return _write_csv_template(WELLS_FARGO_ACTIVITY_TEMPLATE_PATH, rows)


if __name__ == "__main__":
    path = create_template()
    print(f"Template created at: {path}")
    generic_txn_path = create_generic_transactions_template()
    print(f"Generic transactions template created at: {generic_txn_path}")
    etrade_path = create_etrade_template()
    print(f"E*TRADE template created at: {etrade_path}")
    schwab_path = create_schwab_template()
    print(f"Schwab template created at: {schwab_path}")
    schwab_txn_path = create_schwab_transactions_template()
    print(f"Schwab transactions template created at: {schwab_txn_path}")
    snowball_holdings_path = create_snowball_holdings_template()
    print(f"Snowball holdings template created at: {snowball_holdings_path}")
    etrade_txn_path = create_etrade_transactions_template()
    print(f"E*TRADE transactions template created at: {etrade_txn_path}")
    fidelity_path = create_fidelity_template()
    print(f"Fidelity positions template created at: {fidelity_path}")
    fidelity_txn_path = create_fidelity_transactions_template()
    print(f"Fidelity transactions template created at: {fidelity_txn_path}")
    fidelity_401k_path = create_fidelity_401k_template()
    print(f"Fidelity 401(k) history template created at: {fidelity_401k_path}")
    robinhood_holdings_path = create_robinhood_holdings_template()
    print(f"Robinhood holdings reference created at: {robinhood_holdings_path}")
    robinhood_txn_path = create_robinhood_transactions_template()
    print(f"Robinhood transactions template created at: {robinhood_txn_path}")
    ib_path = create_interactive_brokers_template()
    print(f"Interactive Brokers positions template created at: {ib_path}")
    ib_txn_path = create_interactive_brokers_transactions_template()
    print(f"Interactive Brokers transactions template created at: {ib_txn_path}")
    rbc_path = create_rbc_holdings_template()
    print(f"RBC Direct Investing holdings template created at: {rbc_path}")
    rbc_activity_path = create_rbc_activity_template()
    print(f"RBC Direct Investing activity template created at: {rbc_activity_path}")
    wf_path = create_wells_fargo_positions_template()
    print(f"Wells Fargo positions template created at: {wf_path}")
    wf_activity_path = create_wells_fargo_activity_template()
    print(f"Wells Fargo activity template created at: {wf_activity_path}")
