"""
Parsers for importing transaction history from external sources.

Each parser accepts a file path + filename and returns a normalised result dict:
    {
        "transactions": [ ... ],       # list of normalised dicts
        "summary": {
            "buys": int,
            "sells": int,
            "dividends": int,
            "filtered": int,
            "drip_detected": int,
            "splits_applied": int,
        },
    }

Normalised transaction dict keys:
    type            "BUY" | "SELL" | "DIVIDEND"
    ticker          str
    date            str  (YYYY-MM-DD)
    shares          float | None  (None for DIVIDEND)
    price_per_share float | None  (None for DIVIDEND)
    fees            float
    dividend_amount float | None  (only for DIVIDEND)
    notes           str

Parsers may also return an optional ``account_activity`` list.  Those rows are
account-level events that the equity ledger cannot represent (deposits,
withdrawals, transfers, standalone fees/taxes/interest, and adjustments).
Their absence is valid and leaves the legacy import path unchanged.
"""

import csv
import re
from collections import defaultdict
from datetime import datetime
from datetime import time as dt_time

from market_symbols import stored_symbol_for_ticker
from snowball_assign import parse_snowball_category_label

# Accepts a slash so share classes such as Schwab's BRK/B are read rather than
# dropped; normalize_parsed_tickers then stores them as BRKB.
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-/]{0,10}$")
# A CUSIP: eight letters/digits and a check digit. Brokers put one in the
# symbol column (or a separate Cusip column) for bonds, CDs and other
# securities that have no exchange ticker.
CUSIP_RE = re.compile(r"^[0-9A-Z*@#]{8}[0-9]$")
_BOND_REDEMPTION_MARKERS = ("redemption", "redeemed", "matur", "called", "bond call")
ADJUSTMENT_NOTE = "Automatically generated transaction to adjust"

_PARSED_TICKER_KEYS = frozenset({"ticker", "suggested_ticker"})


def normalize_parsed_tickers(parsed):
    """Store share classes one way throughout a parse result.

    BRK/B becomes BRKB and any other slash a hyphen; spellings without a slash
    are kept (see market_symbols.stored_symbol_for_ticker).

    Every parser's output passes through here before it is previewed or saved,
    whatever its shape: flat position and transaction lists, per-account blocks
    of a multi-account export, or the 401(k) investment table. Returns `parsed`.
    """
    def fix(value):
        if isinstance(value, str):
            stored = stored_symbol_for_ticker(value)
            if stored and stored != value.strip().upper():
                return stored
        return value

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in _PARSED_TICKER_KEYS:
                    node[key] = fix(value)
                elif key == "tickers" and isinstance(value, list):
                    node[key] = [fix(v) for v in value]
                else:
                    walk(value)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(parsed)
    return parsed


def is_cusip(value):
    """True when `value` is a CUSIP whose check digit is correct.

    The check digit keeps ordinary symbols out: a nine-character ticker or
    fund code that merely looks like a CUSIP almost never passes it.
    """
    text = str(value or "").strip().upper()
    if not CUSIP_RE.match(text) or not any(ch.isdigit() for ch in text[:8]):
        return False
    total = 0
    for idx, ch in enumerate(text[:8]):
        if ch.isdigit():
            num = int(ch)
        elif ch.isalpha():
            num = ord(ch) - ord("A") + 10
        else:
            num = {"*": 36, "@": 37, "#": 38}[ch]
        if idx % 2 == 1:
            num *= 2
        total += num // 10 + num % 10
    return (10 - total % 10) % 10 == int(text[8])


def _resolve_security(symbol, cusip=None):
    """Pick the identifier a trade row is stored under.

    Returns (identifier, is_bond). A real ticker wins. Otherwise the row's
    CUSIP is used, read from the symbol column itself (Schwab, Fidelity,
    Shear Group) or from a separate Cusip column (E*TRADE), so bond, CD and
    other ticker-less trades are imported rather than dropped.
    """
    text = str(symbol or "").strip().upper()
    if text and is_cusip(text):
        return text, True
    if text and TICKER_RE.match(text):
        return text, False
    cusip_text = str(cusip or "").strip().upper()
    if cusip_text and is_cusip(cusip_text):
        return cusip_text, True
    return text, False


def _is_bond_redemption(*texts):
    joined = " ".join(str(t or "") for t in texts).lower()
    # "Full Redemption Adj" corrects an earlier row; it does not close the bond.
    if re.search(r"\badj(?:ustment)?\b", joined):
        return False
    return any(marker in joined for marker in _BOND_REDEMPTION_MARKERS)


def _bond_unit_price(amount, quantity, fees, quoted_price, side):
    """Per-unit price for a bond trade that reproduces its cash amount.

    Brokers quote bonds as a percentage of par (99.50) while the quantity is
    face value or a bond count, so quantity x quoted price is not what was
    paid. Dividing the settled amount by the quantity gives a unit price the
    app's quantity x price math can use. Falls back to the quoted price when
    the row has no amount.
    """
    qty = abs(_safe_float(quantity) or 0.0)
    cash = _safe_float(amount)
    if not qty or cash is None or cash == 0:
        return quoted_price
    fee_total = abs(_safe_float(fees) or 0.0)
    principal = abs(cash) - fee_total if side == "BUY" else abs(cash) + fee_total
    if principal <= 0:
        return quoted_price
    return round(principal / qty, 6)


def _activity_words(value):
    """Lower-case alphanumeric words of ``value``, space-padded for matching."""
    words = re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()
    return f" {words} " if words else ""


def _activity_marker_re(*markers):
    # Whole words only: substring matching read "Atmos Energy" as an ATM
    # withdrawal and "American Depositary Shares" as a deposit. A short
    # inflection suffix still lets "fee" match "fees" and "journal" "journaled".
    alternatives = "|".join(re.escape(marker) for marker in markers)
    return re.compile(rf"(?<![a-z0-9])(?:{alternatives})(?:s|es|ed|ing)?(?![a-z0-9])")


# Terse broker action codes (Robinhood's Trans Code) spelled out so the
# marker rules below can read them.
_ACTIVITY_CODE_ALIASES = {
    "bto": "buy to open", "sto": "sell to open",
    "btc": "buy to close", "stc": "sell to close",
    "oexp": "expired", "oasgn": "assigned", "oexcs": "exchange or exercise",
    "int": "interest", "mint": "margin interest", "slip": "stock lending",
    "dtax": "dividend tax withheld", "gold": "subscription fee",
    "rtp": "instant bank transfer", "ach": "ach transfer", "xent cc": "transfer",
    "acati": "acat transfer in", "acato": "acat transfer out",
}

_ACTIVITY_OPTION_RE = _activity_marker_re(
    "buy to open", "sell to open", "buy to close", "sell to close",
    "expired", "assigned", "exchange or exercise",
)
_ACTIVITY_TAX_RE = _activity_marker_re("tax", "withholding", "withheld", "whld", "w h")
# Income tax withheld for the owner (IRA distributions, backup withholding)
# leaves the account for the IRS on the owner's behalf: an external
# withdrawal, not a portfolio expense like foreign tax on a dividend.
_ACTIVITY_PERSONAL_TAX_RE = _activity_marker_re(
    "ira", "fed", "federal", "state", "income tax", "backup",
)
_ACTIVITY_FOREIGN_TAX_RE = _activity_marker_re("foreign", "frgn", "nra")
_ACTIVITY_FEE_RE = _activity_marker_re(
    "fee", "commission", "service charge", "maintenance charge",
)
_ACTIVITY_INTEREST_RE = _activity_marker_re("interest", "margin rate")
_ACTIVITY_RETIREMENT_WITHDRAWAL_RE = _activity_marker_re(
    "normal distribution", "early distribution", "premature distribution",
    "ira distribution", "roth distribution", "retirement distribution",
    "required minimum distribution", "rmd",
)
_ACTIVITY_INCOME_RE = _activity_marker_re(
    "dividend", "div", "distribution", "capital gain", "cap gain",
    "return of capital", "stock lending", "securities lending", "syep",
)
_ACTIVITY_DEPOSIT_WITHDRAWAL_RE = _activity_marker_re(
    "deposit", "withdrawal", "contribution", "contr", "disbursement", "disbursed",
    "funds received", "direct credit", "check received", "check paid",
    "bill pay", "visa debit", "debit card", "atm",
)
_ACTIVITY_TRANSFER_RE = _activity_marker_re(
    "transfer", "transferred", "journal", "moneylink", "wire", "ach", "acat",
)
_ACTIVITY_CORPORATE_RE = _activity_marker_re(
    "split", "merger", "spin off", "spinoff", "tender", "reorganization",
    "name change", "corporate action", "exchange received", "exchange delivered",
    "cash in lieu", "in lieu of frx", "in lieu of fractional",
)
_ACTIVITY_ADJUSTMENT_RE = _activity_marker_re("adjustment", "adjust", "correction")
# Money moving between sub-ledgers of the same account (E*Trade's paired
# "TRNSFR MARGIN TO CASH" rows, Fidelity's core-account sweep) never crosses
# the account boundary, whatever the action column calls it.
_ACTIVITY_INTERNAL_TRANSFER_RE = _activity_marker_re(
    "cash to margin", "margin to cash", "cash to short", "short to cash",
    "margin to short", "short to margin", "core account",
)
_ACTIVITY_DIRECTION_IN_RE = _activity_marker_re(
    "transfer in", "transferred in", "incoming", "received", "receive",
    "receipt", "delivered in",
)
_ACTIVITY_DIRECTION_OUT_RE = _activity_marker_re(
    "transfer out", "transferred out", "outgoing", "delivered out", "out",
)

# Kinds that move money or securities across the account boundary.
_ACTIVITY_FLOW_KINDS = {"FLOW", "PERSONAL_TAX"}


def _activity_kind(text, *, has_ticker, amount):
    """Return the rule family one normalized text matches, or ``None``.

    Order matters: a fee or tax row often names the transfer it rode on
    ("ACAT OUT FEE"), and an IRA "normal distribution" is a withdrawal even
    though it says "distribution".
    """
    if not text:
        return None
    if _ACTIVITY_OPTION_RE.search(text):
        return "OPTION_TRADE"
    if _ACTIVITY_TAX_RE.search(text):
        return "TAX"
    if _ACTIVITY_FEE_RE.search(text):
        return "FEE"
    if _ACTIVITY_INTEREST_RE.search(text):
        return "INTEREST"
    if _ACTIVITY_RETIREMENT_WITHDRAWAL_RE.search(text):
        return "FLOW"
    if _ACTIVITY_INCOME_RE.search(text):
        # A distribution paid *out* with no security attached is money
        # leaving the account, not income arriving.
        if not has_ticker and (amount or 0) < 0 and " distribution" in text:
            return "FLOW"
        return "DISTRIBUTION"
    if _ACTIVITY_DEPOSIT_WITHDRAWAL_RE.search(text) or _ACTIVITY_TRANSFER_RE.search(text):
        return "FLOW"
    if _ACTIVITY_CORPORATE_RE.search(text):
        return "CORPORATE_ACTION"
    if _ACTIVITY_ADJUSTMENT_RE.search(text):
        return "ADJUSTMENT"
    return None


def _classify_account_activity(
    raw_type, description="", *, ticker=None, amount=None, quantity=None,
):
    """Return ``(activity_type, direction, performance_treatment)``.

    The broker's action field is read first; the free-text description is a
    fallback only for rows without a security, because on security rows it
    is just the fund name ("... QUALITY DIVIDEND GROWTH", "... TAX EXEMPT").

    Direction follows the numbers, not the words: a signed cash amount says
    which way money moved, and a share quantity (or an explicit "in"/"out")
    says which way securities moved. EXTERNAL_FLOW rows are what a
    whole-account return treats as contributions/withdrawals; REVIEW rows
    are genuinely ambiguous and must not be used without a decision.
    """
    code = _activity_words(raw_type).strip()
    raw_words = _activity_words(_ACTIVITY_CODE_ALIASES.get(code, raw_type))
    description_words = "" if ticker else _activity_words(description)
    full_words = f"{raw_words} {description_words}"
    has_ticker = bool(ticker)
    if _ACTIVITY_INTERNAL_TRANSFER_RE.search(full_words):
        kind = "INTERNAL_TRANSFER"
    else:
        kind = (
            _activity_kind(raw_words, has_ticker=has_ticker, amount=amount)
            or _activity_kind(description_words, has_ticker=has_ticker, amount=amount)
        )
    if (
        kind == "TAX"
        and not has_ticker
        and _ACTIVITY_PERSONAL_TAX_RE.search(full_words)
        and not _ACTIVITY_FOREIGN_TAX_RE.search(full_words)
    ):
        # "Tax Withholding" alone is ambiguous; "FED INC TAX WHLD IRA" in the
        # description says it is the owner's income tax, not the fund's.
        kind = "PERSONAL_TAX"

    cash_direction = None
    if amount:
        cash_direction = "IN" if amount > 0 else "OUT"

    if kind in _ACTIVITY_FLOW_KINDS:
        if kind == "PERSONAL_TAX":
            return "TAX_WITHHOLDING", cash_direction or "OUT", "EXTERNAL_FLOW"
        if quantity:
            if _ACTIVITY_DIRECTION_IN_RE.search(raw_words):
                direction = "IN"
            elif _ACTIVITY_DIRECTION_OUT_RE.search(raw_words):
                direction = "OUT"
            elif _ACTIVITY_DIRECTION_IN_RE.search(full_words):
                direction = "IN"
            elif _ACTIVITY_DIRECTION_OUT_RE.search(full_words):
                direction = "OUT"
            else:
                direction = "IN" if quantity > 0 else "OUT"
            if not has_ticker:
                # Shares moved, but with no ticker they cannot be valued.
                return "SECURITY_TRANSFER", direction, "REVIEW"
            return f"SECURITY_TRANSFER_{direction}", direction, "EXTERNAL_FLOW"
        if cash_direction is None:
            return "TRANSFER", "UNKNOWN", "REVIEW"
        if (
            _ACTIVITY_DEPOSIT_WITHDRAWAL_RE.search(full_words)
            or _ACTIVITY_RETIREMENT_WITHDRAWAL_RE.search(full_words)
            or " distribution" in full_words
        ):
            activity_type = "DEPOSIT" if cash_direction == "IN" else "WITHDRAWAL"
        else:
            activity_type = f"TRANSFER_{cash_direction}"
        return activity_type, cash_direction, "EXTERNAL_FLOW"

    if kind in {"TAX", "FEE"}:
        return kind, cash_direction or "OUT", "EXPENSE"
    if kind == "INTEREST":
        # Margin/debit interest arrives as a negative amount.
        if cash_direction == "OUT":
            return "INTEREST", "OUT", "EXPENSE"
        return "INTEREST", "IN", "INCOME"
    if kind == "DISTRIBUTION":
        return "DISTRIBUTION", cash_direction or "IN", "INCOME"
    if kind in {"OPTION_TRADE", "CORPORATE_ACTION", "INTERNAL_TRANSFER"}:
        return kind, cash_direction or "NONE", "NEUTRAL"
    if kind == "ADJUSTMENT":
        return "ADJUSTMENT", cash_direction or "UNKNOWN", "REVIEW"
    return "OTHER", cash_direction or "UNKNOWN", "REVIEW"


def _account_activity_row(
    raw_type,
    date_str,
    *,
    amount=None,
    base_amount=None,
    currency="USD",
    ticker=None,
    quantity=None,
    price_per_share=None,
    fees=0.0,
    description="",
):
    """Return a normalized optional account-activity row, or ``None``.

    A dated amount is enough to retain an otherwise unknown broker action.
    Security/corporate actions may instead carry a quantity that can be valued
    later from market history.
    """
    if not date_str:
        return None
    numeric_amount = _safe_float(amount)
    numeric_base_amount = _safe_float(base_amount)
    numeric_quantity = _safe_float(quantity)
    numeric_price = _safe_float(price_per_share)
    numeric_fees = abs(_safe_float(fees) or 0.0)
    # Brokers write "-" or leave the column blank on cash rows; only a real
    # ISO code names a currency.
    normalized_currency = str(currency or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", normalized_currency):
        normalized_currency = "USD"
    if numeric_base_amount is None and normalized_currency == "USD":
        numeric_base_amount = numeric_amount
    has_value = any(
        value is not None and value != 0
        for value in (numeric_amount, numeric_base_amount, numeric_quantity, numeric_fees)
    )
    if not has_value:
        return None
    normalized_ticker = str(ticker or "").strip().upper() or None
    if normalized_ticker and not (TICKER_RE.match(normalized_ticker) or is_cusip(normalized_ticker)):
        normalized_ticker = None
    activity_type, direction, treatment = _classify_account_activity(
        raw_type,
        description,
        ticker=normalized_ticker,
        amount=numeric_amount,
        quantity=numeric_quantity,
    )
    return {
        "date": date_str,
        "activity_type": activity_type,
        "direction": direction,
        "performance_treatment": treatment,
        "amount": numeric_amount,
        "base_amount": numeric_base_amount,
        "currency": normalized_currency,
        "ticker": normalized_ticker,
        "quantity": numeric_quantity,
        "price_per_share": numeric_price,
        "fees": numeric_fees,
        "raw_type": str(raw_type or "").strip(),
        "description": clean_security_description(description),
    }


def clean_security_description(value):
    """Turn broker/Excel multiline security names into a single clean label."""
    text = str(value or "")
    # Some Shear Excel exports expose OOXML carriage-return/newline escapes as
    # literal text, followed by a real line break (for example `_x000d_\n`).
    text = re.sub(r"_x(?:000d|000a)_", " ", text, flags=re.IGNORECASE)
    return " ".join(text.replace("\r", " ").replace("\n", " ").split())


def _is_csv_file(file_path, filename=None):
    name = str(filename or file_path or "").lower()
    return name.endswith(".csv")


_XLS_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _is_legacy_xls(file_path):
    """True for an Excel 97-2003 workbook, judged by its bytes, not its name.

    openpyxl reads only .xlsx/.xlsm and rejects these outright. Fidelity
    downloads re-saved from Excel arrive in this format.
    """
    try:
        with open(file_path, "rb") as fh:
            return fh.read(len(_XLS_SIGNATURE)) == _XLS_SIGNATURE
    except OSError:
        return False


def _xls_cell_value(cell, datemode):
    """Return an xlrd cell as the value openpyxl would give for the same cell."""
    import xlrd

    if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
        return None
    if cell.ctype == xlrd.XL_CELL_DATE:
        try:
            return xlrd.xldate.xldate_as_datetime(cell.value, datemode)
        except (xlrd.xldate.XLDateError, ValueError, OverflowError):
            return cell.value
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(cell.value)
    # xlrd keeps every number as a float. A whole number goes back to an int
    # so an account number reads "263923278", not "263923278.0".
    if cell.ctype == xlrd.XL_CELL_NUMBER and float(cell.value).is_integer():
        return int(cell.value)
    return cell.value


def _read_xls_rows(file_path, sheet_name=None):
    import xlrd

    book = xlrd.open_workbook(file_path, on_demand=True)
    try:
        if sheet_name and sheet_name in book.sheet_names():
            sheet = book.sheet_by_name(sheet_name)
        else:
            sheet = book.sheet_by_index(0)
        return [
            [_xls_cell_value(cell, book.datemode) for cell in sheet.row(r)]
            for r in range(sheet.nrows)
        ]
    finally:
        book.release_resources()


def _read_workbook_rows(file_path, sheet_name=None):
    """Return a list of row lists from an .xlsx/.xlsm or legacy .xls workbook."""
    if _is_legacy_xls(file_path):
        return _read_xls_rows(file_path, sheet_name)

    import openpyxl

    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active
        return [list(row) for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _read_table_rows(file_path, filename=None, sheet_name=None):
    """Return a list of row lists from either CSV or Excel."""
    if _is_csv_file(file_path, filename):
        with open(file_path, "r", encoding="utf-8-sig", newline="") as fh:
            return [row for row in csv.reader(fh)]
    return _read_workbook_rows(file_path, sheet_name)


def _row_has_values(row):
    return any(v is not None and str(v).strip() != "" for v in row)


def _row_cell(row, index, default=""):
    if index >= len(row):
        return default
    value = row[index]
    return default if value is None else value


def _rows_to_dicts(rows, header_idx=0):
    if len(rows) <= header_idx:
        return [], []
    header = [str(c or "").strip() for c in rows[header_idx]]
    data_rows = []
    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            continue
        values = list(row) + [None] * max(0, len(header) - len(row))
        data_rows.append(dict(zip(header, values)))
    return header, data_rows


def _header_key(value):
    """Normalize broker header labels so small punctuation/casing changes do not matter."""
    return re.sub(r"[^a-z0-9]+", "", str(value or "").strip().lower())


def _canonical_header(header, aliases):
    alias_map = {}
    for canonical, alias_list in aliases.items():
        for alias in [canonical, *alias_list]:
            key = _header_key(alias)
            if key and key not in alias_map:
                alias_map[key] = canonical
    return [alias_map.get(_header_key(col), str(col or "").strip()) for col in header]


def _find_header_row(rows, aliases, required, max_scan=40):
    """Find the best header row by matching required canonical columns."""
    required = set(required)
    best_idx = None
    best_header = None
    best_score = -1

    for idx, row in enumerate(rows[:max_scan]):
        if not _row_has_values(row):
            continue
        header = _canonical_header([str(c or "").strip() for c in row], aliases)
        present = {col for col in header if col}
        if not required.issubset(present):
            continue
        score = (len(required & present) * 10) + len(present & set(aliases.keys()))
        if score > best_score:
            best_idx = idx
            best_header = header
            best_score = score

    return best_idx, best_header


def _row_record(header, row):
    values = list(row) + [None] * max(0, len(header) - len(row))
    record = {}
    for key, value in zip(header, values):
        if not key:
            continue
        existing = record.get(key)
        existing_blank = existing is None or str(existing).strip() == ""
        value_blank = value is None or str(value).strip() == ""
        if key not in record or (existing_blank and not value_blank):
            record[key] = value
    return record


def _rows_to_flexible_dicts(rows, aliases, required, max_scan=40):
    header_idx, header = _find_header_row(rows, aliases, required, max_scan=max_scan)
    if header_idx is None:
        return None, [], []
    data_rows = []
    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            continue
        data_rows.append(_row_record(header, row))
    return header_idx, header, data_rows


_SPLIT_RATIO_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(?::|/|-?\s*for\s*-?)\s*(\d+(?:\.\d+)?)\s*$",
    re.IGNORECASE,
)


def parse_split_ratio(value, reverse=False):
    """New shares per old share, or None when ``value`` is not a ratio.

    Accepts a plain factor (``20``, ``0.1``) or new-to-old notation (``20:1``,
    ``20-for-1``, ``1:10``, ``1 for 10``). ``reverse`` is set by a REVERSE SPLIT
    row, whose ratio people write either way round ("10" or "1:10" for a
    one-for-ten), so it always resolves to the factor below one.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        ratio = float(value)
    elif isinstance(value, dt_time):
        # Excel turns a typed "20:1" into the time 20:01 unless the cell is text.
        ratio = value.hour / value.minute if value.minute else None
    else:
        text = str(value).strip()
        match = _SPLIT_RATIO_RE.match(text)
        if match:
            new, old = float(match.group(1)), float(match.group(2))
            ratio = new / old if old else None
        else:
            ratio = _safe_float(text)
    if not ratio or ratio <= 0 or ratio != ratio or abs(ratio - 1.0) < 1e-12:
        return None
    if reverse and ratio > 1:
        ratio = 1.0 / ratio
    return ratio


def _apply_split_events(kept, split_events):
    """Restate each ticker's earlier BUY/SELL rows in post-split units.

    The cost-basis ledger has no SPLIT type and replays raw share counts, so a
    lot bought before a split has to carry today's units to match the sells
    after it. A row is "earlier" when its date is before the split's, or on the
    same date but above the SPLIT row in the file (``_row_idx``). Shares scale
    by the ratio and price by its inverse, so each row's cost is unchanged.

    Returns one entry per split that rescaled at least one row.
    """
    applied = []
    for split in sorted(split_events, key=lambda s: (s["date"], s["row_idx"])):
        rows_adjusted = 0
        for txn in kept:
            if txn["type"] == "DIVIDEND" or txn["ticker"] != split["ticker"]:
                continue
            if (txn["date"], txn.get("_row_idx", -1)) >= (split["date"], split["row_idx"]):
                continue
            txn["shares"] = round((txn["shares"] or 0) * split["ratio"], 10)
            if txn["price_per_share"]:
                txn["price_per_share"] = txn["price_per_share"] / split["ratio"]
            rows_adjusted += 1
        if rows_adjusted:
            applied.append({
                "ticker": split["ticker"],
                "date": split["date"],
                "ratio": split["ratio"],
                "rows_adjusted": rows_adjusted,
            })
    return applied


def _parse_reinvest_bool(value):
    """Return True/False for common broker DRIP flag values, or None if blank."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().casefold()
    if text in ("", "nan", "none", "null", "n/a", "-"):
        return None
    if text in ("y", "yes", "true", "t", "1", "on", "checked", "x", "drip", "reinvest", "reinvested"):
        return True
    if text in ("n", "no", "false", "f", "0", "off", "unchecked", "cash", "not reinvested"):
        return False
    return None


# â”€â”€ Snowball Analytics â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def parse_snowball_csv(file_path, filename):
    """Parse a per-account Snowball Analytics CSV export.

    Rejects combined (multi-account) exports based on filename and content
    heuristics.
    """

    # â”€â”€ Check 1: filename â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if "combined" in filename.lower():
        raise ValueError(
            "This appears to be a combined portfolio export. "
            "Please export each account individually from Snowball."
        )

    # â”€â”€ Read all rows â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    _, rows = _rows_to_dicts(_read_table_rows(file_path, filename))

    if not rows:
        raise ValueError("The file is empty or has no data rows.")

    # â”€â”€ Check 2: multiple CASH_IN on earliest date â†’ combined export â”€â”€â”€â”€â”€â”€â”€â”€â”€
    earliest_date = None
    cash_in_dates = []
    for row in rows:
        event = (row.get("Event") or "").strip()
        raw_date = (row.get("Date") or "").strip()
        if not raw_date:
            continue
        d = _parse_date(raw_date)
        if d and (earliest_date is None or d < earliest_date):
            earliest_date = d
        if event == "CASH_IN" and d:
            cash_in_dates.append(d)

    if earliest_date:
        earliest_cash_ins = sum(1 for d in cash_in_dates if d == earliest_date)
        if earliest_cash_ins > 1:
            raise ValueError(
                "This appears to be a combined portfolio export "
                f"({earliest_cash_ins} accounts detected). "
                "Please export each account individually from Snowball."
            )

    # â”€â”€ Parse and filter rows â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    kept = []
    split_events = []
    filtered_count = 0
    importable_events = {"BUY", "SELL", "DIVIDEND"}

    for idx, row in enumerate(rows):
        event = (row.get("Event") or "").strip().upper()
        note = row.get("Note") or ""

        if event == "SPLIT":
            ticker = (row.get("Symbol") or "").strip().upper()
            raw_date = (row.get("Date") or "").strip()
            date_str = _parse_date_str(raw_date)
            ratio = _safe_float(row.get("Price"))
            if ticker and TICKER_RE.match(ticker) and date_str and ratio and ratio > 0:
                split_events.append({
                    "ticker": ticker,
                    "date": date_str,
                    "row_idx": idx,
                    "ratio": ratio,
                })
            else:
                filtered_count += 1
            continue

        # Skip non-importable event types
        if event not in importable_events:
            filtered_count += 1
            continue

        ticker = (row.get("Symbol") or "").strip().upper()
        if not ticker or not TICKER_RE.match(ticker):
            filtered_count += 1
            continue

        raw_date = (row.get("Date") or "").strip()
        date_str = _parse_date_str(raw_date)
        if not date_str:
            filtered_count += 1
            continue

        qty = _safe_float(row.get("Quantity"))
        price = _safe_float(row.get("Price"))
        fees = _safe_float(row.get("FeeTax") or row.get("Fee") or row.get("Fees") or row.get("Commission") or row.get("Commissions"))
        is_adjustment = ADJUSTMENT_NOTE in note

        if event == "DIVIDEND":
            # Skip dividend adjustments (cash balance corrections, not real payments)
            if is_adjustment:
                filtered_count += 1
                continue
            kept.append({
                "type": "DIVIDEND",
                "ticker": ticker,
                "date": date_str,
                "shares": None,
                "price_per_share": None,
                "fees": 0.0,
                "dividend_amount": qty,  # Quantity is dollar amount for dividends
                "notes": note.strip(),
            })
        else:
            if qty is None or qty == 0:
                filtered_count += 1
                continue

            # Handle Snowball balance adjustments â€” these are opening position
            # corrections that make the transaction math add up.
            # Positive qty â†’ BUY, negative qty â†’ SELL (convert accordingly).
            if is_adjustment:
                if qty > 0:
                    txn_type = "BUY"
                else:
                    txn_type = "SELL"
                adj_note = f"[Opening balance] {note.strip()}"
            else:
                # Regular transaction â€” negative BUY qty shouldn't happen
                # outside adjustments, but handle gracefully
                if event == "BUY" and qty < 0:
                    filtered_count += 1
                    continue
                txn_type = event
                adj_note = note.strip()

            kept.append({
                "type": txn_type,
                "ticker": ticker,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": price,
                "fees": fees or 0.0,
                "dividend_amount": None,
                "notes": adj_note,
                "_row_idx": idx,
            })

    splits_applied = len(_apply_split_events(kept, split_events))

    for txn in kept:
        txn.pop("_row_idx", None)

    # â”€â”€ DRIP detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    drip_count = _detect_drip(kept)

    # â”€â”€ Build summary â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    buys = sum(1 for t in kept if t["type"] == "BUY")
    sells = sum(1 for t in kept if t["type"] == "SELL")
    divs = sum(1 for t in kept if t["type"] == "DIVIDEND")

    return {
        "transactions": kept,
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "filtered": filtered_count,
            "drip_detected": drip_count,
            "splits_applied": splits_applied,
        },
    }


def _infer_snowball_asset_type(sector, category):
    sector = (sector or "").strip().lower()
    category = (category or "").strip().lower()
    if sector == "funds" or "fund" in category:
        return "Fund"
    if sector == "bonds":
        return "Bond"
    if sector:
        return sector.title()
    return "Security"


def parse_snowball_holdings_csv(file_path, filename):
    """Parse a Snowball holdings CSV/XLSX as a migration-style positions snapshot.

    Keeps only the fields this app can store and use meaningfully:
    ticker, description, shares, cost basis, current price/value, dividend
    metadata, dividends received, and category.
    """
    headers, rows = _rows_to_dicts(_read_table_rows(file_path, filename))

    required = {"Holding", "Holdings' name", "Shares", "Cost basis", "Current value", "Share price"}
    missing = sorted(required - set(headers))
    if missing:
        raise ValueError(
            "This does not look like a Snowball Holdings export. "
            f"Missing required columns: {', '.join(missing)}"
        )
    if not rows:
        raise ValueError("The file is empty or has no data rows.")

    positions = []
    filtered_count = 0

    for row in rows:
        ticker = (row.get("Holding") or "").strip().upper()
        if not ticker or not TICKER_RE.match(ticker):
            filtered_count += 1
            continue

        quantity = _safe_float(row.get("Shares"))
        purchase_value = _safe_float(row.get("Cost basis"))
        current_value = _safe_float(row.get("Current value"))
        current_price = _safe_float(row.get("Share price"))

        if quantity is None or quantity <= 0:
            filtered_count += 1
            continue

        if current_value is None and current_price is not None:
            current_value = quantity * current_price
        if purchase_value is None:
            filtered_count += 1
            continue

        current_value = current_value if current_value is not None else 0.0
        cost_per_share = (purchase_value / quantity) if quantity else 0.0
        annual_payment = _safe_float(row.get("Dividends")) or 0.0
        div_per_share = _safe_float(row.get("Dividends per share")) or 0.0
        total_divs_received = _safe_float(row.get("Div. received")) or 0.0
        dividend_yield = _safe_float(row.get("Dividend yield"))
        ex_div_date = _parse_date_str(row.get("Ex-dividend date"))
        div_pay_date = _parse_date_str(row.get("Date of the next payment"))
        category = (row.get("Category") or "").strip()
        sector = (row.get("Sector") or "").strip()

        positions.append({
            "ticker": ticker,
            "description": (row.get("Holdings' name") or "").strip(),
            "quantity": round(quantity, 6),
            "cost_per_share": round(cost_per_share, 6),
            "current_price": round(current_price or 0.0, 6),
            "purchase_value": round(purchase_value, 2),
            "current_value": round(current_value, 2),
            "gain_or_loss": round(current_value - purchase_value, 2),
            "div": round(div_per_share, 6),
            "dividend_yield": dividend_yield,
            "ex_div_date": ex_div_date,
            "div_pay_date": div_pay_date,
            "estim_payment_per_year": round(annual_payment, 2),
            "approx_monthly_income": round(annual_payment / 12.0, 2) if annual_payment > 0 else 0.0,
            "total_divs_received": round(total_divs_received, 2),
            "category": category,
            "classification_type": _infer_snowball_asset_type(sector, category),
            "asset_type": _infer_snowball_asset_type(sector, category),
        })

    if not positions:
        raise ValueError("No valid holdings rows were found in the Snowball holdings file.")

    return {
        "positions": positions,
        "summary": {
            "holdings": len(positions),
            "filtered": filtered_count,
            "options": 0,
        },
        "format_type": "positions",
        "source_format": "snowball_holdings",
    }


_parse_snowball_category_label = parse_snowball_category_label


def parse_snowball_categories_csv(file_path, filename):
    """Parse the category tree from a Snowball Holdings export.

    Snowball exports labels such as ``GROWTH / Growth-Stocks``. The leading
    value is the top-level category; the value after the slash is a
    subcategory. Labels without a slash, such as ``CASH``, are top-level
    categories with no children. Ticker/category assignments are retained,
    but position values, prices, dividends, and transactions are not parsed.
    """
    headers, rows = _rows_to_dicts(_read_table_rows(file_path, filename))

    required = {"Category"}
    missing = sorted(required - set(headers))
    if missing:
        raise ValueError(
            "This does not look like a Snowball category export. "
            f"Missing required columns: {', '.join(missing)}"
        )
    if not rows:
        raise ValueError("The file is empty or has no data rows.")

    categories = []
    category_index = {}
    subcategory_keys = set()
    assignments = []
    filtered_count = 0
    duplicates_skipped = 0
    for row in rows:
        category_name, subcategory_name = _parse_snowball_category_label(row.get("Category"))
        if not category_name:
            filtered_count += 1
            continue
        category_key = category_name.casefold()
        if category_key not in category_index:
            category_index[category_key] = len(categories)
            categories.append({"name": category_name, "subcategories": []})
        ticker = (row.get("Holding") or "").strip().upper()
        if ticker and TICKER_RE.match(ticker):
            assignments.append({
                "ticker": ticker,
                "category": category_name,
                "subcategory": subcategory_name,
            })
        if not subcategory_name:
            continue
        subcategory_key = (category_key, subcategory_name.casefold())
        if subcategory_key in subcategory_keys:
            duplicates_skipped += 1
            continue
        subcategory_keys.add(subcategory_key)
        categories[category_index[category_key]]["subcategories"].append(subcategory_name)

    if not categories:
        raise ValueError("No valid categories were found in the Snowball file.")

    subcategory_count = sum(len(item["subcategories"]) for item in categories)
    return {
        "categories": categories,
        "assignments": assignments,
        "summary": {
            "categories": len(categories),
            "subcategories": subcategory_count,
            "assignments": len(assignments),
            "filtered": filtered_count,
            "duplicates_skipped": duplicates_skipped,
        },
        "format_type": "categories",
        "source_format": "snowball_categories",
    }


# â”€â”€ DRIP detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _detect_drip(transactions):
    """Flag BUY transactions that look like DRIP reinvestments.

    Heuristic: a BUY on the same date and ticker as a DIVIDEND, where the
    BUY total cost is within 20% of the dividend amount.
    """
    # Build lookup: (ticker, date) â†’ list of DIVIDEND amounts
    div_lookup = defaultdict(list)
    for t in transactions:
        if t["type"] == "DIVIDEND":
            div_lookup[(t["ticker"], t["date"])].append(t["dividend_amount"] or 0)

    drip_count = 0
    for t in transactions:
        if t["type"] != "BUY":
            continue
        key = (t["ticker"], t["date"])
        if key not in div_lookup:
            continue
        buy_cost = (t["shares"] or 0) * (t["price_per_share"] or 0)
        for div_amt in div_lookup[key]:
            if div_amt > 0 and buy_cost > 0:
                ratio = buy_cost / div_amt
                if 0.8 <= ratio <= 1.2:
                    if "[DRIP]" not in (t["notes"] or ""):
                        t["notes"] = f"[DRIP] {t['notes']}".strip()
                        drip_count += 1
                    break

    return drip_count


# â”€â”€ Charles Schwab (Positions file) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

# Rows to skip in the positions CSV (not actual holdings)
_SCHWAB_SKIP_SYMBOLS = {
    "Futures Cash", "Futures Positions Market Value",
    "Cash & Cash Investments", "Positions Total",
}

_SCHWAB_POSITION_ALIASES = {
    "Symbol": ["Ticker"],
    "Description": ["Security Description", "Security Name", "Name"],
    "Asset Type": ["Type", "Security Type", "Holding Type"],
    "Qty (Quantity)": ["Qty", "Quantity", "Shares", "Qty #", "Quantity #"],
    "Cost Basis": ["Cost Basis Total", "Total Cost", "Purchase Value"],
    "Cost/Share": ["Cost Share", "Cost Basis/Share", "Average Cost", "Average Cost Basis", "Price Paid $"],
    "Price": ["Last Price", "Current Price", "Market Price", "Price $"],
    "Mkt Val (Market Value)": ["Mkt Val", "Market Value", "Current Value", "Value", "Value $"],
    "Gain $ (Gain/Loss $)": ["Gain $", "Gain/Loss $", "Total Gain $", "Unrealized Gain/Loss"],
    "Div Yld (Dividend Yield)": ["Div Yld", "Dividend Yield", "Dividend Yield %", "Yield"],
    "Reinvest?": ["Reinvest", "Reinvest Dividends", "DRIP"],
}


def _schwab_positions_from_records(records):
    """Turn Schwab position rows into holdings, cash, and skip counts.

    Shared by the single-account positions file and by each account block of
    the All-Accounts export, which repeats the very same columns.
    """
    positions = []
    filtered_count = 0
    options_count = 0
    options_value = 0.0
    cash_value = 0.0
    cash_seen = False
    reported_total = None

    for row in records:
        sym = str(row.get("Symbol") or "").strip()
        desc = str(row.get("Description") or "").strip()
        asset_type = str(row.get("Asset Type") or "").strip()

        if sym == "Positions Total":
            # Schwab's own account total. It counts open options, which this
            # importer does not carry as holdings, so keep it for reconciling.
            reported_total = _safe_float(row.get("Mkt Val (Market Value)"))
            filtered_count += 1
            continue

        if sym == "Cash & Cash Investments":
            cash_value = _safe_float(row.get("Mkt Val (Market Value)")) or 0.0
            cash_seen = True
            filtered_count += 1
            continue

        # Skip summary rows
        if sym in _SCHWAB_SKIP_SYMBOLS or not sym:
            filtered_count += 1
            continue

        # Skip options
        if asset_type == "Option" or " " in sym:
            options_count += 1
            options_value += _safe_float(row.get("Mkt Val (Market Value)")) or 0.0
            continue

        ticker = sym.upper()
        is_bond = is_cusip(ticker)
        if not is_bond and not TICKER_RE.match(ticker):
            filtered_count += 1
            continue

        qty = _safe_float(row.get("Qty (Quantity)"))
        cost_basis = _safe_float(row.get("Cost Basis"))
        cost_per_share = _safe_float(row.get("Cost/Share"))
        price = _safe_float(row.get("Price"))
        mkt_val = _safe_float(row.get("Mkt Val (Market Value)"))
        if is_bond and qty and mkt_val:
            # Schwab quotes bonds as % of par; store the per-unit value.
            price = mkt_val / qty
        gain = _safe_float(row.get("Gain $ (Gain/Loss $)"))
        div_yield = str(row.get("Div Yld (Dividend Yield)") or "").replace("%", "").strip()
        div_yield = _safe_float(div_yield)
        reinvest = _parse_reinvest_bool(row.get("Reinvest?"))

        if qty is None or qty <= 0:
            filtered_count += 1
            continue

        purchase_value = cost_basis if cost_basis is not None else qty * (cost_per_share or 0)
        if qty > 0 and purchase_value > 0:
            cost_per_share = purchase_value / qty
        current_value = mkt_val or (qty * (price or 0))

        positions.append({
            "ticker": ticker,
            "description": desc,
            "quantity": qty,
            "cost_per_share": cost_per_share or 0,
            "current_price": price or 0,
            "purchase_value": round(purchase_value, 2),
            "current_value": round(current_value, 2),
            "gain_or_loss": gain or round(current_value - purchase_value, 2),
            "dividend_yield": div_yield,
            "reinvest_dividends": reinvest,
            "asset_type": asset_type,
        })

    # Schwab can emit the same ticker more than once when lots are split across
    # sub-positions. Merge them so the import updates one consolidated holding.
    merged = {}
    for pos in positions:
        ticker = pos["ticker"]
        if ticker not in merged:
            merged[ticker] = dict(pos)
            continue

        existing = merged[ticker]
        total_qty = existing["quantity"] + pos["quantity"]
        total_purchase = existing["purchase_value"] + pos["purchase_value"]
        total_current = existing["current_value"] + pos["current_value"]
        total_gain = existing["gain_or_loss"] + pos["gain_or_loss"]

        existing["quantity"] = total_qty
        existing["purchase_value"] = round(total_purchase, 2)
        existing["current_value"] = round(total_current, 2)
        existing["gain_or_loss"] = round(total_gain, 2)
        existing["cost_per_share"] = round(total_purchase / total_qty, 4) if total_qty else 0
        existing["current_price"] = pos["current_price"] or existing["current_price"]
        existing["dividend_yield"] = pos["dividend_yield"] or existing["dividend_yield"]
        existing["reinvest_dividends"] = existing["reinvest_dividends"] or pos["reinvest_dividends"]
        if not existing["description"]:
            existing["description"] = pos["description"]
        if not existing["asset_type"]:
            existing["asset_type"] = pos["asset_type"]

    return {
        "positions": list(merged.values()),
        "filtered": filtered_count,
        "options": options_count,
        "options_value": round(options_value, 2),
        "cash": round(cash_value, 2),
        "cash_seen": cash_seen,
        "reported_total": round(reported_total, 2) if reported_total is not None else None,
    }


def parse_schwab_csv(file_path, filename):
    """Parse a Schwab Positions CSV/XLSX export.

    The positions file is the source of truth for current holdings -
    it includes shares from inter-account transfers, reverse splits,
    and all corporate actions.

    Returns a positions-based result dict (not transactions):
        {
            "positions": [ ... ],
            "summary": { "holdings": int, "filtered": int, "options": int },
            "format_type": "positions",
        }
    """

    # First line is a header like "Positions for account ..." - skip it
    # Second line is blank, then the CSV header follows
    rows = _read_table_rows(file_path, filename)
    if _schwab_looks_like_all_accounts(rows):
        raise ValueError(
            "This is a Schwab All-Accounts positions export (every account in one file). "
            "Import it with 'Charles Schwab (All Accounts Positions)' so each account "
            "can be routed to its own portfolio."
        )
    _, _, reader = _rows_to_flexible_dicts(
        rows,
        _SCHWAB_POSITION_ALIASES,
        required={"Symbol", "Qty (Quantity)"},
    )

    if not reader:
        raise ValueError(
            "Could not find the positions header row. "
            "Make sure this is a Schwab Positions export or a table with Symbol and Quantity columns."
        )

    parsed = _schwab_positions_from_records(reader)
    positions = parsed["positions"]

    if positions and all(p["purchase_value"] == 0 for p in positions):
        raise ValueError(
            "No cost basis data found - every position has a $0 cost. "
            "This usually means a Transactions file was selected with the Positions format. "
            "Please use 'Charles Schwab (Transactions)' for transaction history files."
        )

    summary = {
        "holdings": len(positions),
        "filtered": parsed["filtered"],
        "options": parsed["options"],
    }
    if parsed["cash_seen"]:
        summary["cash"] = parsed["cash"]
        summary["account_value"] = round(
            sum(position["current_value"] for position in positions) + parsed["cash"],
            2,
        )

    return {
        "positions": positions,
        "summary": summary,
        "format_type": "positions",
        "source_format": "schwab",
    }


# The All-Accounts export stacks the accounts one after another. Each block
# opens with a bare label row ("Roth_IRA ...995") on an otherwise empty line,
# then repeats the same column header, so each block parses like its own
# single-account file.
_SCHWAB_FILE_TITLE_RE = re.compile(r"^positions\s+for\b", re.I)
_SCHWAB_ACCOUNT_LABEL_RE = re.compile(
    r"^(?P<name>.*?)\s*(?:\.{2,}|\u2026|[Xx*]{3,}-?)\s*(?P<number>[A-Za-z0-9]{3,})$"
)
_SCHWAB_AS_OF_RE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")


def _schwab_account_section_label(row):
    """Return the account label when this row opens an account block.

    Account labels sit on a short line of their own, unlike the column header
    and the position rows. A name holding a comma ("Doe Family Trust, Jane Doe
    ...426") is split into cells by the CSV reader, so a short row counts too
    as long as it still reads as a masked account.
    """
    if not row:
        return ""
    cells = [str(cell or "").strip() for cell in row]
    while cells and not cells[-1]:
        cells.pop()
    if not cells or not cells[0]:
        return ""
    if len(cells) > 3:
        return ""

    text = ", ".join(cell for cell in cells if cell)
    # The file's own title line ("Positions for All-Accounts as of ...") sits
    # on a short line too, but it names the export, not an account.
    if _SCHWAB_FILE_TITLE_RE.match(text):
        return ""
    if len(cells) > 1 and not _SCHWAB_ACCOUNT_LABEL_RE.match(text):
        return ""
    return text


def _split_schwab_account_label(label):
    """Split "Roth_IRA ...995" into its name and masked account number."""
    text = str(label or "").strip()
    match = _SCHWAB_ACCOUNT_LABEL_RE.match(text)
    if not match:
        return text, ""
    return match.group("name").strip(), match.group("number").strip()


def _split_schwab_account_sections(rows):
    """Group the export's rows under the account label that opens each block."""
    sections = []
    current = None
    for row in rows:
        label = _schwab_account_section_label(row)
        if label:
            current = {"label": label, "rows": []}
            sections.append(current)
            continue
        if current is not None:
            current["rows"].append(row)
    return sections


def _schwab_all_accounts_as_of(rows):
    """Read the as-of date out of the export's title line, when it carries one."""
    for row in rows[:5]:
        if not row:
            continue
        first = str(row[0] or "").strip()
        if not _SCHWAB_FILE_TITLE_RE.match(first):
            continue
        match = _SCHWAB_AS_OF_RE.search(first)
        if match:
            month, day, year = match.groups()
            return f"{year}-{int(month):02d}-{int(day):02d}"
    return ""


def _schwab_account_blocks(rows):
    """Return the account blocks that actually carry a positions table.

    A label row on its own proves nothing - export footers and note lines sit
    on short lines too. Only a block with the position columns under it counts.
    """
    blocks = []
    for section in _split_schwab_account_sections(rows):
        _, _, records = _rows_to_flexible_dicts(
            section["rows"],
            _SCHWAB_POSITION_ALIASES,
            required={"Symbol", "Qty (Quantity)"},
        )
        if records:
            blocks.append((section["label"], records))
    return blocks


def _schwab_position_table_count(rows):
    """Count distinct Schwab position headers, even if an account label is odd."""
    count = 0
    required = {"Symbol", "Qty (Quantity)"}
    for row in rows:
        if not _row_has_values(row):
            continue
        header = _canonical_header(row, _SCHWAB_POSITION_ALIASES)
        if required.issubset({column for column in header if column}):
            count += 1
    return count


def _schwab_looks_like_all_accounts(rows):
    """True only when the export actually contains multiple account tables.

    Schwab names an export ``All-Accounts-Positions-...`` and gives it an
    All-Accounts title even when the customer has only one account. That file
    is safe for the single-account importer; rejecting by title alone prevents
    a valid import.
    """
    return (
        len(_schwab_account_blocks(rows)) > 1
        or _schwab_position_table_count(rows) > 1
    )


def parse_schwab_all_accounts_csv(file_path, filename):
    """Parse a Schwab All-Accounts Positions export - every account at once.

    Schwab's All-Accounts download stacks each account in its own block: a bare
    label row ("Roth_IRA ...995"), the usual column header, that account's
    holdings, its cash row, and a Positions Total row. Each block is parsed like
    a single-account positions file and returned on its own, so one upload can
    refresh every portfolio.

    Returns:
        {
            "accounts": [ {"account_label", "account_name", "account_number",
                           "positions": [...], "summary": {...}}, ... ],
            "summary": { ... file-wide totals ... },
            "format_type": "positions_multi",
        }
    """
    rows = _read_table_rows(file_path, filename)
    if not rows:
        raise ValueError("The file is empty or has no data rows.")

    accounts = []
    for label, records in _schwab_account_blocks(rows):
        parsed = _schwab_positions_from_records(records)
        positions = parsed["positions"]
        account_name, account_number = _split_schwab_account_label(label)
        accounts.append({
            "account_label": label,
            "account_name": account_name,
            "account_number": account_number,
            "positions": positions,
            "summary": {
                "holdings": len(positions),
                "filtered": parsed["filtered"],
                "options": parsed["options"],
                "options_value": parsed["options_value"],
                "cash": parsed["cash"],
                "account_value": round(
                    sum(p["current_value"] for p in positions) + parsed["cash"], 2
                ),
                "reported_total": parsed["reported_total"],
            },
        })

    if not accounts:
        raise ValueError(
            "No account sections were found. Schwab's All-Accounts export opens each account "
            "with its own label row (for example 'Roth_IRA ...995'). If this is a single-account "
            "download, import it with 'Charles Schwab (Positions)'."
        )

    all_positions = [pos for account in accounts for pos in account["positions"]]
    total_cash = sum(account["summary"]["cash"] for account in accounts)
    if not all_positions and not total_cash:
        raise ValueError("No holdings or cash rows were found in the Schwab All-Accounts file.")
    if all_positions and all(pos["purchase_value"] == 0 for pos in all_positions):
        raise ValueError(
            "No cost basis data found - every position has a $0 cost. "
            "This usually means a Transactions file was selected with the "
            "All Accounts Positions format."
        )

    return {
        "accounts": accounts,
        "summary": {
            "accounts": len(accounts),
            "holdings": len(all_positions),
            "filtered": sum(a["summary"]["filtered"] for a in accounts),
            "options": sum(a["summary"]["options"] for a in accounts),
            "options_value": round(sum(a["summary"]["options_value"] for a in accounts), 2),
            "cash": round(sum(a["summary"]["cash"] for a in accounts), 2),
            "account_value": round(sum(a["summary"]["account_value"] for a in accounts), 2),
        },
        "as_of": _schwab_all_accounts_as_of(rows),
        "format_type": "positions_multi",
        "source_format": "schwab_all_accounts",
    }


_ETRADE_POSITION_ALIASES = {
    "Symbol": ["Ticker"],
    "Cusip": ["CUSIP", "CUSIP #", "Cusip #"],
    "Description": ["Security Description", "Security Name", "Name", "Symbol Description"],
    "Qty #": ["Qty", "Quantity", "Shares", "Quantity #", "Qty (Quantity)"],
    "Price Paid $": ["Price Paid", "Cost/Share", "Average Cost", "Average Cost Basis", "Cost Basis/Share"],
    "Last Price $": ["Last Price", "Current Price", "Market Price", "Price", "Price $"],
    "Value $": ["Value", "Market Value", "Current Value", "Mkt Val", "Mkt Val (Market Value)"],
    "Total Cost": ["Cost Basis", "Cost Basis Total", "Total Cost $", "Purchase Value"],
    "Total Gain $": ["Total Gain", "Gain $", "Gain/Loss $", "Total Gain/Loss $"],
    "Dividend Yield %": ["Dividend Yield", "Div Yld", "Div Yld (Dividend Yield)", "Yield"],
}


def parse_etrade_csv(file_path, filename):
    """Parse an E*TRADE portfolio download CSV/XLSX as current positions.

    Returns a positions-based result dict similar to the Schwab parser.
    """
    rows = _read_table_rows(file_path, filename)

    if not rows:
        raise ValueError("The file is empty.")

    account_name = ""
    account_value = 0.0
    cash_value = 0.0
    header_idx = None
    header = None

    for idx, row in enumerate(rows):
        first = str(_row_cell(row, 0)).strip()
        second = str(_row_cell(row, 1)).strip()

        if first == "Account" and second == "Net Account Value":
            data_idx = idx + 1
            while data_idx < len(rows) and not _row_has_values(rows[data_idx]):
                data_idx += 1
            if data_idx < len(rows):
                account_row = rows[data_idx]
                account_name = str(_row_cell(account_row, 0)).strip()
                account_value = _safe_float(account_row[1] if len(account_row) > 1 else None) or 0.0
                cash_value = _safe_float(account_row[7] if len(account_row) > 7 else None) or 0.0

    header_idx, header = _find_header_row(
        rows,
        _ETRADE_POSITION_ALIASES,
        required={"Symbol", "Qty #"},
    )

    if header_idx is None:
        raise ValueError(
            "Could not find the E*TRADE holdings table. "
            "Make sure this is an E*TRADE portfolio download export or a table with Symbol and Quantity columns."
        )

    positions = []
    filtered_count = 0

    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            continue

        first = str(_row_cell(row, 0)).strip()
        if first.startswith("Generated at"):
            break

        record = _row_record(header, row)

        ticker = str(record.get("Symbol") or "").strip().upper()
        if (not ticker or ticker == "--") and is_cusip(record.get("Cusip")):
            ticker = str(record.get("Cusip")).strip().upper()
        if not ticker or ticker in {"CASH", "TOTAL"}:
            filtered_count += 1
            if ticker == "CASH":
                cash_value = _safe_float(record.get("Value $")) or cash_value
            if ticker == "TOTAL":
                account_value = _safe_float(record.get("Value $")) or account_value
            continue

        ticker, is_bond = _resolve_security(ticker, record.get("Cusip"))
        if not is_bond and not TICKER_RE.match(ticker):
            filtered_count += 1
            continue

        qty = _safe_float(record.get("Qty #"))
        cost_per_share = _safe_float(record.get("Price Paid $"))
        current_price = _safe_float(record.get("Last Price $"))
        current_value = _safe_float(record.get("Value $"))
        purchase_value = _safe_float(record.get("Total Cost"))
        gain_or_loss = _safe_float(record.get("Total Gain $"))

        if qty is None or qty <= 0:
            filtered_count += 1
            continue

        if is_bond:
            # Bonds are quoted as % of par; store per-unit figures so the
            # app's quantity x price equals the dollar value.
            if current_value:
                current_price = current_value / qty
            if purchase_value:
                cost_per_share = purchase_value / qty

        purchase_value = purchase_value if purchase_value is not None else qty * (cost_per_share or 0)
        current_value = current_value if current_value is not None else qty * (current_price or 0)
        if gain_or_loss is None:
            gain_or_loss = round(current_value - purchase_value, 2)

        positions.append({
            "ticker": ticker,
            "description": clean_security_description(record.get("Description")),
            "quantity": qty,
            "cost_per_share": cost_per_share or 0.0,
            "current_price": current_price or 0.0,
            "purchase_value": round(purchase_value, 2),
            "current_value": round(current_value, 2),
            "gain_or_loss": round(gain_or_loss, 2),
            "dividend_yield": _safe_float(record.get("Dividend Yield %")),
            "reinvest_dividends": None,
            "asset_type": "Security",
        })

    if not positions:
        raise ValueError("No holdings rows were found in the E*TRADE file.")

    if all(p["cost_per_share"] == 0 for p in positions):
        raise ValueError(
            "No cost basis data found â€” every position has a $0 cost. "
            "This usually means a Transactions file was selected with the Positions format. "
            "Please use the correct Transactions format for transaction history files."
        )

    return {
        "positions": positions,
        "summary": {
            "holdings": len(positions),
            "filtered": filtered_count,
            "cash": round(cash_value, 2),
            "account_value": round(account_value, 2),
        },
        "format_type": "positions",
        "account_name": account_name,
    }


def _fidelity_read_xlsx(file_path, sheet_name=None):
    return _read_workbook_rows(file_path, sheet_name)


def _fidelity_read_csv(file_path):
    with open(file_path, "r", encoding="utf-8-sig", newline="") as fh:
        return [row for row in csv.reader(fh)]


def _fidelity_read_rows(file_path, filename, sheet_name=None):
    if str(filename or file_path).lower().endswith(".csv"):
        return _fidelity_read_csv(file_path)
    return _fidelity_read_xlsx(file_path, sheet_name)


def _fidelity_row_record(header, row):
    return _row_record(header, row)


def _fidelity_clean_position_rows(rows, header_idx, header):
    """Keep only actual Fidelity position/cash rows after the header.

    Fidelity CSV exports append legal disclaimers and a download timestamp in
    the first column.  Because that column is normally the account number,
    those footer rows must be removed before account validation.  Clean
    exports pass through unchanged.
    """
    cleaned_rows = []
    filtered_count = 0

    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            continue

        record = _fidelity_row_record(header, row)
        ticker = str(record.get("Symbol") or "").strip().upper()
        holding_type = str(record.get("Type") or "").strip().lower()
        quantity = _safe_float(record.get("Quantity"))
        is_cash = holding_type == "cash" or ticker.endswith("**")
        is_position = bool(
            ticker
            and (TICKER_RE.match(ticker) or is_cusip(ticker))
            and quantity is not None
            and quantity > 0
        )

        if is_cash or is_position:
            cleaned_rows.append(row)
        else:
            filtered_count += 1

    return cleaned_rows, filtered_count


def _fidelity_parse_percent_fraction(raw):
    if isinstance(raw, str) and raw.strip().endswith("%"):
        return _safe_float(raw.strip().rstrip("%"))
    val = _safe_float(raw)
    if val is None:
        return None
    return val * 100.0


# The website's Positions download and Fidelity Trader+'s positions export
# name the same fields differently; Trader+ uses "Last", "$ Avg Cost",
# "Basis", "$ Total G/L", "Value", and the "Div ..." columns.
_FIDELITY_POSITION_ALIASES = {
    "Account Number": ["Account #", "Acct #", "Account No", "Account Number"],
    "Account Name": ["Account", "Account Description", "Portfolio"],
    "Symbol": ["Ticker"],
    "Description": ["Security Description", "Security name", "Name"],
    "Last Price": ["Last price", "Price", "Current Price", "Market Price", "Last"],
    "Current value": ["Current Value", "Market Value", "Market value", "Value", "Value $"],
    "Cost basis total": [
        "Cost Basis Total", "Cost basis", "Cost Basis", "Total Cost", "Purchase Value", "Basis",
    ],
    "Average cost basis": [
        "Average Cost Basis", "Average cost", "Cost/Share", "Price Paid $", "$ Avg Cost",
    ],
    "Total gain/loss $": [
        "Total Gain/Loss Dollar", "Total gain/loss dollar", "Gain/Loss $", "Total Gain $",
        "$ Total G/L",
    ],
    "Dist. yield": [
        "Distribution Yield", "Distribution yield", "Dist yield", "Dividend Yield", "Yield",
        "Dist. rate", "Dist rate", "Distribution Rate", "Distribution rate",
    ],
    "Amount per share": ["Amount Per Share", "Dividend Amount", "Dividend Per Share", "Div Amt"],
    "Ex-date": ["Ex Date", "Ex-dividend Date", "Ex Dividend Date", "Div Ex-Date"],
    "Pay date": ["Pay Date", "Payment Date", "Div Pay Date"],
    "Est. annual income": ["Estimated Annual Income", "Est Annual Income", "Annual Income"],
    "Type": ["Asset Type", "Security Type", "Holding Type"],
    "Quantity": ["Qty", "Shares", "Qty #", "Quantity #"],
}


_FIDELITY_TRANSACTION_ALIASES = {
    "Run Date": ["Date", "Settlement Date", "Trade Date", "Activity Date"],
    "Account": ["Account Name", "Account Nickname"],
    "Account Number": ["Account #", "Account No", "Acct Number"],
    "Action": ["Transaction Type", "Type", "Activity Type"],
    "Symbol": ["Ticker"],
    "Quantity": ["Qty", "Shares", "Qty #", "Quantity #"],
    "Price ($)": ["Price", "Price $", "Price Paid $"],
    "Amount ($)": ["Amount", "Amount $", "Net Amount"],
    "Commission ($)": ["Commission", "Commissions", "Commission $"],
    "Fees ($)": ["Fees", "Fee", "Fees $"],
}


_GENERIC_TRANSACTION_ALIASES = {
    "Date": ["Transaction Date", "Trade Date", "Activity Date", "Payment Date"],
    "Ex Date": ["Ex-Date", "Ex Dividend Date", "Ex-dividend Date"],
    "Coverage Start": ["History Start", "Statement Start", "Period Start"],
    "Coverage End": ["History End", "Statement End", "Period End"],
    "Type": ["Transaction Type", "Action", "Activity", "Event"],
    "Ticker": ["Symbol", "Stock", "ETF"],
    "Shares": ["Quantity", "Qty", "Units"],
    "Price Per Share": ["Price", "Share Price", "Price/Share", "Price Per Share ($)"],
    "Fees": ["Fee", "Commission", "Commissions", "Fees & Commissions"],
    "Dividend Amount": ["Dividend", "Amount", "Cash Amount", "Income Amount"],
    "Split Ratio": ["Ratio", "Split", "Split Factor"],
    "Notes": ["Note", "Description", "Memo"],
}


_SLASH_DATE = re.compile(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})\s*$")


def _generic_date_order(values):
    """Decide whether a generic file's slash dates are month/day or day/month.

    Returns (day_first, note). A first number above 12 (13/10/2026) can only be
    day/month; a second number above 12 (1/15/2026) can only be month/day.
    A file showing both is refused, since every ambiguous date in it could be
    read either way. When nothing settles it, dates are read month/day (US) and
    the note says so.
    """
    day_first_seen = month_first_seen = ambiguous = False
    for value in values:
        if value is None or isinstance(value, datetime):
            continue
        m = _SLASH_DATE.match(str(value))
        if not m:
            continue
        first, second = int(m.group(1)), int(m.group(2))
        if first > 12 and second <= 12:
            day_first_seen = True
        elif second > 12 and first <= 12:
            month_first_seen = True
        elif first != second:
            ambiguous = True
    if day_first_seen and month_first_seen:
        raise ValueError(
            "This file mixes month/day dates (like 1/15/2026) with day/month dates "
            "(like 15/01/2026), so some dates cannot be read safely. Use one order "
            "throughout, or write dates as YYYY-MM-DD."
        )
    if day_first_seen:
        return True, "Dates were read as day/month (for example 13/10/2026 is 13 October)."
    if ambiguous and not month_first_seen:
        return False, (
            "Dates like 03/10/2026 were read as month/day (US order: March 10). "
            "If this file uses day/month, change the dates to YYYY-MM-DD and preview again."
        )
    return False, None


def _generic_date_str(raw, day_first):
    """A generic file's date as YYYY-MM-DD, honouring the file's date order."""
    if raw is None or isinstance(raw, datetime):
        return _parse_date_str(raw)
    m = _SLASH_DATE.match(str(raw))
    if m:
        a, b, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if year < 100:
            year += 2000
        month, day = (b, a) if day_first else (a, b)
        try:
            return datetime(year, month, day).date().isoformat()
        except ValueError:
            return None
    return _parse_date_str(raw)


def parse_generic_transactions(file_path, filename):
    """Parse the app's generic transaction XLSX/CSV format."""
    rows = _read_table_rows(file_path, filename, "Transactions")
    if not rows:
        raise ValueError("The generic transactions file is empty.")

    header_idx, header = _find_header_row(
        rows,
        _GENERIC_TRANSACTION_ALIASES,
        required={"Date", "Type", "Ticker"},
    )
    if header_idx is None:
        raise ValueError(
            "Could not find the generic transaction columns. "
            "Use the Generic Transactions template with Date, Type, and Ticker columns."
        )

    buy_actions = {"buy", "bought", "purchase", "purchased"}
    sell_actions = {"sell", "sold", "sale"}
    dividend_actions = {
        "dividend", "cash dividend", "distribution",
        "capital gain", "capital gain distribution", "cap gain",
    }
    drip_actions = {
        "drip", "reinvest", "reinvestment",
        "dividend reinvestment", "reinvest dividend",
    }
    # Money in and out of the account, kept as account activity for the
    # Dashboard's Account Alpha. The sign of the amount follows the type, so a
    # withdrawal typed as 100 or -100 means the same thing.
    cash_activity_signs = {
        "deposit": 1, "contribution": 1, "withdrawal": -1, "fee": -1, "interest": None,
    }
    share_transfer_actions = {
        "transfer in": "IN", "shares in": "IN", "transfer out": "OUT", "shares out": "OUT",
    }
    split_actions = {"split", "stock split", "forward split"}
    reverse_split_actions = {"reverse split", "reverse stock split"}

    kept = []
    split_events = []
    account_activity = []
    filtered_count = 0
    coverage_starts = []
    coverage_ends = []

    date_columns = ("Date", "Ex Date", "Coverage Start", "Coverage End")
    data_rows = [row for row in rows[header_idx + 1:] if _row_has_values(row)]
    day_first, date_note = _generic_date_order(
        _row_record(header, row).get(col) for row in data_rows for col in date_columns
    )

    for row_idx, row in enumerate(rows[header_idx + 1:]):
        if not _row_has_values(row):
            continue

        record = _row_record(header, row)
        action = str(record.get("Type") or "").strip()
        action_key = re.sub(r"[^a-z0-9]+", " ", action.casefold()).strip()
        ticker = str(record.get("Ticker") or "").strip().upper()
        date_str = _generic_date_str(record.get("Date"), day_first)
        ex_date = _generic_date_str(record.get("Ex Date"), day_first)
        coverage_start = _generic_date_str(record.get("Coverage Start"), day_first)
        coverage_end = _generic_date_str(record.get("Coverage End"), day_first)
        if coverage_start:
            coverage_starts.append(coverage_start)
        if coverage_end:
            coverage_ends.append(coverage_end)
        shares = _safe_float(record.get("Shares"))
        price = _safe_float(record.get("Price Per Share"))
        fees = abs(_safe_float(record.get("Fees")) or 0.0)
        dividend_amount = _safe_float(record.get("Dividend Amount"))
        notes = str(record.get("Notes") or "").strip()
        # A bond's CUSIP is accepted as its ticker; the template's price
        # column is already the per-unit price the app stores.
        valid_ticker = bool(ticker and (TICKER_RE.match(ticker) or is_cusip(ticker)))

        if date_str and action_key in cash_activity_signs:
            sign = cash_activity_signs[action_key]
            if dividend_amount is None or dividend_amount == 0:
                filtered_count += 1
                continue
            amount = dividend_amount if sign is None else sign * abs(dividend_amount)
            activity_row = _account_activity_row(
                action_key.title(),
                date_str,
                amount=round(amount, 2),
                ticker=ticker if valid_ticker else None,
                description=notes,
            )
            if activity_row is None:
                filtered_count += 1
            else:
                account_activity.append(activity_row)
            continue

        if date_str and action_key in share_transfer_actions:
            if not valid_ticker or shares is None or shares == 0:
                filtered_count += 1
                continue
            activity_row = _account_activity_row(
                f"Shares transferred {share_transfer_actions[action_key].lower()}",
                date_str,
                ticker=ticker,
                quantity=abs(shares),
                price_per_share=price if price and price > 0 else None,
                description=notes,
            )
            if activity_row is None:
                filtered_count += 1
            else:
                account_activity.append(activity_row)
            continue

        if not valid_ticker or not date_str:
            filtered_count += 1
            continue

        if action_key in split_actions or action_key in reverse_split_actions:
            ratio = parse_split_ratio(
                record.get("Split Ratio"),
                reverse=action_key in reverse_split_actions,
            )
            if ratio is None:
                filtered_count += 1
            else:
                split_events.append({
                    "ticker": ticker,
                    "date": date_str,
                    "row_idx": row_idx,
                    "ratio": ratio,
                })
            continue

        if action_key in buy_actions or action_key in sell_actions or action_key in drip_actions:
            if shares is None or shares == 0 or price is None or price <= 0:
                filtered_count += 1
                continue

            is_drip = action_key in drip_actions
            if is_drip:
                notes = f"[DRIP] {notes or 'Dividend Reinvestment'}"
            kept.append({
                "type": "SELL" if action_key in sell_actions else "BUY",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(shares),
                "price_per_share": abs(price),
                "fees": round(fees, 2),
                "dividend_amount": None,
                "notes": notes,
                "_row_idx": row_idx,
            })
            continue

        if action_key in dividend_actions:
            if dividend_amount is None or dividend_amount == 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "DIVIDEND",
                "ticker": ticker,
                "date": date_str,
                "ex_date": ex_date,
                "shares": None,
                "price_per_share": None,
                "fees": 0.0,
                "dividend_amount": round(dividend_amount, 2),
                "notes": notes or action.title(),
            })
            continue

        filtered_count += 1

    if not kept and not account_activity:
        raise ValueError(
            "No valid transactions were found. BUY, SELL, and DRIP rows require "
            "Date, Ticker, Shares, and Price Per Share; DIVIDEND rows require "
            "Date, Ticker, and Amount; DEPOSIT and WITHDRAWAL rows require Date and Amount."
        )

    applied_splits = _apply_split_events(kept, split_events)
    for txn in kept:
        txn.pop("_row_idx", None)

    buys = sum(1 for txn in kept if txn["type"] == "BUY")
    sells = sum(1 for txn in kept if txn["type"] == "SELL")
    dividends = sum(1 for txn in kept if txn["type"] == "DIVIDEND")
    drip_count = sum(
        1 for txn in kept
        if txn["type"] == "BUY" and "[DRIP]" in (txn["notes"] or "")
    )

    result = {
        "transactions": kept,
        "account_activity": account_activity,
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": dividends,
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": drip_count,
            "splits_applied": len(applied_splits),
        },
        "splits": applied_splits,
        "source_format": "generic_transactions",
    }
    if date_note:
        result["date_note"] = date_note
    if coverage_starts and coverage_ends:
        result["distribution_coverage"] = {
            "start_date": min(coverage_starts),
            "end_date": max(coverage_ends),
        }
    return result


def _fidelity_positions_from_records(records, lists_cash=True):
    """Normalize one Fidelity account's already-cleaned position records."""
    positions = []
    cash_value = 0.0
    cash_count = 0

    for record in records:
        ticker = (str(record.get("Symbol") or "")).strip().upper()
        description = (str(record.get("Description") or "")).strip()
        holding_type = (str(record.get("Type") or "")).strip()
        current_value = _safe_float(record.get("Current value"))
        quantity = _safe_float(record.get("Quantity"))

        # SPAXX** and unlabeled cash stay cash. A purchased money-market fund
        # such as FZDXX is labeled Cash in some Fidelity exports, but it pays
        # a monthly dividend and belongs in the holdings table / calendar.
        if ticker.endswith("**") or (
            holding_type.lower() == "cash" and (not ticker or not quantity or quantity <= 0)
        ):
            cash_value += current_value or 0.0
            cash_count += 1
            continue

        current_price = _safe_float(record.get("Last Price")) or 0.0
        if current_value is None:
            current_value = quantity * current_price if quantity is not None else 0.0
        purchase_value = _safe_float(record.get("Cost basis total"))
        cost_per_share = _safe_float(record.get("Average cost basis"))
        if is_cusip(ticker) and quantity:
            # Fidelity quotes bonds as % of par against a face-value quantity;
            # store per-unit figures so quantity x price is the dollar value.
            if current_value:
                current_price = current_value / quantity
            if purchase_value:
                cost_per_share = purchase_value / quantity
        gain_or_loss = _safe_float(record.get("Total gain/loss $"))
        purchase_value = purchase_value if purchase_value is not None else quantity * (cost_per_share or 0.0)
        gain_or_loss = gain_or_loss if gain_or_loss is not None else current_value - purchase_value
        dist_yield = _fidelity_parse_percent_fraction(record.get("Dist. yield"))
        est_annual_income = _safe_float(record.get("Est. annual income")) or 0.0

        positions.append({
            "ticker": ticker,
            "description": description,
            "quantity": quantity,
            "cost_per_share": cost_per_share or (purchase_value / quantity if quantity else 0.0),
            "current_price": current_price,
            "purchase_value": round(purchase_value, 2),
            "current_value": round(current_value, 2),
            "gain_or_loss": round(gain_or_loss, 2),
            "dividend_yield": dist_yield,
            "div": _safe_float(record.get("Amount per share")),
            "ex_div_date": _parse_date_str(record.get("Ex-date")),
            "div_pay_date": _parse_date_str(record.get("Pay date")),
            "estim_payment_per_year": round(est_annual_income, 2) if est_annual_income > 0 else None,
            "approx_monthly_income": round(est_annual_income / 12.0, 2) if est_annual_income > 0 else None,
            "reinvest_dividends": None,
            "asset_type": "Security",
        })

    positions_value = round(sum(p["current_value"] for p in positions), 2)
    summary = {
        "holdings": len(positions),
        "filtered": cash_count,
        "options": 0,
        "cash": round(cash_value, 2),
        "account_value": round(positions_value + cash_value, 2),
    }
    if not cash_count and not lists_cash:
        # A Fidelity Trader+ positions export lists securities only, so it says
        # nothing about cash. The positions import sets the portfolio's cash
        # only when the summary carries a "cash" key; leaving it out keeps the
        # balance instead of zeroing it.
        del summary["cash"]
        summary["cash_reported"] = False
    return {"positions": positions, "summary": summary}


def _fidelity_header_lists_cash(header):
    """True for the website's Positions layout, which names the account on every row.

    There a missing cash row has always meant no cash. Trader+'s positions
    export has no account columns and no cash rows.
    """
    return bool({"Account Name", "Account Number"} & set(header))


def _fidelity_position_account_groups(rows, header_idx, header):
    """Group cleaned Fidelity position rows by the account columns on each row."""
    position_rows, filtered_count = _fidelity_clean_position_rows(rows, header_idx, header)
    groups = {}

    for row in position_rows:
        record = _fidelity_row_record(header, row)
        account_name = str(record.get("Account Name") or "").strip()
        account_number = str(record.get("Account Number") or "").strip()
        number_key = re.sub(r"\W+", "", account_number).casefold()
        name_key = re.sub(r"[^a-z0-9]+", "", account_name.casefold())
        # Use both fields while parsing so a redacted sample that repeats the
        # same placeholder number still cannot merge two named accounts.
        group_key = (number_key, name_key)
        if group_key not in groups:
            groups[group_key] = {
                "account_name": account_name,
                "account_number": account_number,
                "records": [],
            }
        groups[group_key]["records"].append(record)

    return list(groups.values()), filtered_count


def _fidelity_account_label(account_name, account_number):
    """Build a readable label without displaying more than the final 4 ID characters."""
    name = str(account_name or "").strip() or "Fidelity Account"
    number = re.sub(r"\s+", "", str(account_number or "").strip())
    if not number:
        return name
    return f"{name} ...{number[-4:]}"


def _fidelity_all_accounts_as_of(rows):
    """Read Fidelity's download date footer when it is present."""
    date_re = re.compile(r"\b([A-Za-z]{3}-\d{1,2}-\d{4})\b")
    for row in reversed(rows):
        for value in row:
            text = str(value or "").strip()
            if not text.lower().startswith("date downloaded"):
                continue
            match = date_re.search(text)
            if not match:
                continue
            try:
                return datetime.strptime(match.group(1), "%b-%d-%Y").date().isoformat()
            except ValueError:
                continue
    return ""


def _read_fidelity_position_groups(file_path, filename):
    rows = _fidelity_read_rows(file_path, filename, "Position")
    if not rows:
        raise ValueError("The Fidelity positions file is empty.")

    header_idx, header = _find_header_row(
        rows,
        _FIDELITY_POSITION_ALIASES,
        required={"Symbol", "Quantity"},
    )
    if header_idx is None:
        plan_idx, _ = _find_header_row(rows, _FIDELITY_401K_ALIASES, required=_FIDELITY_401K_REQUIRED)
        if plan_idx is not None:
            raise ValueError(
                "This is a NetBenefits 401(k) transaction history, not a positions export. "
                "Import it with 'Fidelity (Transactions)': the history builds the plan's holdings."
            )
        raise ValueError(
            "Could not find the Fidelity positions columns. "
            "Make sure this is a Fidelity positions export or a table with Symbol and Quantity columns. "
            "For a 401(k) on NetBenefits, import its transaction history with 'Fidelity (Transactions)' instead."
        )

    groups, filtered_count = _fidelity_position_account_groups(rows, header_idx, header)
    lists_cash = _fidelity_header_lists_cash(header)
    for group in groups:
        group["lists_cash"] = lists_cash
    return rows, groups, filtered_count


def parse_fidelity_positions_xlsx(file_path, filename):
    """Parse a single-account Fidelity positions XLSX/XLS/CSV export."""
    _, groups, filtered_count = _read_fidelity_position_groups(file_path, filename)

    if len(groups) > 1:
        raise ValueError(
            "This appears to include more than one Fidelity account. "
            "Import it with 'Fidelity (All Accounts Positions)' so each account "
            "can be routed to its own portfolio."
        )
    if not groups:
        raise ValueError("No holdings rows were found in the Fidelity positions file.")

    group = groups[0]
    parsed = _fidelity_positions_from_records(group["records"], group["lists_cash"])
    positions = parsed["positions"]

    if not positions:
        raise ValueError("No holdings rows were found in the Fidelity positions file.")

    if all(p["cost_per_share"] == 0 for p in positions):
        raise ValueError(
            "No cost basis data found â€” every position has a $0 cost. "
            "This usually means a Transactions file was selected with the Positions format. "
            "Please use 'Fidelity (Transactions)' for transaction history files."
        )

    summary = dict(parsed["summary"])
    summary["filtered"] += filtered_count
    return {
        "positions": positions,
        "summary": summary,
        "format_type": "positions",
        "source_format": "fidelity",
        "account_name": group["account_name"],
        "account_number": group["account_number"],
    }


def parse_fidelity_all_accounts_positions(file_path, filename):
    """Parse a combined Fidelity Positions export and keep every account separate."""
    rows, groups, filtered_count = _read_fidelity_position_groups(file_path, filename)
    accounts = []

    for group in groups:
        parsed = _fidelity_positions_from_records(group["records"], group["lists_cash"])
        account_name = group["account_name"]
        account_number = group["account_number"]
        accounts.append({
            "account_label": _fidelity_account_label(account_name, account_number),
            "account_name": account_name,
            "account_number": account_number,
            "positions": parsed["positions"],
            "summary": parsed["summary"],
        })

    if not accounts:
        raise ValueError(
            "No populated Fidelity account rows were found. The All Accounts Positions "
            "file must include Account number, Account name, Symbol, and Quantity columns."
        )

    all_positions = [position for account in accounts for position in account["positions"]]
    total_cash = sum(account["summary"].get("cash", 0.0) for account in accounts)
    if not all_positions and not total_cash:
        raise ValueError("No holdings or cash rows were found in the Fidelity All Accounts file.")
    if all_positions and all(position["purchase_value"] == 0 for position in all_positions):
        raise ValueError(
            "No cost basis data found - every position has a $0 cost. "
            "This usually means a Transactions file was selected with the "
            "All Accounts Positions format."
        )

    return {
        "accounts": accounts,
        "summary": {
            "accounts": len(accounts),
            "holdings": len(all_positions),
            "filtered": filtered_count + sum(
                account["summary"]["filtered"] for account in accounts
            ),
            "options": 0,
            "options_value": 0.0,
            "cash": round(total_cash, 2),
            "account_value": round(
                sum(account["summary"]["account_value"] for account in accounts), 2
            ),
        },
        "as_of": _fidelity_all_accounts_as_of(rows),
        "format_type": "positions_multi",
        "source_format": "fidelity_all_accounts",
    }


# Cash distribution actions. Fidelity splits one ETF payout across several
# lines (ordinary dividend, short/long-term cap gain, return of capital).
# Only "DIVIDEND RECEIVED" used to import, so Daily/Weekly/Monthly Payments
# showed a partial amount while the dividend calendar (shares × full DPS)
# showed the complete payout.
_FIDELITY_DISTRIBUTION_MARKERS = (
    "DIVIDEND RECEIVED",
    "QUALIFIED DIVIDEND",
    "NONQUALIFIED DIVIDEND",
    "NON-QUALIFIED DIVIDEND",
    "ORDINARY DIVIDEND",
    "FOREIGN DIVIDEND",
    "EXEMPT-INTEREST DIVIDEND",
    "EXEMPT INTEREST DIVIDEND",
    "TAX-EXEMPT DIVIDEND",
    "LONG-TERM CAP GAIN",
    "LONG TERM CAP GAIN",
    "SHORT-TERM CAP GAIN",
    "SHORT TERM CAP GAIN",
    "RETURN OF CAPITAL",
    "ROC DISTRIBUTION",
    "LIQUIDATING DISTRIBUTION",
)
_FIDELITY_DISTRIBUTION_EXACT = {"DIVIDEND", "DIVIDENDS", "CASH DIVIDEND"}


def _fidelity_is_cash_distribution(action_upper):
    text = str(action_upper or "")
    if "WITHHELD" in text or "FOREIGN TAX" in text:
        return False
    if any(marker in text for marker in _FIDELITY_DISTRIBUTION_MARKERS):
        return True
    return text.strip() in _FIDELITY_DISTRIBUTION_EXACT


def _fidelity_distribution_note(action_upper, account=""):
    note = _fidelity_distribution_type_label(action_upper)
    account = str(account or "").strip()
    if account:
        return f"[acct:{account}] {note}"
    return note


def _fidelity_distribution_type_label(action_upper):
    text = str(action_upper or "")
    if "RETURN OF CAPITAL" in text or "ROC DISTRIBUTION" in text:
        return "Return of Capital"
    if "LONG-TERM CAP GAIN" in text or "LONG TERM CAP GAIN" in text:
        return "Long-Term Cap Gain"
    if "SHORT-TERM CAP GAIN" in text or "SHORT TERM CAP GAIN" in text:
        return "Short-Term Cap Gain"
    if "LIQUIDATING" in text:
        return "Liquidating Distribution"
    if "EXEMPT" in text:
        return "Exempt Dividend"
    if "NONQUALIFIED" in text or "NON-QUALIFIED" in text:
        return "Non-Qualified Dividend"
    return "Dividend Received"


def _fidelity_activity_account_tag(account_name, account_number):
    """Mark a parsed activity row with the account it came from.

    A single-account history export has no account columns, and its rows stay
    untagged. An All Accounts export carries every account's trades in one
    file; without this the rows were indistinguishable and all of them landed
    in whichever portfolio the file was imported into, so one account's sales
    showed up as realized gains in another. The keys are the private ones the
    importer strips once it has routed the rows.
    """
    name = str(account_name or "").strip()
    number = str(account_number or "").strip()
    if not name and not number:
        return {}
    return {
        "_account_label": _fidelity_account_label(name, number),
        "_account_name": name,
        "_account_number": number,
    }


# ── Fidelity NetBenefits (401(k) / 403(b)) history ──────────────────────────
#
# A workplace plan's history export has one row per fund per event:
#   Date, Investment, Transaction Type, Shares/Unit, Amount ($)
# There is no symbol (the fund is named, and collective trusts have no public
# ticker) and no price, so the price is Amount / Shares and the ticker comes
# from the user, once per fund, at import (see app._apply_investment_tickers);
# a fund left without one is skipped.
# Plans word their transaction types differently, so the direction of each row
# is read from the sign of Shares/Unit and the words only pick the category.

_FIDELITY_401K_ALIASES = {
    "Date": ["Run Date", "Transaction Date", "Trade Date", "As Of Date", "Activity Date"],
    "Investment": ["Investment Name", "Fund", "Fund Name", "Investment Option"],
    "Transaction Type": ["Activity", "Activity Type", "Type", "Action"],
    "Shares/Unit": ["Shares/Units", "Shares", "Units", "Shares/Unit(s)", "Share/Unit"],
    "Amount ($)": ["Amount", "Amount $", "Amount($)"],
}
_FIDELITY_401K_REQUIRED = {"Date", "Investment", "Transaction Type", "Shares/Unit", "Amount ($)"}

# Moves between funds inside the plan: a sale and a purchase, no money in or out.
_FIDELITY_401K_INTERNAL_WORDS = ("EXCHANGE", "TRANSFER", "REALLOCAT", "REBALANC", "FUND TO FUND")
# Income paid by the fund and, in a plan, always reinvested in it.
_FIDELITY_401K_INCOME_WORDS = (
    "DIVIDEND", "CAP GAIN", "CAPITAL GAIN", "INTEREST", "EARNINGS", "INCOME",
)
_FIDELITY_401K_FEE_WORDS = ("FEE", "CHARGE", "EXPENSE")
# Money arriving from outside the plan: payroll, employer money, rollovers in,
# loan repayments.
_FIDELITY_401K_CONTRIBUTION_WORDS = (
    "CONTRIB", "DEFERRAL", "MATCH", "EMPLOYER", "EMPLOYEE", "PROFIT SHAR",
    "PAYROLL", "ROLLOVER", "ROLL IN", "REPAY", "CATCH", "SAFE HARBOR", "NONELECTIVE",
)
# Money leaving the plan: withdrawals, benefit payments, loans taken,
# rollovers out, forfeitures.
_FIDELITY_401K_WITHDRAWAL_WORDS = (
    "WITHDRAW", "DISTRIBUTION", "BENEFIT", "PAYMENT", "DISBURSE", "LOAN",
    "HARDSHIP", "ROLLOVER", "RMD", "PAYOUT", "FORFEIT",
)
# Bookkeeping lines that restate value rather than move shares.
_FIDELITY_401K_IGNORE_WORDS = ("REALIZED G/L", "REALIZED GAIN", "MARKET VALUE", "CHANGE IN VALUE")

_FIDELITY_401K_TICKER_IN_NAME = re.compile(r"\(([A-Z][A-Z0-9.\-]{0,10})\)")


def fidelity_401k_investment_key(name):
    """The case- and spacing-insensitive name a fund's ticker is saved under."""
    return " ".join(str(name or "").upper().split())


def _fidelity_401k_ticker_hint(name):
    """A ticker the fund name itself carries: "Fidelity 500 Index (FXAIX)" or "FXAIX"."""
    text = fidelity_401k_investment_key(name)
    match = _FIDELITY_401K_TICKER_IN_NAME.search(text)
    if match and TICKER_RE.match(match.group(1)):
        return match.group(1)
    if text and " " not in text and len(text) <= 6 and TICKER_RE.match(text):
        return text
    return None


def _has_any(text, words):
    return any(word in text for word in words)


def _fidelity_401k_flow_type(kind, money_in):
    """The activity category for a row that moves money across the plan boundary."""
    if _has_any(kind, _FIDELITY_401K_FEE_WORDS):
        return "Fee"
    if money_in and _has_any(kind, _FIDELITY_401K_CONTRIBUTION_WORDS):
        return "Contribution"
    if not money_in and _has_any(kind, _FIDELITY_401K_WITHDRAWAL_WORDS):
        return "Withdrawal"
    return None  # revenue credits, adjustments, anything new: kept for review


def _parse_fidelity_401k_rows(rows, header_idx, header):
    kept = []
    account_activity = []
    investments = {}
    filtered_count = 0

    def add_activity(raw_type, date_str, amount, original_type, investment):
        row = _account_activity_row(
            raw_type, date_str, amount=amount, description=original_type,
        )
        if row is None:
            return
        # Classification used the plain category; keep the plan's own wording.
        row["raw_type"] = original_type
        row["description"] = clean_security_description(
            f"{original_type} · {investment}" if investment else original_type
        )
        if investment:
            # Lets a fund the user skips take its contributions and fees with it.
            row["_investment_key"] = fidelity_401k_investment_key(investment)
        account_activity.append(row)

    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            continue
        record = _row_record(header, row)
        date_str = _parse_date_str(record.get("Date"))
        if not date_str:
            filtered_count += 1  # disclaimers and plan-name lines around the table
            continue

        investment = " ".join(str(record.get("Investment") or "").split())
        original_type = " ".join(str(record.get("Transaction Type") or "").split())
        kind = original_type.upper()
        shares = _safe_float(record.get("Shares/Unit"))
        amount = _safe_float(record.get("Amount ($)"))
        key = fidelity_401k_investment_key(investment)

        if _has_any(kind, _FIDELITY_401K_IGNORE_WORDS):
            filtered_count += 1
            continue

        # Loan interest is the participant repaying the plan, not fund income.
        is_income = _has_any(kind, _FIDELITY_401K_INCOME_WORDS) and "LOAN" not in kind
        is_internal = _has_any(kind, _FIDELITY_401K_INTERNAL_WORDS)

        if not shares or not key:
            # No units moved: a cash-only plan line (or one with no fund named).
            # A negative one reverses an earlier payment.
            if is_income and key and amount:
                kept.append(_fidelity_401k_txn("DIVIDEND", key, date_str, dividend_amount=round(amount, 2),
                                               notes=_fidelity_distribution_type_label(kind)))
                investments.setdefault(key, investment)
            elif amount and not is_internal:
                flow = _fidelity_401k_flow_type(kind, amount > 0)
                add_activity(flow or original_type, date_str, amount, original_type, investment)
            else:
                filtered_count += 1
            continue

        if not amount:
            filtered_count += 1  # units without a dollar amount cannot be priced
            continue

        investments.setdefault(key, investment)
        units = abs(shares)
        dollars = abs(amount)
        price = round(dollars / units, 6)
        signed_dollars = dollars if shares > 0 else -dollars
        note = f"[401k] {original_type}" if original_type else "[401k]"

        if shares > 0 and is_income:
            # One plan row is both the payout and its reinvestment, which a
            # brokerage export lists as two rows.
            kept.append(_fidelity_401k_txn("DIVIDEND", key, date_str, dividend_amount=round(dollars, 2),
                                           notes=_fidelity_distribution_type_label(kind)))
            kept.append(_fidelity_401k_txn("BUY", key, date_str, shares=units, price=price,
                                           notes="[DRIP] Reinvestment"))
            continue

        if is_income:
            # Units out on an income row reverse a payment and its
            # reinvestment: the payment comes back out of dividend history
            # and the reinvested units are sold back.
            kept.append(_fidelity_401k_txn("DIVIDEND", key, date_str, dividend_amount=-round(dollars, 2),
                                           notes=_fidelity_distribution_type_label(kind)))
            kept.append(_fidelity_401k_txn("SELL", key, date_str, shares=units, price=price,
                                           notes="[DRIP] Reinvestment reversed"))
            continue

        kept.append(_fidelity_401k_txn("BUY" if shares > 0 else "SELL", key, date_str,
                                       shares=units, price=price, notes=note))
        if not is_internal:
            flow = _fidelity_401k_flow_type(kind, shares > 0)
            add_activity(flow or original_type, date_str, signed_dollars, original_type, investment)

    counts = {}
    for txn in kept:
        counts[txn["_investment_key"]] = counts.get(txn["_investment_key"], 0) + 1
    investment_list = [
        {
            "key": key,
            "investment": name,
            "suggested_ticker": _fidelity_401k_ticker_hint(name),
            "rows": counts.get(key, 0),
        }
        for key, name in investments.items()
    ]
    for txn in kept:
        txn["ticker"] = _fidelity_401k_ticker_hint(investments.get(txn["_investment_key"]))

    return {
        "transactions": kept,
        "account_activity": account_activity,
        "source_format": "fidelity_transactions",
        "source_variant": "fidelity_401k",
        "investments": investment_list,
        "summary": {
            "buys": sum(1 for t in kept if t["type"] == "BUY"),
            "sells": sum(1 for t in kept if t["type"] == "SELL"),
            "dividends": sum(1 for t in kept if t["type"] == "DIVIDEND"),
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": sum(1 for t in kept if "[DRIP]" in (t["notes"] or "")),
            "splits_applied": 0,
        },
    }


def _fidelity_401k_txn(kind, key, date_str, *, shares=None, price=None, dividend_amount=None, notes=""):
    return {
        "type": kind,
        "ticker": None,
        "date": date_str,
        "shares": shares,
        "price_per_share": price,
        "fees": 0.0,
        "dividend_amount": dividend_amount,
        "notes": notes,
        "_investment_key": key,
    }


def parse_fidelity_transactions_xlsx(file_path, filename):
    """Parse a Fidelity transactions XLSX/XLS/CSV export.

    Brokerage history (Run Date, Action, Symbol, ...) is parsed here; a
    NetBenefits workplace-plan history (Date, Investment, Transaction Type,
    Shares/Unit, Amount) is recognized by its header and handed to
    ``_parse_fidelity_401k_rows``.
    """
    rows = _fidelity_read_rows(file_path, filename, "Transactions")
    if not rows:
        raise ValueError("The Fidelity transactions file is empty.")

    header_idx, header = _find_header_row(
        rows,
        _FIDELITY_TRANSACTION_ALIASES,
        required={"Run Date", "Action", "Symbol"},
    )
    if header_idx is None:
        # Workplace plans (401(k), 403(b)) export from NetBenefits with fund
        # names instead of symbols and no price column.
        plan_idx, plan_header = _find_header_row(
            rows, _FIDELITY_401K_ALIASES, required=_FIDELITY_401K_REQUIRED,
        )
        if plan_idx is not None:
            return _parse_fidelity_401k_rows(rows, plan_idx, plan_header)
        raise ValueError(
            "Could not find the Fidelity transaction header row. "
            "Make sure this is a Fidelity transactions export (Run Date, Action, Symbol) "
            "or a NetBenefits 401(k) history export (Date, Investment, Transaction Type, "
            "Shares/Unit, Amount)."
        )

    kept = []
    account_activity = []
    filtered_count = 0

    for row in rows[header_idx + 1:]:
        if not any(v is not None and str(v).strip() != "" for v in row):
            continue
        record = _fidelity_row_record(header, row)
        action = (str(record.get("Action") or "")).strip()
        symbol = (str(record.get("Symbol") or "")).strip().upper()
        symbol, is_bond = _resolve_security(symbol, record.get("CUSIP") or record.get("Cusip"))
        valid_symbol = bool(symbol and (is_bond or TICKER_RE.match(symbol)))
        account_tag = _fidelity_activity_account_tag(
            record.get("Account"), record.get("Account Number"),
        )

        date_str = _parse_date_str(record.get("Run Date"))
        if not date_str:
            filtered_count += 1
            continue

        qty_val = _safe_float(record.get("Quantity"))
        price_val = _safe_float(record.get("Price ($)"))
        amount_val = _safe_float(record.get("Amount ($)"))
        commission = _safe_float(record.get("Commission ($)") or record.get("Commission") or record.get("Commissions")) or 0.0
        fees = _safe_float(record.get("Fees ($)") or record.get("Fees") or record.get("Fee")) or 0.0
        total_fees = round(abs(commission) + abs(fees), 2)
        action_upper = action.upper()
        if is_bond:
            if "YOU BOUGHT" in action_upper or action_upper in {"BUY", "BOUGHT"}:
                price_val = _bond_unit_price(amount_val, qty_val, total_fees, price_val, "BUY")
            elif "YOU SOLD" in action_upper or action_upper in {"SELL", "SOLD"} or (
                _is_bond_redemption(action, record.get("Description"))
                and qty_val and amount_val and amount_val > 0
            ):
                # Fidelity's "REDEMPTION PAYOUT" closes a matured or called bond.
                action_upper = "SELL"
                price_val = _bond_unit_price(amount_val, qty_val, total_fees, price_val, "SELL")

        # Share buys from a reinvested distribution — handled before the
        # cash-distribution check so "… CAP GAIN REINVESTMENT" stays a BUY.
        if "REINVESTMENT" in action_upper or "REINVEST" in action_upper:
            if not valid_symbol or qty_val is None or qty_val == 0 or price_val is None or price_val <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty_val),
                "price_per_share": price_val,
                "fees": total_fees,
                "dividend_amount": None,
                "notes": "[DRIP] Reinvestment",
                **account_tag,
            })
            continue

        if _fidelity_is_cash_distribution(action_upper):
            if not valid_symbol or amount_val is None or amount_val == 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "DIVIDEND",
                "ticker": symbol,
                "date": date_str,
                "shares": None,
                "price_per_share": None,
                "fees": 0.0,
                "dividend_amount": round(amount_val, 2),
                "notes": _fidelity_distribution_note(
                    action_upper, record.get("Account"),
                ),
                **account_tag,
            })
            continue

        if "YOU BOUGHT" in action_upper or action_upper in {"BUY", "BOUGHT"}:
            if not valid_symbol or qty_val is None or qty_val == 0 or price_val is None or price_val <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty_val),
                "price_per_share": price_val,
                "fees": total_fees,
                "dividend_amount": None,
                "notes": "",
                **account_tag,
            })
            continue

        if "YOU SOLD" in action_upper or action_upper in {"SELL", "SOLD"}:
            if not valid_symbol or qty_val is None or qty_val == 0 or price_val is None or price_val <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "SELL",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty_val),
                "price_per_share": price_val,
                "fees": total_fees,
                "dividend_amount": None,
                "notes": "",
                **account_tag,
            })
            continue

        activity_row = _account_activity_row(
            action,
            date_str,
            amount=amount_val,
            ticker=symbol if valid_symbol else None,
            quantity=qty_val,
            price_per_share=price_val,
            fees=total_fees,
            description=record.get("Description"),
        )
        if activity_row is not None:
            activity_row.update(account_tag)
            account_activity.append(activity_row)
        else:
            filtered_count += 1

    drip_count = sum(1 for t in kept if t["type"] == "BUY" and "[DRIP]" in (t["notes"] or ""))
    buys = sum(1 for t in kept if t["type"] == "BUY")
    sells = sum(1 for t in kept if t["type"] == "SELL")
    divs = sum(1 for t in kept if t["type"] == "DIVIDEND")

    return {
        "transactions": kept,
        "account_activity": account_activity,
        "source_format": "fidelity_transactions",
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": drip_count,
            "splits_applied": 0,
        },
    }


# â”€â”€ Charles Schwab (Transactions file) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

# Action types that represent dividend/distribution income
_SCHWAB_DIVIDEND_ACTIONS = {
    "Cash Dividend", "Non-Qualified Div", "Reinvest Dividend",
    # Schwab reports qualified stock dividends separately from ordinary cash
    # dividends. A reinvested qualified dividend is the cash leg of a DRIP;
    # the separate Reinvest Shares row is the purchase leg.
    "Qualified Dividend", "Qualified Div", "Qual Div Reinvest",
    "Qualified Div Reinvest", "Qualified Dividend Reinvest", "Special Qual Div",
    "Non-Qualified Dividend", "Non Qual Div Reinvest", "Non-Qual Div Reinvest",
    "Div Adjustment", "Long Term Cap Gain", "Long Term Cap Gain Reinvest",
    "Short Term Cap Gain Reinvest", "Ret Cap Reinvest",
    # The cash forms of the reinvested actions above. Without them a fund that
    # pays return of capital (STRC) or a quarterly special dividend (CSWC)
    # landed in account activity, outside dividend history and income totals.
    "Return Of Capital", "Special Dividend", "Short Term Cap Gain",
    "Pr Yr Cash Div", "Pr Yr Non Qual Div", "Pr Yr Non-Qual Div", "Pr Yr Div Reinvest",
    "Pr Yr Qual Div", "Pr Yr Qual Div Reinvest", "Dividend", "Dividends",
}
_SCHWAB_DIVIDEND_ACTION_KEYS = {action.lower() for action in _SCHWAB_DIVIDEND_ACTIONS}


def is_schwab_dividend_action(action):
    """True when a Schwab Action value imports as a dividend payment."""
    return str(action or "").strip().lower() in _SCHWAB_DIVIDEND_ACTION_KEYS


# Action types that represent share purchases from reinvested dividends/distributions
_SCHWAB_DRIP_ACTIONS = {"Reinvest Shares"}

# Action types that are adjustments to reinvestments (share corrections)
_SCHWAB_REINVEST_ADJ_ACTIONS = {"Reinvestment Adj"}

_SCHWAB_TRANSACTION_ALIASES = {
    "Date": ["Run Date", "Trade Date", "Settlement Date", "Activity Date"],
    "Action": ["Transaction Type", "Type", "Activity Type"],
    "Symbol": ["Ticker"],
    "Description": ["Security Description", "Name"],
    "Quantity": ["Qty", "Shares", "Qty #", "Quantity #"],
    "Price": ["Price $", "Price ($)", "Share Price"],
    "Fees & Commissions": ["Fees & Comm", "Fees", "Fee", "Commission", "Commissions"],
    "Amount": ["Amount $", "Amount ($)", "Net Amount"],
}


def _schwab_parse_amount(raw):
    """Parse a Schwab Amount field like '$1,234.56 ' or '($33.02)' â†’ float."""
    if not raw:
        return None
    s = str(raw).strip()
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("$", "").replace(",", "").strip()
    val = _safe_float(s)
    if val is not None and negative:
        val = -val
    return val


def _schwab_parse_date_field(raw):
    """Parse Schwab date like '4/14/2026' or '04/02/2026 as of 03/25/2026'.

    For 'as of' dates, use the first date (the posting/settlement date).
    Returns YYYY-MM-DD string or None.
    """
    if not raw:
        return None
    # Take the first date when "as of" is present
    date_part = str(raw).split(" as of ")[0].strip()
    return _parse_date_str(date_part)


def is_schwab_futures_sweep(row):
    return (str(row.get("raw_type") or "").strip().casefold() == "futures mm sweep"
            and not row.get("quantity") and row.get("base_amount") not in (None, 0))


def apply_schwab_activity_rules(row, sweep_treatment="REVIEW"):
    """Recognize noncash rights and respect the portfolio boundary for sweeps."""
    if (str(row.get("raw_type") or "").strip().casefold() == "dist rights trans"
            and row.get("quantity") and not row.get("amount") and not row.get("base_amount")):
        row.update(activity_type="CORPORATE_ACTION", direction="NONE", performance_treatment="NEUTRAL")
    elif is_schwab_futures_sweep(row):
        direction = "IN" if row["base_amount"] > 0 else "OUT"
        row.update(activity_type="FUTURES_SWEEP", direction=direction,
                   performance_treatment=sweep_treatment)


def parse_schwab_transactions_csv(file_path, filename):
    """Parse a Schwab Transactions CSV/XLSX export.

    Columns: Date, Action, Symbol, Description, Quantity, Price, Fees & Comm, Amount

    Returns a normalised transaction result dict with BUY, SELL, and DIVIDEND entries.
    Reinvest Shares are imported as BUY with [DRIP] tag.
    All dividend-like distributions (cash, reinvested, cap gains, return of capital)
    are imported as DIVIDEND.
    """

    rows = _read_table_rows(file_path, filename)

    if not rows:
        raise ValueError("The file is empty.")

    # Schwab transaction CSVs start directly with the header row
    # (Date,Action,Symbol,...) â€” no preamble lines like the positions file.
    # Find the header row to be safe.
    _, _, reader = _rows_to_flexible_dicts(
        rows,
        _SCHWAB_TRANSACTION_ALIASES,
        required={"Date", "Action", "Symbol"},
    )
    if not reader:
        raise ValueError(
            "Could not find the transaction header row (Date,Action,Symbol,...). "
            "Make sure this is a Schwab Transactions export or a table with Date, Action, and Symbol columns."
        )

    kept = []
    account_activity = []
    filtered_count = 0

    for row in reader:
        action = str(row.get("Action") or "").strip()
        action_key = action.lower()
        symbol = str(row.get("Symbol") or "").strip().upper()
        raw_date = row.get("Date")
        raw_qty = row.get("Quantity")
        raw_price = row.get("Price")
        raw_fees = row.get("Fees & Commissions") or row.get("Fees & Comm")
        raw_amount = row.get("Amount")

        date_str = _schwab_parse_date_field(raw_date)
        if not date_str:
            filtered_count += 1
            continue

        amount = _schwab_parse_amount(raw_amount)
        qty = _safe_float(raw_qty)
        price = _safe_float(raw_price)
        fees = _safe_float(raw_fees) or 0.0
        symbol, is_bond = _resolve_security(symbol, row.get("CUSIP"))
        valid_symbol = bool(symbol and (is_bond or TICKER_RE.match(symbol)))
        if is_bond:
            if action_key in {"buy", "bought", "you bought"}:
                price = _bond_unit_price(amount, qty, fees, price, "BUY")
            elif action_key in {"sell", "sold", "you sold"} or (
                _is_bond_redemption(action, row.get("Description")) and qty and amount and amount > 0
            ):
                # Schwab's "Full Redemption" / maturity rows close the bond.
                action_key = "sell"
                price = _bond_unit_price(amount, qty, fees, price, "SELL")

        # â”€â”€ Dividend / distribution â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if action_key in _SCHWAB_DIVIDEND_ACTION_KEYS:
            if not valid_symbol or amount is None or amount == 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "DIVIDEND",
                "ticker": symbol,
                "date": date_str,
                "shares": None,
                "price_per_share": None,
                "fees": 0.0,
                "dividend_amount": round(amount, 2),
                "notes": action,
            })
            continue

        # â”€â”€ DRIP reinvestment shares â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if action in _SCHWAB_DRIP_ACTIONS or "reinvest" in action_key and "adj" not in action_key:
            if not valid_symbol or qty is None or qty == 0 or price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": price,
                "fees": fees,
                "dividend_amount": None,
                "notes": f"[DRIP] {action}",
            })
            continue

        # â”€â”€ Reinvestment adjustment (share correction) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if action in _SCHWAB_REINVEST_ADJ_ACTIONS or "reinvestment adj" in action_key:
            if not valid_symbol or qty is None or qty == 0:
                filtered_count += 1
                continue
            # Positive qty = shares added back, negative = shares removed
            txn_type = "BUY" if qty > 0 else "SELL"
            kept.append({
                "type": txn_type,
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": price,
                "fees": fees,
                "dividend_amount": None,
                "notes": f"[Adjustment] {action}",
            })
            continue

        # â”€â”€ Buy â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if action_key in {"buy", "bought", "you bought"}:
            if not valid_symbol or qty is None or qty == 0 or price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": price,
                "fees": fees,
                "dividend_amount": None,
                "notes": "",
            })
            continue

        # â”€â”€ Sell â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if action_key in {"sell", "sold", "you sold"}:
            if not valid_symbol or qty is None or qty == 0 or price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "SELL",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": price,
                "fees": fees,
                "dividend_amount": None,
                "notes": "",
            })
            continue

        # Preserve dated account-level activity that the equity transaction
        # ledger cannot represent. Unknown rows with no usable value still
        # fall through to the legacy filtered count below.
        activity_row = _account_activity_row(
            action,
            date_str,
            amount=amount,
            ticker=symbol if valid_symbol else None,
            quantity=qty,
            price_per_share=price,
            fees=fees,
            description=row.get("Description"),
        )
        if activity_row is not None:
            apply_schwab_activity_rules(activity_row)
            account_activity.append(activity_row)
            continue

        # â”€â”€ Unknown action â€” skip â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        filtered_count += 1

    # â”€â”€ DRIP detection (for BUYs not already tagged) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    drip_count = _detect_drip(kept)
    # Don't double-count DRIP tags we already set
    already_drip = sum(1 for t in kept if t["type"] == "BUY" and "[DRIP]" in (t["notes"] or "") and t["notes"].startswith("[DRIP]"))
    drip_count = max(drip_count, already_drip)

    buys = sum(1 for t in kept if t["type"] == "BUY")
    sells = sum(1 for t in kept if t["type"] == "SELL")
    divs = sum(1 for t in kept if t["type"] == "DIVIDEND")

    return {
        "transactions": kept,
        "account_activity": account_activity,
        "source_format": "schwab_transactions",
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": drip_count,
            "splits_applied": 0,
        },
    }


# â”€â”€ E*Trade (Transaction History â€” Buys & Sells) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

_ETRADE_TRANSACTION_ALIASES = {
    "Activity/Trade Date": ["Date", "Trade Date", "Activity Date", "Run Date"],
    "Activity Type": ["Action", "Transaction Type", "Type"],
    "Symbol": ["Ticker"],
    "Cusip": ["CUSIP", "CUSIP #", "Cusip #"],
    "Description": ["Security Description", "Name"],
    "Quantity #": ["Quantity", "Qty", "Shares", "Qty #"],
    "Price $": ["Price", "Price ($)", "Share Price"],
    "Amount $": ["Amount", "Amount ($)", "Net Amount"],
    "Commission": ["Commissions", "Commission $", "Fees", "Fee", "Fees & Commissions"],
}


def _etrade_read_rows(file_path, filename):
    """Read an E*Trade transaction history CSV/XLSX and return (account_info, data_rows).

    The common E*TRADE export layout is:
        Row 1: Title (e.g. "All Transactions Activity Types")
        Row 3: Account info (e.g. "Account Activity for IRA -2797 from ...")
        Row 5: Total line
        Row 7: Column headers
        Row 8+: Data rows (until empty/disclaimer text)
    The actual header row is detected by content so renamed files and CSV exports
    with the same fields work too.
    """
    rows = _read_table_rows(file_path, filename)

    if not rows:
        raise ValueError("The E*TRADE transaction file is empty.")

    account_info = ""
    for row in rows[:20]:
        first = str(_row_cell(row, 0)).strip()
        if first.lower().startswith("account activity for"):
            account_info = first
            break

    header_idx, header = _find_header_row(
        rows,
        _ETRADE_TRANSACTION_ALIASES,
        required={"Activity/Trade Date", "Activity Type", "Symbol"},
    )
    if header_idx is None:
        raise ValueError(
            "Could not find the E*TRADE transaction header row. "
            "Make sure this is an E*TRADE transaction export or a table with Date, Activity Type, and Symbol columns."
        )

    data_rows = []
    for row in rows[header_idx + 1:]:
        # Stop at empty rows or disclaimer text
        if not _row_has_values(row):
            continue
        val = str(_row_cell(row, 0)).strip()
        # Skip disclaimer/legal text at the bottom
        if val.startswith("The information") or val.startswith("E*TRADE") or val.startswith("Under the"):
            continue
        # Must have an activity type
        record = _row_record(header, row)
        activity = record.get("Activity Type")
        if not activity:
            continue
        data_rows.append(record)

    return account_info, data_rows


def _etrade_extract_account_name(account_info):
    """Extract the account name from an E*TRADE activity header line."""
    text = (account_info or "").strip()
    if not text:
        return ""

    match = re.search(r"Account Activity for\s+(.+?)\s+from\s+", text, re.IGNORECASE)
    if match:
        return match.group(1).strip()

    return text


def _etrade_parse_date_str(raw):
    """Parse E*Trade date like '03/06/26' (MM/DD/YY) or '2026-03-06'."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    # Try MM/DD/YY (2-digit year)
    for fmt in ("%m/%d/%y", "%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except (ValueError, AttributeError):
            continue
    return _parse_date_str(s)

# Robinhood (Positions PDF + Transactions CSV)

_ROBINHOOD_DIVIDEND_CODES = {"CDIV", "MDIV", "LCAP", "SCAP"}


def _parse_money(raw):
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace("$", "").replace(",", "").strip()
    val = _safe_float(text)
    if val is None:
        return None
    return -val if negative else val


def _robinhood_clean_description(description):
    lines = []
    for line in str(description or "").splitlines():
        line = line.strip()
        if not line or line.startswith("CUSIP:") or line == "Recurring":
            continue
        lines.append(line)
    return " ".join(lines)


def parse_robinhood_positions_pdf(file_path, filename):
    """Parse a Robinhood holdings PDF as a current positions snapshot.

    Robinhood's holdings PDF does not include cost basis. To keep this as a
    positions source of truth, cost basis is initialized to current value and
    transaction history can be imported separately for recordkeeping.
    """
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError(
            "Robinhood PDF import requires the pypdf package. "
            "Install backend requirements, then try again."
        ) from exc

    reader = PdfReader(file_path)
    row_re = re.compile(
        r"^Estimated Yield:\s*(?P<yield>[0-9.]+)%\s+"
        r"(?P<ticker>[A-Z][A-Z0-9.\-/]{0,10})\s+"
        r"(?P<acct>\S+)\s+"
        r"(?P<qty>[0-9.,]+)\s+"
        r"\$(?P<price>[0-9.,]+)\s+"
        r"\$(?P<value>[0-9.,]+)\s+"
        r"\$(?P<annual>[0-9.,]+)\s+"
        r"(?P<pct>[0-9.]+)%$"
    )

    positions = []
    filtered_count = 0
    in_holdings = False
    desc_lines = []
    account_value = 0.0

    for page in reader.pages:
        text = page.extract_text() or ""
        if "Securities Held in Account" not in text and not in_holdings:
            continue

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if "Securities Held in Account" in line:
                in_holdings = True
                desc_lines = []
                continue
            if line.startswith("Total Priced Portfolio"):
                account_value = _parse_money(line.replace("Total Priced Portfolio", "").strip()) or account_value
                in_holdings = False
                desc_lines = []
                break
            if not in_holdings:
                continue
            if line.startswith("Page ") or line == "Portfolio Summary":
                continue

            match = row_re.match(line)
            if not match:
                desc_lines.append(line)
                continue

            ticker = match.group("ticker").upper()
            quantity = _safe_float(match.group("qty"))
            current_price = _safe_float(match.group("price"))
            current_value = _safe_float(match.group("value"))
            dividend_yield = _safe_float(match.group("yield"))
            annual_payment = _safe_float(match.group("annual")) or 0.0
            description = " ".join(desc_lines).strip()
            desc_lines = []

            if not ticker or not TICKER_RE.match(ticker) or quantity is None or quantity <= 0:
                filtered_count += 1
                continue

            current_price = current_price or 0.0
            current_value = current_value if current_value is not None else quantity * current_price
            positions.append({
                "ticker": ticker,
                "description": description,
                "quantity": quantity,
                "cost_per_share": current_price,
                "current_price": current_price,
                "purchase_value": round(current_value, 2),
                "current_value": round(current_value, 2),
                "gain_or_loss": 0.0,
                "dividend_yield": dividend_yield,
                "estim_payment_per_year": round(annual_payment, 2) if annual_payment > 0 else None,
                "approx_monthly_income": round(annual_payment / 12.0, 2) if annual_payment > 0 else None,
                "reinvest_dividends": None,
                "asset_type": "Security",
            })

    if not positions:
        raise ValueError(
            "No holdings rows were found in the Robinhood PDF. "
            "Make sure this is the Robinhood holdings/positions PDF."
        )

    return {
        "positions": positions,
        "summary": {
            "holdings": len(positions),
            "filtered": filtered_count,
            "options": 0,
            "account_value": round(account_value or sum(p["current_value"] for p in positions), 2),
            "cost_basis_missing": True,
        },
        "format_type": "positions",
        "source_format": "robinhood_positions",
    }


def _robinhood_parse_quantity(raw):
    text = str(raw or "").strip().upper()
    if text.endswith("S"):
        text = text[:-1]
    return _safe_float(text)


def parse_robinhood_transactions_csv(file_path, filename):
    """Parse a Robinhood transaction/activity CSV/XLSX export."""
    headers, rows = _rows_to_dicts(_read_table_rows(file_path, filename))

    required = {"Activity Date", "Instrument", "Description", "Trans Code", "Quantity", "Price", "Amount"}
    missing = sorted(required - set(headers))
    if missing:
        raise ValueError(
            "This does not look like a Robinhood transaction CSV. "
            f"Missing required columns: {', '.join(missing)}"
        )
    if not rows:
        raise ValueError("The file is empty or has no data rows.")

    kept = []
    account_activity = []
    filtered_count = 0

    for row in rows:
        code = (row.get("Trans Code") or "").strip().upper()
        ticker = (row.get("Instrument") or "").strip().upper()
        description = row.get("Description") or ""

        date_str = _parse_date_str(row.get("Activity Date"))
        if not date_str:
            filtered_count += 1
            continue

        qty = _robinhood_parse_quantity(row.get("Quantity"))
        price = _parse_money(row.get("Price"))
        amount = _parse_money(row.get("Amount"))
        note = _robinhood_clean_description(description) or code
        valid_ticker = bool(ticker and TICKER_RE.match(ticker))

        if code == "BUY":
            if not valid_ticker or qty is None or qty <= 0:
                filtered_count += 1
                continue
            if price is None and amount is not None:
                price = abs(amount) / qty
            if price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": price or 0.0,
                "fees": 0.0,
                "dividend_amount": None,
                "notes": note,
            })
        elif code == "SELL":
            if not valid_ticker or qty is None or qty <= 0:
                filtered_count += 1
                continue
            if price is None and amount is not None:
                price = abs(amount) / qty
            if price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "SELL",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": price or 0.0,
                "fees": 0.0,
                "dividend_amount": None,
                "notes": note,
            })
        elif code in _ROBINHOOD_DIVIDEND_CODES:
            if not valid_ticker or amount is None:
                filtered_count += 1
                continue
            if str(description).lstrip().upper().startswith("REVERT:"):
                amount = -abs(amount)
            kept.append({
                "type": "DIVIDEND",
                "ticker": ticker,
                "date": date_str,
                "shares": None,
                "price_per_share": None,
                "fees": 0.0,
                "dividend_amount": round(amount, 2),
                "notes": note,
            })
        elif code == "ACATI":
            if not valid_ticker or qty is None or qty <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": 0.0,
                "fees": 0.0,
                "dividend_amount": None,
                "notes": "[Transfer in] ACAT",
            })
            account_activity.append(_account_activity_row(
                code,
                date_str,
                amount=amount,
                ticker=ticker,
                quantity=qty,
                price_per_share=price,
                description=description,
            ))
        elif code == "ACATO":
            if not valid_ticker or qty is None or qty <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "SELL",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(qty),
                "price_per_share": 0.0,
                "fees": 0.0,
                "dividend_amount": None,
                "notes": "[Transfer out] ACAT",
            })
            account_activity.append(_account_activity_row(
                code,
                date_str,
                amount=amount,
                ticker=ticker,
                quantity=qty,
                price_per_share=price,
                description=description,
            ))
        else:
            activity_row = _account_activity_row(
                code,
                date_str,
                amount=amount,
                ticker=ticker if valid_ticker else None,
                quantity=qty,
                price_per_share=price,
                description=description,
            )
            if activity_row is not None:
                account_activity.append(activity_row)
            else:
                filtered_count += 1

    buys = sum(1 for t in kept if t["type"] == "BUY")
    sells = sum(1 for t in kept if t["type"] == "SELL")
    divs = sum(1 for t in kept if t["type"] == "DIVIDEND")

    return {
        "transactions": kept,
        "account_activity": account_activity,
        "source_format": "robinhood_transactions",
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": 0,
            "splits_applied": 0,
        },
    }


# â”€â”€ Helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

_SHEAR_GROUP_POSITION_ALIASES = {
    "Account Number": ["Account #", "Acct #", "Account No"],
    "Account Name": ["Account", "Account Description"],
    "Account Nick Name": ["Account Nickname", "Account Nick"],
    "Symbol/CUSIP": ["Symbol", "Ticker", "CUSIP"],
    "Description": ["Security Description", "Security Name", "Name"],
    "Quantity": ["Qty", "Shares", "Qty #", "Quantity #"],
    "Price ($)": ["Price", "Current Price", "Market Price", "Last Price"],
    "Value ($)": ["Value", "Market Value", "Current Value", "Mkt Val"],
    "Unit Cost": ["Average Cost", "Average Cost Basis", "Cost/Share", "Cost Basis/Share"],
    "Cost Basis ($)": ["Cost Basis", "Cost Basis Total", "Total Cost", "Purchase Value"],
    "Unrealized G/L ($)": ["Unrealized Gain/Loss", "Gain/Loss $", "Total Gain $", "Gain $"],
    "Security Type Description": ["Security Type", "Asset Type", "Type"],
}

_SHEAR_GROUP_ACTIVITY_ALIASES = {
    "Date": ["Activity Date", "Trade Date", "Run Date"],
    "Activity": ["Action", "Transaction Type", "Type", "Activity Type"],
    "Symbol": ["Ticker", "Symbol/CUSIP"],
    "Description": ["Security Description", "Name"],
    "Quantity": ["Qty", "Shares", "Qty #", "Quantity #"],
    "Unit Price": ["Price", "Price ($)", "Share Price"],
    "Value": ["Amount", "Amount ($)", "Net Amount", "Value ($)"],
    "Account Nickname": ["Account Nick Name", "Account Name", "Account"],
    "Account Number": ["Account #", "Acct #", "Account No"],
}


def _shear_group_account_parts(record):
    nickname = str(record.get("Account Nick Name") or record.get("Account Nickname") or "").strip()
    account_name = str(record.get("Account Name") or "").strip()
    account_number = str(record.get("Account Number") or "").strip()
    label = nickname or account_name
    if label and account_number:
        label = f"{label}, {account_number}"
    else:
        label = label or account_number
    return label, nickname or account_name, account_number


def _shear_group_account_label(record):
    label, _, _ = _shear_group_account_parts(record)
    return label


def _merge_positions_by_ticker(positions):
    merged = {}
    for pos in positions:
        ticker = pos["ticker"]
        if ticker not in merged:
            merged[ticker] = dict(pos)
            continue

        existing = merged[ticker]
        total_qty = (existing.get("quantity") or 0) + (pos.get("quantity") or 0)
        total_purchase = (existing.get("purchase_value") or 0) + (pos.get("purchase_value") or 0)
        total_current = (existing.get("current_value") or 0) + (pos.get("current_value") or 0)
        total_gain = (existing.get("gain_or_loss") or 0) + (pos.get("gain_or_loss") or 0)

        existing["quantity"] = total_qty
        existing["purchase_value"] = round(total_purchase, 2)
        existing["current_value"] = round(total_current, 2)
        existing["gain_or_loss"] = round(total_gain, 2)
        existing["cost_per_share"] = round(total_purchase / total_qty, 4) if total_qty else 0
        existing["current_price"] = pos.get("current_price") or existing.get("current_price") or 0
        if not existing.get("description"):
            existing["description"] = pos.get("description") or ""
        if not existing.get("asset_type"):
            existing["asset_type"] = pos.get("asset_type") or ""

    return list(merged.values())


def parse_shear_group_positions(file_path, filename):
    """Parse a Shear Group positions CSV/XLSX export as current holdings."""
    rows = _read_table_rows(file_path, filename)
    header_idx, header = _find_header_row(
        rows,
        _SHEAR_GROUP_POSITION_ALIASES,
        required={"Symbol/CUSIP", "Quantity"},
    )
    if header_idx is None:
        raise ValueError(
            "Could not find the Shear Group positions columns. "
            "Make sure this is a Positions CSV or Excel export with Symbol/CUSIP and Quantity columns."
        )

    positions = []
    filtered_count = 0
    cash_value = 0.0
    account_labels = set()
    cash_by_account = {}

    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            continue
        record = _row_record(header, row)
        account_label, account_name, account_number = _shear_group_account_parts(record)
        if account_label:
            account_labels.add(account_label)

        ticker = str(record.get("Symbol/CUSIP") or "").strip().upper()
        asset_type = str(record.get("Security Type Description") or "").strip()
        current_value = _safe_float(record.get("Value ($)")) or 0.0
        quantity = _safe_float(record.get("Quantity"))

        if asset_type.lower() in {"cash", "money market"} or ticker in {"CASH", "USD"}:
            cash_value += current_value
            if account_label:
                cash_by_account[account_label] = cash_by_account.get(account_label, 0.0) + current_value
            filtered_count += 1
            continue

        # All-digit symbols are this export's cash sweep lines, so only a CUSIP
        # with a letter in it is read as a bond.
        is_bond = bool(ticker) and not ticker.isdigit() and is_cusip(ticker)
        if not ticker or not (is_bond or TICKER_RE.match(ticker)) or quantity is None or quantity <= 0:
            cash_value += current_value if ticker and ticker.isdigit() else 0.0
            if account_label and ticker and ticker.isdigit():
                cash_by_account[account_label] = cash_by_account.get(account_label, 0.0) + current_value
            filtered_count += 1
            continue

        current_price = _safe_float(record.get("Price ($)")) or 0.0
        cost_per_share = _safe_float(record.get("Unit Cost"))
        purchase_value = _safe_float(record.get("Cost Basis ($)"))
        if is_bond and current_value:
            # Bonds are quoted as % of par; store the per-unit value.
            current_price = current_value / quantity
        current_value = current_value or (quantity * current_price)
        purchase_value = purchase_value if purchase_value is not None else quantity * (cost_per_share or 0.0)
        if quantity and purchase_value:
            cost_per_share = purchase_value / quantity
        gain_or_loss = _safe_float(record.get("Unrealized G/L ($)"))
        if gain_or_loss is None:
            gain_or_loss = current_value - purchase_value

        positions.append({
            "ticker": ticker,
            "description": clean_security_description(record.get("Description")),
            "quantity": quantity,
            "cost_per_share": cost_per_share or 0.0,
            "current_price": current_price,
            "purchase_value": round(purchase_value or 0.0, 2),
            "current_value": round(current_value or 0.0, 2),
            "gain_or_loss": round(gain_or_loss or 0.0, 2),
            "dividend_yield": None,
            "reinvest_dividends": None,
            "asset_type": asset_type,
            "_account_label": account_label,
            "_account_name": account_name,
            "_account_number": account_number,
        })

    raw_positions = positions
    positions = _merge_positions_by_ticker(positions)
    if not positions:
        raise ValueError("No holdings rows were found in the Shear Group positions file.")
    if all(p["purchase_value"] == 0 for p in positions):
        raise ValueError(
            "No cost basis data found - every position has a $0 cost. "
            "This usually means an Activity file was selected with the Positions format. "
            "Please use 'Shear Group (Activity)' for activity history files."
        )

    result = {
        "positions": positions,
        "summary": {
            "holdings": len(positions),
            "filtered": filtered_count,
            "options": 0,
            "cash": round(cash_value, 2),
            "account_count": len(account_labels),
            "account_value": round(sum(p["current_value"] for p in positions) + cash_value, 2),
        },
        "format_type": "positions",
        "source_format": "shear_group",
        "_raw_positions": raw_positions,
        "_cash_by_account": {label: round(value, 2) for label, value in cash_by_account.items()},
    }
    return result


def _shear_group_multi_account_identity(account_name, account_number, account_label=""):
    """Return a stable, display-safe identity shared by Positions and Activity.

    Shear Positions exports carry the full account number while Activity exports
    carry only its last four digits. Routing on the last four lets a mapping
    confirmed for Positions also apply to Activity without returning the full
    account number to the browser.
    """
    name = str(account_name or "").strip()
    digits = re.sub(r"\D+", "", str(account_number or ""))
    suffix = digits[-4:] if digits else ""
    label = name or str(account_label or "").strip()
    if suffix:
        label = f"{label}, ending {suffix}" if label else f"Account ending {suffix}"
    return label, name, suffix


def parse_shear_group_all_accounts_positions(file_path, filename):
    """Group one Shear Positions export into independently routed accounts."""
    parsed = parse_shear_group_positions(file_path, filename)
    raw_positions = parsed.pop("_raw_positions", [])
    cash_by_account = parsed.pop("_cash_by_account", {})
    grouped = {}

    def ensure_account(account_name, account_number, raw_label):
        safe_label, safe_name, suffix = _shear_group_multi_account_identity(
            account_name, account_number, raw_label
        )
        key = f"num:{suffix}" if suffix else f"label:{safe_label.casefold()}"
        account = grouped.setdefault(key, {
            "account_label": safe_label,
            "account_name": safe_name,
            "account_number": suffix,
            "positions": [],
            "cash": 0.0,
        })
        return account

    for position in raw_positions:
        account = ensure_account(
            position.get("_account_name"),
            position.get("_account_number"),
            position.get("_account_label"),
        )
        clean_position = dict(position)
        clean_position.pop("_account_label", None)
        clean_position.pop("_account_name", None)
        clean_position.pop("_account_number", None)
        account["positions"].append(clean_position)

    # Include cash-only accounts as well as cash attached to holding accounts.
    for raw_label, cash in cash_by_account.items():
        raw_name, _, raw_number = str(raw_label or "").rpartition(",")
        account = ensure_account(raw_name.strip(), raw_number.strip(), raw_label)
        account["cash"] += float(cash or 0)

    accounts = []
    for account in grouped.values():
        positions = _merge_positions_by_ticker(account.pop("positions"))
        cash = round(account.pop("cash"), 2)
        account_value = round(sum(pos.get("current_value") or 0 for pos in positions) + cash, 2)
        account["positions"] = positions
        account["summary"] = {
            "holdings": len(positions),
            "filtered": 0,
            "options": 0,
            "cash": cash,
            "account_value": account_value,
        }
        accounts.append(account)

    accounts.sort(key=lambda account: (account.get("account_name") or "", account.get("account_number") or ""))
    summary = dict(parsed.get("summary") or {})
    summary.update({
        "accounts": len(accounts),
        "holdings": sum(account["summary"]["holdings"] for account in accounts),
        "cash": round(sum(account["summary"]["cash"] for account in accounts), 2),
        "account_value": round(sum(account["summary"]["account_value"] for account in accounts), 2),
    })
    return {
        "accounts": accounts,
        "summary": summary,
        "format_type": "positions_multi",
        "source_format": "shear_group_all_accounts",
    }


def _shear_group_price_from_amount(price, amount, quantity):
    price_val = _safe_float(price)
    amount_val = _safe_float(amount)
    qty_val = _safe_float(quantity)
    if (price_val is None or price_val == 0) and amount_val is not None and qty_val:
        return abs(amount_val) / abs(qty_val)
    return price_val


def parse_shear_group_activity(file_path, filename):
    """Parse a Shear Group activity CSV/XLSX export as transactions and dividends."""
    rows = _read_table_rows(file_path, filename)
    _, _, data_rows = _rows_to_flexible_dicts(
        rows,
        _SHEAR_GROUP_ACTIVITY_ALIASES,
        required={"Date", "Activity", "Symbol"},
    )
    if not data_rows:
        raise ValueError(
            "Could not find the Shear Group activity columns. "
            "Make sure this is an Activity CSV or Excel export with Date, Activity, and Symbol columns."
        )

    kept = []
    account_activity = []
    filtered_count = 0
    account_names = set()
    dividend_actions = {"cash dividend", "interest", "long term cap gain", "short term cap gain"}
    drip_actions = {"dividend reinvest", "lt cap gain reinvest", "st cap gain reinvest", "reinvest interest"}

    for row in data_rows:
        account_label, account_name, account_number = _shear_group_account_parts(row)
        if account_label:
            account_names.add(account_label)

        activity = str(row.get("Activity") or "").strip()
        activity_key = activity.lower()
        ticker = str(row.get("Symbol") or "").strip().upper()
        ticker, is_bond = _resolve_security(ticker, row.get("CUSIP"))
        if is_bond and ticker.isdigit():
            # All-digit symbols are Shear Group's cash sweep lines, not bonds.
            is_bond = False
        valid_ticker = bool(ticker and (is_bond or TICKER_RE.match(ticker)))

        date_str = _parse_date_str(row.get("Date"))
        if not date_str:
            filtered_count += 1
            continue

        quantity = _safe_float(row.get("Quantity"))
        amount = _safe_float(row.get("Value"))
        price = _shear_group_price_from_amount(row.get("Unit Price"), row.get("Value"), row.get("Quantity"))
        if is_bond and activity_key in {"buy", "sell"}:
            price = _bond_unit_price(amount, quantity, 0.0, price, activity_key.upper())
        elif is_bond and _is_bond_redemption(activity) and quantity and amount and amount > 0:
            activity_key = "sell"
            price = _bond_unit_price(amount, quantity, 0.0, price, "SELL")

        if activity_key == "buy":
            if not valid_ticker or quantity is None or quantity == 0 or price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(quantity),
                "price_per_share": price or 0.0,
                "fees": 0.0,
                "dividend_amount": None,
                "notes": activity,
                "_account_label": account_label,
                "_account_name": account_name,
                "_account_number": account_number,
            })
        elif activity_key == "sell":
            if not valid_ticker or quantity is None or quantity == 0 or price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "SELL",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(quantity),
                "price_per_share": price or 0.0,
                "fees": 0.0,
                "dividend_amount": None,
                "notes": activity,
                "_account_label": account_label,
                "_account_name": account_name,
                "_account_number": account_number,
            })
        elif activity_key in dividend_actions:
            if not valid_ticker or amount is None:
                filtered_count += 1
                continue
            kept.append({
                "type": "DIVIDEND",
                "ticker": ticker,
                "date": date_str,
                "shares": None,
                "price_per_share": None,
                "fees": 0.0,
                "dividend_amount": round(amount, 2),
                "notes": activity,
                "_account_label": account_label,
                "_account_name": account_name,
                "_account_number": account_number,
            })
        elif activity_key in drip_actions:
            if not valid_ticker or quantity is None or quantity == 0 or price is None or price <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": ticker,
                "date": date_str,
                "shares": abs(quantity),
                "price_per_share": price or 0.0,
                "fees": 0.0,
                "dividend_amount": None,
                "notes": f"[DRIP] {activity}",
                "_account_label": account_label,
                "_account_name": account_name,
                "_account_number": account_number,
            })
        else:
            activity_row = _account_activity_row(
                activity,
                date_str,
                amount=amount,
                ticker=ticker if valid_ticker else None,
                quantity=quantity,
                price_per_share=price,
                description=row.get("Description"),
            )
            if activity_row is not None:
                activity_row.update({
                    "_account_label": account_label,
                    "_account_name": account_name,
                    "_account_number": account_number,
                })
                account_activity.append(activity_row)
            else:
                filtered_count += 1

    buys = sum(1 for t in kept if t["type"] == "BUY")
    sells = sum(1 for t in kept if t["type"] == "SELL")
    divs = sum(1 for t in kept if t["type"] == "DIVIDEND")
    drip_count = sum(1 for t in kept if t["type"] == "BUY" and "[DRIP]" in (t["notes"] or ""))

    result = {
        "transactions": kept,
        "account_activity": account_activity,
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": drip_count,
            "splits_applied": 0,
        },
        "source_format": "shear_group_activity",
    }
    if account_names:
        result["summary"]["account_count"] = len(account_names)
    return result


def parse_shear_group_all_accounts_activity(file_path, filename):
    """Group one Shear Activity export into independently routed accounts."""
    parsed = parse_shear_group_activity(file_path, filename)
    grouped = {}
    for transaction in parsed.get("transactions") or []:
        safe_label, safe_name, suffix = _shear_group_multi_account_identity(
            transaction.get("_account_name"),
            transaction.get("_account_number"),
            transaction.get("_account_label"),
        )
        key = f"num:{suffix}" if suffix else f"label:{safe_label.casefold()}"
        account = grouped.setdefault(key, {
            "account_label": safe_label,
            "account_name": safe_name,
            "account_number": suffix,
            "transactions": [],
            "account_activity": [],
        })
        clean_transaction = dict(transaction)
        clean_transaction.pop("_account_label", None)
        clean_transaction.pop("_account_name", None)
        clean_transaction.pop("_account_number", None)
        account["transactions"].append(clean_transaction)

    for activity_row in parsed.get("account_activity") or []:
        safe_label, safe_name, suffix = _shear_group_multi_account_identity(
            activity_row.get("_account_name"),
            activity_row.get("_account_number"),
            activity_row.get("_account_label"),
        )
        key = f"num:{suffix}" if suffix else f"label:{safe_label.casefold()}"
        account = grouped.setdefault(key, {
            "account_label": safe_label,
            "account_name": safe_name,
            "account_number": suffix,
            "transactions": [],
            "account_activity": [],
        })
        clean_activity = dict(activity_row)
        clean_activity.pop("_account_label", None)
        clean_activity.pop("_account_name", None)
        clean_activity.pop("_account_number", None)
        account["account_activity"].append(clean_activity)

    accounts = []
    for account in grouped.values():
        transactions = account["transactions"]
        account_activity = account["account_activity"]
        buys = sum(1 for txn in transactions if txn.get("type") == "BUY")
        sells = sum(1 for txn in transactions if txn.get("type") == "SELL")
        dividends = sum(1 for txn in transactions if txn.get("type") == "DIVIDEND")
        account["summary"] = {
            "transactions": len(transactions),
            "buys": buys,
            "sells": sells,
            "dividends": dividends,
            "account_activity": len(account_activity),
            "drip_detected": sum(
                1 for txn in transactions
                if txn.get("type") == "BUY" and "[DRIP]" in (txn.get("notes") or "")
            ),
        }
        accounts.append(account)

    accounts.sort(key=lambda account: (account.get("account_name") or "", account.get("account_number") or ""))
    summary = dict(parsed.get("summary") or {})
    summary.update({
        "accounts": len(accounts),
        "transactions": sum(account["summary"]["transactions"] for account in accounts),
        "account_activity": sum(
            account["summary"]["account_activity"] for account in accounts
        ),
    })
    return {
        "accounts": accounts,
        "summary": summary,
        "format_type": "transactions_multi",
        "source_format": "shear_group_all_accounts_activity",
    }


def _parse_date(raw):
    """Parse a date string to a datetime.date, or None."""
    if raw is None:
        return None

    if isinstance(raw, datetime):
        return raw.date()

    raw = str(raw).strip()
    if not raw:
        return None

    snowball_match = re.match(r"^[A-Za-z]{3}\s+[A-Za-z]{3}\s+\d{1,2}\s+\d{4}", raw)
    if snowball_match:
        try:
            return datetime.strptime(snowball_match.group(0), "%a %b %d %Y").date()
        except ValueError:
            pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%b-%d-%Y",
        "%B %d, %Y",  # RBC Direct Investing: "November 13, 2026"
        "%b %d, %Y",
    ):
        try:
            return datetime.strptime(raw, fmt).date()
        except (ValueError, AttributeError):
            continue
    return None


def _parse_date_str(raw):
    """Parse a date string and return YYYY-MM-DD, or None."""
    d = _parse_date(raw)
    return d.isoformat() if d else None


def _safe_float(val):
    """Convert a value to float, stripping quotes and whitespace. Returns None on failure."""
    if val is None:
        return None
    try:
        text = str(val).strip().strip('"')
        if not text or text in {"-", "--"}:
            return None
        negative = text.startswith("(") and text.endswith(")")
        text = text.strip("()").replace("$", "").replace(",", "").strip()
        if text.endswith("%"):
            text = text[:-1].strip()
        parsed = float(text)
        return -parsed if negative else parsed
    except (ValueError, TypeError):
        return None


# â”€â”€ Parser registry â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def parse_etrade_transactions_xlsx(file_path, filename):
    """Parse one E*Trade All Transactions history CSV/XLSX export.

    The file is recognized from its E*TRADE transaction headers and row content,
    so renaming the workbook or CSV does not matter. Trades, dividend payments,
    and DRIP reinvestment buys are imported from the same export.
    """
    account_info, data_rows = _etrade_read_rows(file_path, filename)
    account_name = _etrade_extract_account_name(account_info)

    if not data_rows:
        raise ValueError("No transaction rows found in the E*Trade transactions file.")

    kept = []
    account_activity = []
    filtered_count = 0

    for row in data_rows:
        activity = (str(row.get("Activity Type") or "")).strip()
        symbol = (str(row.get("Symbol") or "")).strip().upper()
        raw_date = row.get("Activity/Trade Date")
        qty = row.get("Quantity #")
        price = row.get("Price $")
        amount = row.get("Amount $")
        commission = row.get("Commission") or row.get("Commissions") or row.get("Fee") or row.get("Fees")
        description = str(row.get("Description") or "").strip()

        date_str = _etrade_parse_date_str(raw_date)
        if not date_str:
            filtered_count += 1
            continue

        qty_val = _safe_float(qty)
        price_val = _safe_float(price)
        amount_val = _safe_float(amount)
        fees = _safe_float(commission) or 0.0
        symbol, is_bond = _resolve_security(symbol, row.get("Cusip"))
        valid_symbol = bool(symbol and (is_bond or TICKER_RE.match(symbol)))

        activity_key = activity.lower()
        activity_lower = activity.lower()
        if is_bond and activity_key in {"bought", "buy", "you bought"}:
            price_val = _bond_unit_price(amount_val, qty_val, fees, price_val, "BUY")
        elif is_bond and (
            activity_key in {"sold", "sell", "you sold"}
            or (_is_bond_redemption(activity, description) and qty_val and amount_val and amount_val > 0)
        ):
            # A matured or called bond leaves the account like a sale.
            if activity_key not in {"sold", "sell", "you sold"}:
                activity_key = "sold"
            price_val = _bond_unit_price(amount_val, qty_val, fees, price_val, "SELL")
        description_lower = description.lower()
        looks_like_dividend = (
            "dividend" in activity_lower
            or "capital gain" in activity_lower
            or "dividend" in description_lower
            or "capital gain" in description_lower
        )
        looks_like_reinvestment = (
            "reinvestment" in activity_lower
            or "reinvestment" in description_lower
        )

        if activity_key in {"bought", "buy", "you bought"}:
            if not valid_symbol or qty_val is None or qty_val == 0 or price_val is None or price_val <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty_val),
                "price_per_share": price_val,
                "fees": fees,
                "dividend_amount": None,
                "notes": "[DRIP] Dividend Reinvestment" if looks_like_reinvestment or looks_like_dividend else "",
            })
        elif activity_key in {"sold", "sell", "you sold"}:
            if not valid_symbol or qty_val is None or qty_val == 0 or price_val is None or price_val <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "SELL",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty_val),
                "price_per_share": price_val,
                "fees": fees,
                "dividend_amount": None,
                "notes": "",
            })
        elif amount_val is not None and amount_val < 0 and qty_val is not None and qty_val > 0 and looks_like_dividend:
            if not valid_symbol or price_val is None or price_val <= 0:
                filtered_count += 1
                continue
            kept.append({
                "type": "BUY",
                "ticker": symbol,
                "date": date_str,
                "shares": abs(qty_val),
                "price_per_share": price_val,
                "fees": fees,
                "dividend_amount": None,
                "notes": "[DRIP] Dividend Reinvestment",
            })
        elif valid_symbol and amount_val is not None and amount_val != 0 and looks_like_dividend:
            kept.append({
                "type": "DIVIDEND",
                "ticker": symbol,
                "date": date_str,
                "shares": None,
                "price_per_share": None,
                "fees": fees,
                "dividend_amount": round(amount_val, 2),
                "notes": activity or description or "Dividend",
            })
        else:
            activity_row = _account_activity_row(
                activity,
                date_str,
                amount=amount_val,
                ticker=symbol if valid_symbol else None,
                quantity=qty_val,
                price_per_share=price_val,
                fees=fees,
                description=description,
            )
            if activity_row is not None:
                account_activity.append(activity_row)
            else:
                filtered_count += 1

    drip_count = sum(1 for t in kept if t["type"] == "BUY" and "[DRIP]" in (t["notes"] or ""))
    buys = sum(1 for t in kept if t["type"] == "BUY")
    sells = sum(1 for t in kept if t["type"] == "SELL")
    divs = sum(1 for t in kept if t["type"] == "DIVIDEND")

    return {
        "account_name": account_name,
        "transactions": kept,
        "account_activity": account_activity,
        "source_format": "etrade_transactions",
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": drip_count,
            "splits_applied": 0,
        },
    }


# Interactive Brokers (Activity Statement positions + Transaction History)

_IB_SECTION_KINDS_DATA = {"Data"}
_IB_OPTION_DESC_RE = re.compile(
    r"^\S+\s+\d{1,2}[A-Z]{3}\d{2}\s+\d+(?:\.\d+)?\s+[CP]$",
    re.I,
)
_IB_OCC_RE = re.compile(r"^[A-Z][A-Z0-9.]*\d{6}[CP]\d{8}$", re.I)
_IB_PREFERRED_RE = re.compile(r"^([A-Z][A-Z0-9.]{0,9})\s+PR([A-Z])$", re.I)
_IB_CLASS_SHARE_RE = re.compile(r"^([A-Z][A-Z0-9.]{0,9})\s+([A-Z])$", re.I)
_IB_RIGHTS_RE = re.compile(r"\s+(RTWI|RTS|RIGHTS?|WTS|WARRANT)\b", re.I)
_IB_DESC_TICKER_RE = re.compile(r"^([A-Z0-9.]+(?:\s+[A-Z0-9.]+)?)\s*\(")
_IB_BUY_TYPES = {"buy", "bought"}
_IB_SELL_TYPES = {"sell", "sold"}
_IB_DIRECTIONAL_TYPES = {"assignment", "exercise"}
_IB_DIVIDEND_TYPES = {
    "dividend",
    "dividends",
    "payment in lieu",
    "payment in lieu of dividends",
    "payment in lieu of dividend",
}
_IB_ACCOUNT_ACTIVITY_SECTIONS = (
    "Deposits & Withdrawals",
    "Broker Interest Paid and Received",
    "Interest",
    "Fees",
    "Other Fees",
    "Transaction Fees",
    "Withholding Tax",
)


def _ib_has_section(rows, section_name):
    return any(str(row[0] or "").strip() == section_name for row in rows if row)


def _ib_section_records(rows, section_name, kinds=_IB_SECTION_KINDS_DATA):
    """Yield dicts for one IB Activity/Flex CSV section.

    IB files prefix every row with ``Section,Kind`` and then the section's
    own columns. Kind is Header, Data, Total, or SubTotal.
    """
    header = None
    for row in rows:
        if not row or str(row[0] or "").strip() != section_name:
            continue
        kind = str(row[1] if len(row) > 1 else "").strip()
        if kind == "Header":
            header = [str(cell or "").strip() for cell in row[2:]]
            continue
        if header is None or kind not in kinds:
            continue
        values = list(row[2:]) + [None] * max(0, len(header) - max(0, len(row) - 2))
        record = {"_kind": kind}
        for key, value in zip(header, values):
            if key and key not in record:
                record[key] = value
        yield record


def _ib_kv_section(rows, section_name):
    mapping = {}
    for rec in _ib_section_records(rows, section_name):
        key = str(rec.get("Field Name") or "").strip()
        if key:
            mapping[key] = rec.get("Field Value")
    return mapping


def _ib_is_ib_file(rows):
    broker = str(_ib_kv_section(rows, "Statement").get("BrokerName") or "").lower()
    if "interactive broker" in broker:
        return True
    for row in rows[:80]:
        if not row:
            continue
        section = str(row[0] or "").strip()
        kind = str(row[1] if len(row) > 1 else "").strip()
        if kind in {"Header", "Data"} and section in {
            "Open Positions",
            "Transaction History",
            "Account Information",
            "Net Asset Value",
            "Financial Instrument Information",
        }:
            return True
    return False


def _ib_normalize_ticker(symbol):
    """Turn IB symbols into the app's ticker spelling, or None to skip.

    Preferred shares such as ``CIM PRB`` become ``CIM-PRB``. Class shares
    such as ``PBR A`` become ``PBR-A``. Option contracts and rights are
    dropped so they are not stored as equity holdings.
    """
    text = str(symbol or "").strip().upper()
    if not text or text in {"-", "--"}:
        return None
    compact = re.sub(r"\s+", "", text)
    if _IB_OCC_RE.match(compact) or _IB_OPTION_DESC_RE.match(text):
        return None
    if _IB_RIGHTS_RE.search(text):
        return None
    preferred = _IB_PREFERRED_RE.match(text)
    if preferred:
        ticker = f"{preferred.group(1)}-PR{preferred.group(2)}"
        return ticker if TICKER_RE.match(ticker) else None
    class_share = _IB_CLASS_SHARE_RE.match(text)
    if class_share:
        ticker = f"{class_share.group(1)}-{class_share.group(2)}"
        return ticker if TICKER_RE.match(ticker) else None
    if " " in text:
        return None
    if TICKER_RE.match(text):
        return text
    return None


def _ib_ticker_from_description(description):
    text = str(description or "").strip()
    match = _IB_DESC_TICKER_RE.match(text)
    if not match:
        return None
    return _ib_normalize_ticker(match.group(1))


def _ib_is_option_asset(category):
    return "option" in str(category or "").strip().lower()


def _ib_is_stock_asset(category):
    text = str(category or "").strip().lower()
    return text in {"stocks", "stock", "etf", "adr", "fund", "equity"}


def _ib_is_summary_row(record):
    disc = str(record.get("DataDiscriminator") or "").strip().lower()
    return disc in {"", "summary", "data"}


def _ib_parse_date(raw):
    text = str(raw or "").strip()
    if not text or text in {"-", "--"}:
        return None
    return _parse_date_str(text.split(",")[0].strip())


def _ib_usd_price(qty, price, gross_amount):
    if qty and gross_amount is not None and abs(qty) > 0:
        return abs(gross_amount) / abs(qty)
    return price


def _ib_fx_rates(rows):
    """USD-per-unit close prices from Forex Balances, with CAD total fallback."""
    rates = {"USD": 1.0}
    for rec in _ib_section_records(rows, "Forex Balances"):
        quote = str(rec.get("Description") or "").strip().upper()
        close = _safe_float(rec.get("Close Price"))
        if quote and close:
            rates[quote] = close

    pending_local = None
    pending_ccy = None
    header = None
    for row in rows:
        if not row or str(row[0] or "").strip() != "Open Positions":
            continue
        kind = str(row[1] if len(row) > 1 else "").strip()
        if kind == "Header":
            header = [str(cell or "").strip() for cell in row[2:]]
            continue
        if kind != "Total" or not header:
            continue
        rec = _row_record(header, row[2:])
        ccy = str(rec.get("Currency") or "").strip().upper()
        value = _safe_float(rec.get("Value"))
        if ccy and ccy != "USD" and value:
            pending_local = value
            pending_ccy = ccy
        elif ccy == "USD" and pending_local and pending_ccy and value:
            rates.setdefault(pending_ccy, value / pending_local)
            pending_local = None
            pending_ccy = None
    return rates


def _ib_ending_cash_usd(rows):
    for rec in _ib_section_records(rows, "Cash Report"):
        name = str(rec.get("Currency Summary") or "").strip().lower()
        currency = str(rec.get("Currency") or "").strip().lower()
        if name == "ending cash" and currency in {
            "base currency summary", "base currency", "usd",
        }:
            value = _safe_float(rec.get("Total"))
            if value is not None:
                return value
    for rec in _ib_section_records(rows, "Net Asset Value"):
        asset = str(rec.get("Asset Class") or "").strip().lower()
        if asset.startswith("cash"):
            value = _safe_float(rec.get("Current Total"))
            if value is not None:
                return value
    return 0.0


def _ib_instrument_descriptions(rows):
    descriptions = {}
    for rec in _ib_section_records(rows, "Financial Instrument Information"):
        symbol = str(rec.get("Symbol") or "").strip()
        desc = clean_security_description(rec.get("Description"))
        if not symbol or not desc:
            continue
        descriptions[symbol] = desc
        normalized = _ib_normalize_ticker(symbol)
        if normalized:
            descriptions.setdefault(normalized, desc)
    return descriptions


def _ib_account_fields(rows):
    info = _ib_kv_section(rows, "Account Information")
    account = str(info.get("Account") or "").strip()
    name = str(info.get("Name") or "").strip()
    number = account.split()[0] if account else ""
    account_name = account or name or number
    return account_name, name, number


def _ib_statement_period(rows):
    """Return the declared IB statement start/end dates, when present."""
    period = str(_ib_kv_section(rows, "Statement").get("Period") or "").strip()
    if not period:
        return None, None
    candidates = [part.strip() for part in re.split(r"\s+-\s+", period) if part.strip()]
    parsed_dates = []
    for candidate in candidates:
        parsed = _parse_date_str(candidate)
        if parsed:
            parsed_dates.append(parsed)
            continue
        for fmt in ("%B %d, %Y", "%b %d, %Y"):
            try:
                parsed_dates.append(datetime.strptime(candidate, fmt).date().isoformat())
                break
            except ValueError:
                continue
    if not parsed_dates:
        return None, None
    return min(parsed_dates), max(parsed_dates)


def _ib_statement_as_of(rows):
    """Return the ending date of the IB statement period, when present."""
    return _ib_statement_period(rows)[1]


def _ib_merge_positions(positions):
    merged = {}
    for pos in positions:
        ticker = pos["ticker"]
        if ticker not in merged:
            merged[ticker] = dict(pos)
            continue
        existing = merged[ticker]
        total_qty = existing["quantity"] + pos["quantity"]
        total_purchase = existing["purchase_value"] + pos["purchase_value"]
        total_current = existing["current_value"] + pos["current_value"]
        total_gain = existing["gain_or_loss"] + pos["gain_or_loss"]
        existing["quantity"] = total_qty
        existing["purchase_value"] = round(total_purchase, 2)
        existing["current_value"] = round(total_current, 2)
        existing["gain_or_loss"] = round(total_gain, 2)
        existing["cost_per_share"] = round(total_purchase / total_qty, 4) if total_qty else 0
        existing["current_price"] = pos["current_price"] or existing["current_price"]
        if not existing["description"]:
            existing["description"] = pos["description"]
        if not existing["asset_type"]:
            existing["asset_type"] = pos["asset_type"]
    return list(merged.values())


def _ib_txn_row(txn_type, ticker, date_str, shares, price, fees, dividend_amount, notes):
    return {
        "type": txn_type,
        "ticker": ticker,
        "date": date_str,
        "shares": shares,
        "price_per_share": price,
        "fees": fees,
        "dividend_amount": dividend_amount,
        "notes": notes,
    }


def parse_interactive_brokers_positions(file_path, filename):
    """Parse an Interactive Brokers Activity Statement CSV as current positions.

    IB's positions export is a multi-section Activity Statement, not a flat
    table. Open Positions is the source of truth for shares and cost basis.
    Options, rights, and non-stock rows are skipped. Non-USD stock rows are
    converted with the statement's FX close.
    """
    rows = _read_table_rows(file_path, filename)
    if not rows:
        raise ValueError("The file is empty.")
    if _ib_has_section(rows, "Transaction History") and not _ib_has_section(rows, "Open Positions"):
        raise ValueError(
            "This is an Interactive Brokers Transaction History export. "
            "Import it with 'Interactive Brokers (Transactions)'."
        )
    if not _ib_has_section(rows, "Open Positions"):
        raise ValueError(
            "Could not find an Open Positions section. In Interactive Brokers, "
            "download an Activity Statement CSV (Performance / Reports > Statements) "
            "and import it as Interactive Brokers (Positions)."
        )

    descriptions = _ib_instrument_descriptions(rows)
    fx_rates = _ib_fx_rates(rows)
    positions = []
    filtered_count = 0
    options_count = 0
    options_value = 0.0

    for rec in _ib_section_records(rows, "Open Positions"):
        if not _ib_is_summary_row(rec):
            filtered_count += 1
            continue
        category = rec.get("Asset Category")
        symbol = str(rec.get("Symbol") or "").strip()
        if _ib_is_option_asset(category):
            options_count += 1
            currency = str(rec.get("Currency") or "USD").strip().upper() or "USD"
            fx = fx_rates.get(currency)
            if fx is not None:
                options_value += (_safe_float(rec.get("Value")) or 0.0) * fx
            continue
        if not _ib_is_stock_asset(category):
            filtered_count += 1
            continue
        ticker = _ib_normalize_ticker(symbol)
        if not ticker:
            filtered_count += 1
            continue
        qty = _safe_float(rec.get("Quantity"))
        if qty is None or qty <= 0:
            filtered_count += 1
            continue

        currency = str(rec.get("Currency") or "USD").strip().upper() or "USD"
        fx = fx_rates.get(currency)
        if fx is None:
            filtered_count += 1
            continue

        cost_price = (_safe_float(rec.get("Cost Price")) or 0.0) * fx
        cost_basis = (_safe_float(rec.get("Cost Basis")) or 0.0) * fx
        close_price = (_safe_float(rec.get("Close Price")) or 0.0) * fx
        value = (_safe_float(rec.get("Value")) or 0.0) * fx
        unrealized = _safe_float(rec.get("Unrealized P/L"))
        if unrealized is not None:
            unrealized *= fx

        purchase_value = cost_basis if cost_basis else qty * cost_price
        current_value = value if value else qty * close_price
        if qty > 0 and purchase_value:
            cost_price = purchase_value / qty
        gain = unrealized if unrealized is not None else round(current_value - purchase_value, 2)

        positions.append({
            "ticker": ticker,
            "description": descriptions.get(symbol) or descriptions.get(ticker) or "",
            "quantity": qty,
            "cost_per_share": cost_price or 0,
            "current_price": close_price or 0,
            "purchase_value": round(purchase_value, 2),
            "current_value": round(current_value, 2),
            "gain_or_loss": round(gain, 2) if gain is not None else round(current_value - purchase_value, 2),
            "dividend_yield": None,
            "reinvest_dividends": None,
            "asset_type": str(category or "Stocks").strip(),
        })

    positions = _ib_merge_positions(positions)
    if positions and all(p["purchase_value"] == 0 for p in positions):
        raise ValueError(
            "No cost basis data found — every position has a $0 cost. "
            "This usually means a Transaction History file was selected with the "
            "Positions format. Use 'Interactive Brokers (Transactions)' for that file."
        )

    cash = _ib_ending_cash_usd(rows)
    account_name, _, account_number = _ib_account_fields(rows)
    return {
        "positions": positions,
        "account_name": account_name,
        "account_number": account_number,
        "summary": {
            "holdings": len(positions),
            "filtered": filtered_count,
            "options": options_count,
            "options_value": round(options_value, 2),
            "cash": round(cash, 2),
            "account_value": round(
                sum(position["current_value"] for position in positions) + cash,
                2,
            ),
        },
        "as_of": _ib_statement_as_of(rows),
        "format_type": "positions",
        "source_format": "interactive_brokers",
    }


def _ib_append_trade(kept, filtered_count, ticker, date_str, qty, price, fees, notes, explicit_type=None):
    if not ticker or not date_str:
        return filtered_count + 1
    if qty is None or qty == 0 or price is None or price <= 0:
        return filtered_count + 1
    txn_type = explicit_type or ("BUY" if qty > 0 else "SELL")
    kept.append(_ib_txn_row(
        txn_type,
        ticker,
        date_str,
        abs(qty),
        price,
        abs(fees or 0),
        None,
        notes,
    ))
    return filtered_count


def _ib_append_dividend(kept, filtered_count, ticker, date_str, amount, notes):
    if not ticker or not date_str or amount is None:
        return filtered_count + 1
    kept.append(_ib_txn_row(
        "DIVIDEND",
        ticker,
        date_str,
        None,
        None,
        0.0,
        round(amount, 2),
        notes,
    ))
    return filtered_count


def _ib_parse_transaction_history(rows):
    kept = []
    account_activity = []
    filtered_count = 0
    # Gross/Net Amount are stated in the account's base currency: a "CAD Debit
    # Interest" row already arrives converted. "Price Currency" describes the
    # instrument and is "-" on every cash row.
    base_currency = str(
        _ib_kv_section(rows, "Summary").get("Base Currency") or "USD"
    ).strip().upper() or "USD"
    for rec in _ib_section_records(rows, "Transaction History"):
        ttype = str(rec.get("Transaction Type") or "").strip()
        ttype_key = ttype.lower()
        symbol = str(rec.get("Symbol") or "").strip()
        description = str(rec.get("Description") or "").strip()
        ticker = _ib_normalize_ticker(symbol) or _ib_ticker_from_description(description)
        date_str = _ib_parse_date(rec.get("Date"))
        qty = _safe_float(rec.get("Quantity"))
        price = _safe_float(rec.get("Price"))
        gross = _safe_float(rec.get("Gross Amount"))
        net = _safe_float(rec.get("Net Amount"))
        fees = abs(_safe_float(rec.get("Commission")) or 0.0)

        if (
            ttype_key in _IB_BUY_TYPES
            or ttype_key in _IB_SELL_TYPES
            or ttype_key in _IB_DIRECTIONAL_TYPES
        ):
            usd_price = _ib_usd_price(qty, price, gross)
            notes = "Assignment" if ttype_key == "assignment" else (
                "Exercise" if ttype_key == "exercise" else ""
            )
            if ttype_key in _IB_BUY_TYPES:
                explicit = "BUY"
            elif ttype_key in _IB_SELL_TYPES:
                explicit = "SELL"
            else:
                description_key = description.lower()
                if description_key.startswith(("sell ", "sold ")):
                    explicit = "SELL"
                elif description_key.startswith(("buy ", "bought ")):
                    explicit = "BUY"
                else:
                    explicit = "BUY" if (qty or 0) > 0 else "SELL"
            filtered_count = _ib_append_trade(
                kept, filtered_count, ticker, date_str, qty, usd_price, fees, notes, explicit,
            )
            continue

        if ttype_key in _IB_DIVIDEND_TYPES:
            amount = gross if gross is not None else net
            notes = ttype or "Dividend"
            filtered_count = _ib_append_dividend(
                kept, filtered_count, ticker, date_str, amount, notes,
            )
            continue

        amount = net if net is not None else gross
        activity_row = _account_activity_row(
            ttype,
            date_str,
            amount=amount,
            base_amount=amount,
            currency=base_currency,
            ticker=ticker,
            quantity=qty,
            price_per_share=price,
            fees=fees,
            description=description,
        )
        if activity_row is not None:
            account_activity.append(activity_row)
        else:
            filtered_count += 1
    return kept, account_activity, filtered_count


def _ib_parse_statement_activity(rows):
    """Read trades, dividends, and account cash activity from a statement."""
    kept = []
    account_activity = []
    filtered_count = 0
    fx_rates = _ib_fx_rates(rows)
    for rec in _ib_section_records(rows, "Trades"):
        if str(rec.get("DataDiscriminator") or "").strip().lower() not in {"", "order", "trade"}:
            continue
        if _ib_is_option_asset(rec.get("Asset Category")):
            filtered_count += 1
            continue
        if rec.get("Asset Category") and not _ib_is_stock_asset(rec.get("Asset Category")):
            filtered_count += 1
            continue
        ticker = _ib_normalize_ticker(rec.get("Symbol"))
        date_str = _ib_parse_date(rec.get("Date/Time") or rec.get("Date"))
        qty = _safe_float(rec.get("Quantity"))
        currency = str(rec.get("Currency") or "USD").strip().upper() or "USD"
        fx = fx_rates.get(currency)
        if fx is None:
            filtered_count += 1
            continue
        proceeds = _safe_float(rec.get("Proceeds"))
        local_price = _ib_usd_price(qty, _safe_float(rec.get("T. Price")), proceeds)
        price = local_price * fx if local_price is not None else None
        fees = abs(_safe_float(rec.get("Comm/Fee")) or 0.0) * fx
        filtered_count = _ib_append_trade(
            kept, filtered_count, ticker, date_str, qty, price, fees, "",
        )

    for section, default_note in (
        ("Dividends", "Dividend"),
        ("Payment in Lieu of Dividends", "Payment in Lieu"),
    ):
        for rec in _ib_section_records(rows, section):
            description = str(rec.get("Description") or "").strip()
            ticker = _ib_normalize_ticker(rec.get("Symbol")) or _ib_ticker_from_description(description)
            date_str = _ib_parse_date(rec.get("Date"))
            amount = _safe_float(rec.get("Amount"))
            note = default_note
            if "payment in lieu" in description.lower():
                note = "Payment in Lieu"
            filtered_count = _ib_append_dividend(
                kept, filtered_count, ticker, date_str, amount, note,
            )

    for section in _IB_ACCOUNT_ACTIVITY_SECTIONS:
        for rec in _ib_section_records(rows, section):
            # IB writes its "Total" / "Total in USD" roll-ups as Data rows.
            lead = str(rec.get("Subtitle") or rec.get("Currency") or "").strip().lower()
            if lead.startswith("total"):
                continue
            description = str(rec.get("Description") or "").strip()
            date_str = _ib_parse_date(
                rec.get("Date") or rec.get("Date/Time") or rec.get("Settle Date")
            )
            amount = _safe_float(
                rec.get("Amount")
                or rec.get("Net Amount")
                or rec.get("Value")
            )
            currency = str(rec.get("Currency") or "USD").strip().upper() or "USD"
            fx = fx_rates.get(currency)
            base_amount = amount * fx if amount is not None and fx is not None else None
            description_ticker = _ib_ticker_from_description(description)
            ticker = _ib_normalize_ticker(rec.get("Symbol")) or description_ticker
            # The section is the action. Every "Deposits & Withdrawals" row is
            # an external flow whatever its description says ("Disbursement
            # Initiated by ...", "Electronic Fund Transfer"); the sign of the
            # amount says which way.
            activity_row = _account_activity_row(
                section,
                date_str,
                amount=amount,
                base_amount=base_amount,
                currency=currency,
                ticker=ticker,
                description=description,
            )
            if activity_row is not None:
                account_activity.append(activity_row)
            else:
                filtered_count += 1
    return kept, account_activity, filtered_count


def parse_interactive_brokers_transactions(file_path, filename):
    """Parse Interactive Brokers Transaction History, or an Activity Statement.

    The dedicated Transaction History CSV is preferred. An Activity Statement
    is accepted too: Trades become BUY/SELL and Dividends / payment-in-lieu
    become DIVIDEND. Interest, fees, withholding, and cash movements are kept
    in the optional account-activity ledger; unsupported option rows remain
    excluded from the equity ledger.
    """
    rows = _read_table_rows(file_path, filename)
    if not rows:
        raise ValueError("The file is empty.")

    if _ib_has_section(rows, "Transaction History"):
        kept, account_activity, filtered_count = _ib_parse_transaction_history(rows)
    elif (
        _ib_has_section(rows, "Trades")
        or _ib_has_section(rows, "Dividends")
        or any(_ib_has_section(rows, section) for section in _IB_ACCOUNT_ACTIVITY_SECTIONS)
    ):
        kept, account_activity, filtered_count = _ib_parse_statement_activity(rows)
    else:
        raise ValueError(
            "Could not find a Transaction History, Trades, Dividends, or account activity section. "
            "In Interactive Brokers, export Transaction History CSV, or import an "
            "Activity Statement CSV with 'Interactive Brokers (Transactions)'."
        )

    drip_count = _detect_drip(kept)
    account_name, _, account_number = _ib_account_fields(rows)
    if not account_name:
        for rec in _ib_section_records(rows, "Transaction History"):
            acct = str(rec.get("Account") or "").strip()
            if acct and acct not in {"-", "--"}:
                account_name = acct
                account_number = acct
                break
    if not account_name:
        title = str(_ib_kv_section(rows, "Statement").get("Title") or "")
        if title:
            account_name = title
    buys = sum(1 for t in kept if t["type"] == "BUY")
    sells = sum(1 for t in kept if t["type"] == "SELL")
    divs = sum(1 for t in kept if t["type"] == "DIVIDEND")
    result = {
        "account_name": account_name,
        "account_number": account_number,
        "transactions": kept,
        "account_activity": account_activity,
        "summary": {
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "account_activity": len(account_activity),
            "filtered": filtered_count,
            "drip_detected": drip_count,
            "splits_applied": 0,
        },
        "source_format": "interactive_brokers_transactions",
    }
    coverage_start, coverage_end = _ib_statement_period(rows)
    if coverage_start and coverage_end:
        result["distribution_coverage"] = {
            "start_date": coverage_start,
            "end_date": coverage_end,
        }
    return result


# ── RBC Direct Investing ──────────────────────────────────────────────────────
#
# RBC exports a CAD account: Toronto listings in CAD, and US listings with their
# prices converted to CAD. The app keeps every amount in USD and prices through
# Yahoo, where a bare Toronto symbol can be a different US security (PEY is an
# Invesco ETF there, not Peyto). So the parsers keep RBC's symbol as each row's
# `_investment_key` and leave `ticker` blank; the import step fills in the US
# listing per symbol (see app.py `_suggest_rbc_us_listings`) and converts
# amounts to USD. Holdings convert here, at the export's own exchange rate.

_RBC_HOLDINGS_ALIASES = {
    "Product": [],
    "Symbol": [],
    "Name": [],
    "Quantity": [],
    "Last Price": [],
    "Currency": [],
    "Total Book Cost": [],
    "Total Market Value": [],
    "Unrealized Gain/Loss $": ["Unrealized Gain/Loss"],
}
_RBC_HOLDINGS_REQUIRED = {
    "Product", "Symbol", "Name", "Quantity", "Last Price", "Currency", "Total Book Cost",
    "Total Market Value",
}
_RBC_ACTIVITY_ALIASES = {
    "Date": [],
    "Activity": [],
    "Symbol": [],
    "Symbol Description": [],
    "Quantity": [],
    "Price": [],
    "Value": [],
    "Currency": [],
    "Description": [],
    "Account": [],
}
_RBC_ACTIVITY_REQUIRED = {
    "Date", "Activity", "Symbol", "Quantity", "Price", "Value", "Currency", "Description",
}
# The Holdings export's currency block and combined totals, above the holdings.
_RBC_CURRENCY_ALIASES = {"Currency": [], "Cash": [], "Total": [], "Exchange Rate to CAD": []}
_RBC_COMBINED_TOTAL_ALIASES = {"Combined Total in CAD": [], "Combined Total in USD": []}
# RBC's tables sit under a summary block, further down than most exports'.
_RBC_HEADER_SCAN = 80
_RBC_REINVEST_PRICE_RE = re.compile(r"REINV@\s*(?:C\$|US\$|\$)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)
_RBC_EXCHANGE_RATE_RE = re.compile(r"EXCHANGE RATE\s+([0-9]+(?:\.[0-9]+)?)", re.I)
_RBC_EXPORT_DATE_RE = re.compile(r"as of\s+([A-Za-z]{3,9}\.? \d{1,2},? \d{4})", re.I)
# Tax RBC takes out of a dividend (US withholding on a non-registered account).
_RBC_WITHHOLDING_RE = re.compile(r"\bTAX\b|WITHHOLD|WITHHELD|\bW/H\b|\bNR TAX\b")
# Holdings RBC cannot be priced as shares: contracts, bonds and GICs.
_RBC_SKIPPED_PRODUCTS = ("option", "fixed income", "bond", "gic", "strip", "debenture")


def _rbc_find_header(rows, aliases, required=None):
    return _find_header_row(rows, aliases, required or set(aliases), max_scan=_RBC_HEADER_SCAN)


def _rbc_table(rows, header_idx, header):
    """Records of the table under `header_idx`, ending at its first blank row.

    An RBC export stacks several tables in one file; the shared readers skip
    blank rows and would run on into the next table.
    """
    records = []
    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            break
        records.append(_row_record(header, row))
    return records


def _rbc_export_date(rows):
    for row in rows[:5]:
        for cell in row:
            match = _RBC_EXPORT_DATE_RE.search(str(cell or ""))
            if match:
                return _parse_date_str(match.group(1).replace(".", ""))
    return None


def _rbc_account_from_filename(filename):
    match = re.search(r"(\d{6,})", str(filename or ""))
    return match.group(1) if match else ""


def _rbc_symbol(value):
    symbol = str(value or "").strip().upper()
    return symbol if symbol and TICKER_RE.match(symbol) else None


def _rbc_usd_per_unit(rows):
    """USD per unit of each currency in a Holdings export.

    The currency block names each currency's rate to CAD; failing a USD row
    there, the summary's combined totals (stated in both CAD and USD) give it.
    """
    to_cad = {}
    idx, header = _rbc_find_header(rows, _RBC_CURRENCY_ALIASES)
    if idx is not None:
        for rec in _rbc_table(rows, idx, header):
            currency = str(rec.get("Currency") or "").strip().upper()
            rate = _safe_float(rec.get("Exchange Rate to CAD"))
            if re.fullmatch(r"[A-Z]{3}", currency) and rate:
                to_cad[currency] = rate
    if "USD" in to_cad and "CAD" in to_cad:
        usd_per_cad = to_cad["CAD"] / to_cad["USD"]
    else:
        usd_per_cad = None
        idx, header = _rbc_find_header(rows, _RBC_COMBINED_TOTAL_ALIASES)
        if idx is not None and idx + 1 < len(rows):
            values = _row_record(header, rows[idx + 1])
            cad = _safe_float(values.get("Combined Total in CAD"))
            usd = _safe_float(values.get("Combined Total in USD"))
            if cad and usd:
                usd_per_cad = usd / cad
    if not usd_per_cad:
        return None
    rates = {"USD": 1.0, "CAD": usd_per_cad}
    for currency, rate in to_cad.items():
        rates.setdefault(currency, rate * usd_per_cad)
    return rates


def _rbc_cash_usd(rows, rates):
    idx, header = _rbc_find_header(rows, _RBC_CURRENCY_ALIASES)
    if idx is None:
        return 0.0
    total = 0.0
    for rec in _rbc_table(rows, idx, header):
        currency = str(rec.get("Currency") or "").strip().upper()
        cash = _safe_float(rec.get("Cash")) or 0.0
        if currency in rates:
            total += cash * rates[currency]
    return round(total, 2)


def _rbc_investment_list(rows_by_key, names, currencies, native_prices=None):
    return [
        {
            "key": key,
            "investment": f"{key} — {names[key]}" if names.get(key) else key,
            "name": names.get(key) or "",
            "currency": currencies.get(key) or "CAD",
            "native_price": (native_prices or {}).get(key),
            "suggested_ticker": None,
            "rows": rows_by_key[key],
        }
        for key in rows_by_key
    ]


def parse_rbc_holdings(file_path, filename):
    """Parse an RBC Direct Investing Holdings export as current positions, in USD."""
    rows = _read_table_rows(file_path, filename)
    if not rows:
        raise ValueError("The file is empty.")
    header_idx, header = _rbc_find_header(rows, _RBC_HOLDINGS_ALIASES, _RBC_HOLDINGS_REQUIRED)
    if header_idx is None:
        if _rbc_find_header(rows, _RBC_ACTIVITY_ALIASES, _RBC_ACTIVITY_REQUIRED)[0] is not None:
            raise ValueError(
                "This is an RBC Direct Investing Activity export. "
                "Import it with 'RBC Direct Investing (Activity)'."
            )
        raise ValueError(
            "Could not find RBC's holdings table (Product, Symbol, Name, Quantity, Last Price, "
            "Currency, Total Book Cost, Total Market Value). In RBC Direct Investing, open "
            "Holdings and choose Export."
        )
    rates = _rbc_usd_per_unit(rows)
    if not rates:
        raise ValueError(
            "Could not find the exchange rate in this RBC export (the Combined Total in CAD and "
            "USD at the top of the file). Export Holdings again without editing the file."
        )

    positions, names, currencies, native_prices, counts = [], {}, {}, {}, {}
    filtered = 0
    for rec in _rbc_table(rows, header_idx, header):
        product = str(rec.get("Product") or "").strip().lower()
        symbol = _rbc_symbol(rec.get("Symbol"))
        qty = _safe_float(rec.get("Quantity"))
        currency = str(rec.get("Currency") or "CAD").strip().upper() or "CAD"
        if (not symbol or not qty or qty <= 0 or currency not in rates
                or any(word in product for word in _RBC_SKIPPED_PRODUCTS)):
            filtered += 1
            continue
        fx = rates[currency]
        last_price = _safe_float(rec.get("Last Price")) or 0.0
        book = _safe_float(rec.get("Total Book Cost")) or 0.0
        value = _safe_float(rec.get("Total Market Value")) or qty * last_price
        gain = _safe_float(rec.get("Unrealized Gain/Loss $"))
        gain = (value - book) if gain is None else gain
        name = str(rec.get("Name") or "").strip()
        positions.append({
            "ticker": None,
            "description": name,
            "quantity": qty,
            "cost_per_share": round(book * fx / qty, 4) if qty else 0,
            "current_price": round(last_price * fx, 4),
            "purchase_value": round(book * fx, 2),
            "current_value": round(value * fx, 2),
            "gain_or_loss": round(gain * fx, 2),
            "dividend_yield": None,
            "reinvest_dividends": None,
            "asset_type": str(rec.get("Product") or "").strip(),
            "_investment_key": symbol,
        })
        names[symbol] = name
        currencies[symbol] = currency
        native_prices[symbol] = last_price
        counts[symbol] = counts.get(symbol, 0) + 1

    cash = _rbc_cash_usd(rows, rates)
    account_number = _rbc_account_from_filename(filename)
    return {
        "positions": positions,
        "account_name": "RBC Direct Investing",
        "account_number": account_number,
        "summary": {
            "holdings": len(positions),
            "filtered": filtered,
            "options": 0,
            "options_value": 0.0,
            "cash": cash,
            "account_value": round(sum(p["current_value"] for p in positions) + cash, 2),
        },
        "as_of": _rbc_export_date(rows),
        "format_type": "positions",
        "source_format": "rbc",
        "source_variant": "rbc",
        "usd_per_cad": round(rates["CAD"], 6),
        "currency_note": (
            f"CAD amounts were converted to USD at this export's rate "
            f"(1 CAD = {rates['CAD']:.4f} USD)."
        ),
        "investments": _rbc_investment_list(counts, names, currencies, native_prices),
    }


def _rbc_txn(kind, key, date_str, currency, *, shares=None, price=None, fees=0.0,
             dividend_amount=None, notes=""):
    return {
        "type": kind,
        "ticker": None,
        "date": date_str,
        "shares": shares,
        "price_per_share": price,
        "fees": round(fees or 0.0, 4),
        "dividend_amount": dividend_amount,
        "notes": notes,
        "_investment_key": key,
        "_currency": currency,
    }


def _rbc_cancel_reversals(kept, reversals):
    """Drop each DRIP reinvestment RBC reversed, or record the reversal as a sale.

    RBC corrects a DRIP price by reversing the original reinvestment (negative
    quantity, "INCORRECT DRIP PRICE") and booking it again. The reversal is
    matched to the reinvestment with the same symbol, shares and amount within
    a week, and to the one at the reversed price when RBC's correction differs
    from the original by a cent. One whose original falls outside the export
    still took shares out.
    """
    cancelled = 0
    for rev in reversals:
        rev_date = _parse_date(rev["date"])
        match, best = None, None
        for txn in kept:
            if not (txn.get("_drip") and txn["_investment_key"] == rev["key"]
                    and abs(txn["shares"] - rev["shares"]) < 1e-6
                    and abs(txn["_cost"] - rev["amount"]) < 0.015):
                continue
            txn_date = _parse_date(txn["date"])
            if not (rev_date and txn_date and abs((txn_date - rev_date).days) <= 7):
                continue
            rank = (
                0 if rev.get("price") and abs((txn["price_per_share"] or 0) - rev["price"]) < 1e-6 else 1,
                abs(txn["_cost"] - rev["amount"]),
                abs((txn_date - rev_date).days),
            )
            if best is None or rank < best:
                match, best = txn, rank
        if match is not None:
            kept.remove(match)
            cancelled += 1
        else:
            kept.append(_rbc_txn("SELL", rev["key"], rev["date"], rev["currency"],
                                 shares=rev["shares"], price=rev["amount"] / rev["shares"],
                                 notes="[DRIP] Reinvestment reversed"))
    return cancelled


def parse_rbc_activity(file_path, filename):
    """Parse an RBC Direct Investing Account Activity export.

    Buys and sells become trades. RBC books each dividend as a cash row (DIV)
    and, under DRIP, a reinvestment row (REI) buying whole shares; the leftover
    cash stays in the account. Amounts stay in the row's currency, flagged in
    `_currency`, for the import step to convert to USD on each row's date. A
    trade in a US listing carries RBC's exchange rate in its description and
    its price in USD, so it is converted here.
    """
    rows = _read_table_rows(file_path, filename)
    if not rows:
        raise ValueError("The file is empty.")
    header_idx, header = _rbc_find_header(rows, _RBC_ACTIVITY_ALIASES, _RBC_ACTIVITY_REQUIRED)
    if header_idx is None:
        if _rbc_find_header(rows, _RBC_HOLDINGS_ALIASES, _RBC_HOLDINGS_REQUIRED)[0] is not None:
            raise ValueError(
                "This is an RBC Direct Investing Holdings export. "
                "Import it with 'RBC Direct Investing (Holdings)'."
            )
        raise ValueError(
            "Could not find RBC's activity table (Date, Activity, Symbol, Quantity, Price, Value, "
            "Currency, Description). In RBC Direct Investing, open Account Activity and choose Export."
        )

    kept, account_activity, reversals = [], [], []
    names, currencies, counts = {}, {}, {}
    filtered = 0
    account_number = ""

    def note_symbol(key, name, currency):
        names.setdefault(key, name)
        currencies.setdefault(key, currency)

    for rec in _rbc_table(rows, header_idx, header):
        date_str = _parse_date_str(rec.get("Date"))
        activity = str(rec.get("Activity") or "").strip()
        kind = activity.lower()
        key = _rbc_symbol(rec.get("Symbol"))
        name = str(rec.get("Symbol Description") or "").strip()
        qty = _safe_float(rec.get("Quantity"))
        price = _safe_float(rec.get("Price"))
        value = _safe_float(rec.get("Value"))
        currency = str(rec.get("Currency") or "CAD").strip().upper() or "CAD"
        description = str(rec.get("Description") or "").strip()
        upper_desc = description.upper()
        account_number = account_number or str(rec.get("Account") or "").strip()
        if not date_str:
            filtered += 1
            continue

        if kind in {"buy", "sell"} and key and qty:
            shares = abs(qty)
            gross = shares * (price or 0.0)
            rate = _RBC_EXCHANGE_RATE_RE.search(upper_desc)
            if rate and value is not None and float(rate.group(1)) > 0:
                # A US listing bought or sold from the CAD account: RBC states
                # the price in USD and the cash in CAD at this rate.
                net = abs(value) / float(rate.group(1))
                row_currency = "USD"
            else:
                net = abs(value) if value is not None else gross
                row_currency = currency
            fees = (net - gross) if kind == "buy" else (gross - net)
            if not price and shares:
                price = net / shares
            note_symbol(key, name, row_currency)
            kept.append(_rbc_txn("BUY" if kind == "buy" else "SELL", key, date_str, row_currency,
                                 shares=shares, price=price, fees=max(0.0, fees)))
            continue

        if kind.startswith("dividend") and key:
            note_symbol(key, name, currency)
            if upper_desc.startswith("REI") and qty:
                shares = abs(qty)
                reinvest = _RBC_REINVEST_PRICE_RE.search(upper_desc)
                cost = abs(value) if value is not None else 0.0
                unit = _safe_float(reinvest.group(1)) if reinvest else None
                unit = unit or (cost / shares if shares else None)
                if qty < 0:
                    reversals.append({"key": key, "date": date_str, "shares": shares,
                                      "amount": cost, "price": unit, "currency": currency})
                    continue
                txn = _rbc_txn("BUY", key, date_str, currency, shares=shares, price=unit,
                               notes="[DRIP] Reinvestment")
                txn["_drip"], txn["_cost"] = True, cost
                kept.append(txn)
                continue
            withheld = bool(value and value < 0 and _RBC_WITHHOLDING_RE.search(upper_desc))
            if value and not qty and not withheld:
                # A negative cash dividend is RBC reversing one; booked as a
                # negative payment it comes back out of dividend history.
                if value > 0:
                    label = "Dividend" if upper_desc.startswith("DIV") else (description.split(" - ")[0] or "Dividend")
                else:
                    label = "Dividend reversal"
                kept.append(_rbc_txn("DIVIDEND", key, date_str, currency,
                                     dividend_amount=value, notes=label))
                continue
            if withheld:
                activity = "Withholding Tax"

        # The symbol classifies the row as a security's (an in-kind transfer
        # is a valued external flow, not a cash row to review); the import
        # step then swaps it for the US listing the user picks.
        row = _account_activity_row(
            activity or "Other", date_str, amount=value, currency=currency, ticker=key,
            quantity=qty, price_per_share=price, description=description or name,
        )
        if row is None:
            filtered += 1
            continue
        if key:
            note_symbol(key, name, currency)
            row["_investment_key"] = key
        row["_currency"] = currency
        account_activity.append(row)

    cancelled = _rbc_cancel_reversals(kept, reversals)
    for txn in kept:
        txn.pop("_drip", None)
        txn.pop("_cost", None)
        counts[txn["_investment_key"]] = counts.get(txn["_investment_key"], 0) + 1
    for row in account_activity:
        if row.get("_investment_key"):
            counts[row["_investment_key"]] = counts.get(row["_investment_key"], 0) + 1
    kept.sort(key=lambda t: (t["date"], 0 if t["type"] == "DIVIDEND" else 1))

    return {
        "account_name": "RBC Direct Investing",
        "account_number": account_number or _rbc_account_from_filename(filename),
        "transactions": kept,
        "account_activity": account_activity,
        "source_format": "rbc_transactions",
        "source_variant": "rbc",
        "investments": _rbc_investment_list(counts, names, currencies),
        "summary": {
            "buys": sum(1 for t in kept if t["type"] == "BUY"),
            "sells": sum(1 for t in kept if t["type"] == "SELL"),
            "dividends": sum(1 for t in kept if t["type"] == "DIVIDEND"),
            "account_activity": len(account_activity),
            "filtered": filtered,
            "drip_detected": sum(1 for t in kept if t["type"] == "BUY" and "[DRIP]" in (t["notes"] or "")),
            "drip_reversals_cancelled": cancelled,
            "splits_applied": 0,
        },
    }


# ── Wells Fargo (WellsTrade / Wells Fargo Advisors) ──────────────────────────
#
# Wells Fargo exports both files as Excel 97-2003 workbooks (.xls). Portfolio
# Positions stacks one table per asset class (Cash, Stocks, ETFs, Mutual Funds,
# Fixed Income, Options), each with its own header row, sub-group labels
# ("Preferred Stock", "Closed End") and a "Total ..." row. Account Activity is
# one flat table, newest first. Preferreds are written PSA.PRH; the app stores
# them as PSA-PRH, the spelling Interactive Brokers imports use.

_WELLS_FARGO_POSITION_ALIASES = {
    "Description": ["Security Description", "Name"],
    "Symbol": ["Ticker", "Symbol/CUSIP"],
    "CUSIP": ["Cusip"],
    "Shares": ["Quantity", "Qty", "Units", "Face Value", "Current Face Value"],
    "Last Price ($)": ["Last Price", "Price", "Current Price"],
    "Market Value": ["Value", "Current Value"],
    "Cost Basis": ["Cost Basis/Current Face Value", "Unit Cost", "Average Cost"],
    "Total Cost": ["Total Cost1", "Adjusted Total Cost"],
    "Original Cost": [],
    "Unrealized Gain/Loss ($)": ["Unrealized Gain/Loss ($)1", "Unrealized Gain/Loss", "Unrealized Gain/Loss $"],
}
_WELLS_FARGO_POSITION_REQUIRED = {"Symbol", "Shares"}

_WELLS_FARGO_ACTIVITY_ALIASES = {
    "Date": ["Trade Date", "Activity Date"],
    "Account": ["Account Name"],
    "Activity": ["Activity Type", "Transaction Type", "Type"],
    "Symbol": ["Ticker"],
    "CUSIP": ["Cusip"],
    "Description": ["Security Description"],
    "Quantity": ["Qty", "Shares"],
    "Price": ["Price 1", "Price1", "Unit Price"],
    "Amount": ["Amount 2", "Amount2", "Net Amount"],
}
_WELLS_FARGO_ACTIVITY_REQUIRED = {"Date", "Activity", "Symbol", "Amount"}

_WELLS_FARGO_HEADER_SCAN = 60
_WELLS_FARGO_ACCOUNT_RE = re.compile(r"\*\s*(\d{3,6})")
_WELLS_FARGO_AS_OF_RE = re.compile(r"\b(?:priced\s+as\s+of|as\s+of)\b.*?(\d{1,2}/\d{1,2}/\d{4})", re.I)
_WELLS_FARGO_TOTAL_RE = re.compile(r"^total\b", re.I)
_WELLS_FARGO_PREFERRED_RE = re.compile(r"^([A-Z]{1,6})\.PR([A-Z])$")
# Sections and products that are not shares the app can price.
_WELLS_FARGO_SKIPPED_SECTIONS = ("option",)
_WELLS_FARGO_DIVIDEND_ACTIVITIES = (
    "dividend", "capital gain", "cap gain", "interest", "return of capital",
)


def _wells_fargo_ticker(value):
    """Wells Fargo's symbol in the app's spelling (PSA.PRH -> PSA-PRH)."""
    text = re.sub(r"\s+", "", str(value or "").strip().upper())
    if not text or text in {"-", "--", "N/A"}:
        return ""
    preferred = _WELLS_FARGO_PREFERRED_RE.match(text)
    if preferred:
        return f"{preferred.group(1)}-PR{preferred.group(2)}"
    return text


def _wells_fargo_is_section_total(first, record):
    """True for a table's "Total ETFs" row.

    It is the only row that opens with "Total" and names no security. A
    holding's own description can start with the word (TOTALENERGIES SE),
    so a row with a symbol, CUSIP or share count is always a holding.
    """
    if not _WELLS_FARGO_TOTAL_RE.match(first):
        return False
    return not any(
        str(record.get(field) or "").strip() not in {"", "-", "--", "N/A"}
        for field in ("Symbol", "CUSIP", "Shares")
    )


def _wells_fargo_first_cell(row):
    return clean_security_description(_row_cell(row, 0)) if row else ""


def _wells_fargo_account_number(rows):
    """The masked account ending Wells Fargo prints above the tables."""
    for row in rows[:_WELLS_FARGO_HEADER_SCAN]:
        text = _wells_fargo_first_cell(row)
        lowered = text.lower()
        if "account number" in lowered or "account activity for" in lowered:
            match = _WELLS_FARGO_ACCOUNT_RE.search(text)
            if match:
                return match.group(1)
    return ""


def _wells_fargo_as_of(rows):
    for row in rows[:_WELLS_FARGO_HEADER_SCAN]:
        match = _WELLS_FARGO_AS_OF_RE.search(_wells_fargo_first_cell(row))
        if match:
            return _parse_date_str(match.group(1))
    return None


def _wells_fargo_is_activity(rows):
    return _find_header_row(
        rows, _WELLS_FARGO_ACTIVITY_ALIASES, _WELLS_FARGO_ACTIVITY_REQUIRED,
        max_scan=_WELLS_FARGO_HEADER_SCAN,
    )[0] is not None


def _wells_fargo_cash(rows):
    """Cash/Cash Alternatives total: the cash balance plus the bank sweep."""
    in_cash = False
    total = None
    running = 0.0
    seen = False
    for row in rows:
        first = _wells_fargo_first_cell(row)
        lowered = first.lower()
        if lowered.startswith("cash/cash alternatives"):
            in_cash = True
            continue
        if not in_cash:
            continue
        if not _row_has_values(row):
            if seen:
                break
            continue
        if lowered == "description":
            continue
        value = _safe_float(_row_cell(row, 1, None))
        if lowered.startswith("total cash"):
            total = value
            break
        if value is not None:
            running += value
            seen = True
    if total is not None:
        return round(total, 2), True
    return round(running, 2), seen


def parse_wells_fargo_positions(file_path, filename):
    """Parse a Wells Fargo Portfolio Positions export (.xls, .xlsx or .csv)."""
    rows = _read_table_rows(file_path, filename)
    if not rows:
        raise ValueError("The file is empty.")

    if _wells_fargo_is_activity(rows):
        raise ValueError(
            "This is a Wells Fargo Activity export. Import it with 'Wells Fargo (Activity)'."
        )

    positions = []
    filtered = 0
    options = 0
    intraday_estimated = []
    header = None
    section = ""
    found_header = False

    for row in rows:
        if not _row_has_values(row):
            continue
        candidate = _canonical_header([str(c or "").strip() for c in row], _WELLS_FARGO_POSITION_ALIASES)
        if _WELLS_FARGO_POSITION_REQUIRED.issubset(set(candidate)):
            header = candidate
            found_header = True
            continue
        first = _wells_fargo_first_cell(row)
        populated = [c for c in row if c is not None and str(c).strip() != ""]
        if header is None or len(populated) == 1:
            # A section title ("ETFs") or sub-group label ("Closed End").
            if first and len(populated) == 1:
                section = first
            continue
        record = _row_record(header, row)
        symbol = _wells_fargo_ticker(record.get("Symbol"))
        ticker, is_bond = _resolve_security(symbol, record.get("CUSIP"))
        quantity = _safe_float(record.get("Shares"))
        if _wells_fargo_is_section_total(first, record):
            header = None
            continue
        if any(word in section.lower() for word in _WELLS_FARGO_SKIPPED_SECTIONS):
            options += 1
            filtered += 1
            continue
        if not ticker or not (is_bond or TICKER_RE.match(ticker)) or not quantity or quantity <= 0:
            filtered += 1
            continue

        current_value = _safe_float(record.get("Market Value"))
        current_price = _safe_float(record.get("Last Price ($)"))
        # Total Cost carries wash-sale adjustments, as Wells Fargo's own
        # gain/loss does; Original Cost is the fallback.
        purchase_value = _safe_float(record.get("Total Cost"))
        if purchase_value is None:
            purchase_value = _safe_float(record.get("Original Cost"))
        unit_cost = _safe_float(record.get("Cost Basis"))
        gain_or_loss = _safe_float(record.get("Unrealized Gain/Loss ($)"))
        if current_value is None:
            current_value = quantity * (current_price or 0.0)
        if is_bond and current_value:
            # Bonds are quoted as % of par; store the per-unit value.
            current_price = current_value / quantity
        if purchase_value is None and unit_cost is not None:
            purchase_value = unit_cost * quantity
        elif purchase_value and unit_cost and not is_bond and current_price:
            # Shares bought today are in Shares and Market Value but not yet in
            # Total Cost or gain/loss. Cost them at today's price until the
            # next export (or the Activity import) has their real cost.
            uncovered = quantity - purchase_value / unit_cost
            if uncovered > max(0.001, quantity * 0.005):
                purchase_value += uncovered * current_price
                gain_or_loss = None
                intraday_estimated.append(ticker)
        purchase_value = purchase_value or 0.0
        cost_per_share = purchase_value / quantity if purchase_value else (unit_cost or 0.0)
        if gain_or_loss is None:
            gain_or_loss = current_value - purchase_value

        positions.append({
            "ticker": ticker,
            "description": clean_security_description(record.get("Description")),
            "quantity": quantity,
            "cost_per_share": round(cost_per_share, 4),
            "current_price": current_price or 0.0,
            "purchase_value": round(purchase_value, 2),
            "current_value": round(current_value, 2),
            "gain_or_loss": round(gain_or_loss, 2),
            "dividend_yield": None,
            "reinvest_dividends": None,
            "asset_type": section,
        })

    if not found_header:
        raise ValueError(
            "Could not find Wells Fargo's positions tables (Description, Symbol, Shares, Market Value). "
            "In WellsTrade, open Portfolio > Positions and choose Export."
        )

    positions = _merge_positions_by_ticker(positions)
    if not positions:
        raise ValueError("No holdings rows were found in the Wells Fargo positions file.")
    if all(p["purchase_value"] == 0 for p in positions):
        raise ValueError(
            "No cost basis data found - every position has a $0 cost. "
            "Wells Fargo leaves cost blank for securities traded today; export again tomorrow."
        )

    cash, cash_seen = _wells_fargo_cash(rows)
    summary = {
        "holdings": len(positions),
        "filtered": filtered,
        "options": options,
    }
    if cash_seen:
        summary["cash"] = cash
    summary["account_value"] = round(sum(p["current_value"] for p in positions) + cash, 2)
    if intraday_estimated:
        summary["intraday_cost_estimated"] = sorted(set(intraday_estimated))
    return {
        "positions": positions,
        "account_name": "Wells Fargo",
        "account_number": _wells_fargo_account_number(rows),
        "summary": summary,
        "as_of": _wells_fargo_as_of(rows),
        "format_type": "positions",
        "source_format": "wells_fargo",
    }


def _wells_fargo_txn(kind, ticker, date_str, *, shares=None, price=None, fees=0.0,
                     dividend_amount=None, notes=""):
    return {
        "type": kind,
        "ticker": ticker,
        "date": date_str,
        "shares": shares,
        "price_per_share": price,
        "fees": round(fees or 0.0, 4),
        "dividend_amount": dividend_amount,
        "notes": notes,
    }


def parse_wells_fargo_activity(file_path, filename):
    """Parse a Wells Fargo Account Activity export (.xls, .xlsx or .csv).

    Buy and Sell rows become trades, with the difference between the gross
    and the net Amount kept as fees. Dividend, capital gain and interest rows
    for a security become dividends; "Reinvest ..." rows become [DRIP] buys.
    ACH transfers, sweep interest, fees and other cash rows are kept as
    account activity.
    """
    rows = _read_table_rows(file_path, filename)
    header_idx, header = _find_header_row(
        rows, _WELLS_FARGO_ACTIVITY_ALIASES, _WELLS_FARGO_ACTIVITY_REQUIRED,
        max_scan=_WELLS_FARGO_HEADER_SCAN,
    )
    if header_idx is None:
        for row in rows[:_WELLS_FARGO_HEADER_SCAN * 2]:
            candidate = _canonical_header([str(c or "").strip() for c in row], _WELLS_FARGO_POSITION_ALIASES)
            if _WELLS_FARGO_POSITION_REQUIRED.issubset(set(candidate)):
                raise ValueError(
                    "This is a Wells Fargo Portfolio Positions export. "
                    "Import it with 'Wells Fargo (Positions)'."
                )
        raise ValueError(
            "Could not find Wells Fargo's activity table (Date, Activity, Symbol, Quantity, Price, Amount). "
            "In WellsTrade, open Activity, choose the time period, and choose Export."
        )

    kept = []
    account_activity = []
    filtered = 0
    account_number = ""

    for row in rows[header_idx + 1:]:
        if not _row_has_values(row):
            continue
        record = _row_record(header, row)
        date_str = _parse_date_str(record.get("Date"))
        if not date_str:
            # Footnotes under the table.
            continue
        activity = clean_security_description(record.get("Activity"))
        kind = activity.lower()
        description = clean_security_description(record.get("Description"))
        if not account_number:
            match = _WELLS_FARGO_ACCOUNT_RE.search(str(record.get("Account") or ""))
            account_number = match.group(1) if match else ""
        symbol = _wells_fargo_ticker(record.get("Symbol"))
        ticker, is_bond = _resolve_security(symbol, record.get("CUSIP"))
        valid_ticker = bool(ticker and (is_bond or TICKER_RE.match(ticker)))
        quantity = _safe_float(record.get("Quantity"))
        price = _safe_float(record.get("Price"))
        amount = _safe_float(record.get("Amount"))

        if kind in {"buy", "sell", "bought", "sold"} and valid_ticker and quantity:
            side = "BUY" if kind in {"buy", "bought"} else "SELL"
            shares = abs(quantity)
            net = abs(amount) if amount is not None else None
            if is_bond:
                price = _bond_unit_price(amount, quantity, 0.0, price, side)
            if not price and net and shares:
                price = net / shares
            if not price or price <= 0:
                filtered += 1
                continue
            gross = shares * price
            fees = 0.0
            if net is not None:
                fees = (net - gross) if side == "BUY" else (gross - net)
            kept.append(_wells_fargo_txn(side, ticker, date_str, shares=shares, price=price,
                                         fees=round(max(0.0, fees), 2), notes=activity))
            continue

        if kind.startswith("reinvest") and valid_ticker and quantity:
            shares = abs(quantity)
            cost = abs(amount) if amount is not None else 0.0
            unit = price or (cost / shares if shares else None)
            if not unit or unit <= 0:
                filtered += 1
                continue
            kept.append(_wells_fargo_txn("BUY", ticker, date_str, shares=shares, price=unit,
                                         notes=f"[DRIP] {activity}"))
            continue

        if (valid_ticker and amount and not quantity
                and any(word in kind for word in _WELLS_FARGO_DIVIDEND_ACTIVITIES)
                and not _ACTIVITY_TAX_RE.search(_activity_words(activity))):
            kept.append(_wells_fargo_txn("DIVIDEND", ticker, date_str,
                                         dividend_amount=round(amount, 2), notes=activity))
            continue

        activity_row = _account_activity_row(
            activity or "Other", date_str, amount=amount,
            ticker=ticker if valid_ticker else None,
            quantity=quantity, price_per_share=price, description=description,
        )
        if activity_row is None:
            filtered += 1
            continue
        account_activity.append(activity_row)

    # Oldest first, and a dividend ahead of the reinvestment it paid for.
    kept.sort(key=lambda t: (t["date"], 0 if t["type"] == "DIVIDEND" else 1))
    account_activity.sort(key=lambda r: r["date"])

    return {
        "account_name": "Wells Fargo",
        "account_number": account_number or _wells_fargo_account_number(rows),
        "transactions": kept,
        "account_activity": account_activity,
        "source_format": "wells_fargo_transactions",
        "summary": {
            "buys": sum(1 for t in kept if t["type"] == "BUY"),
            "sells": sum(1 for t in kept if t["type"] == "SELL"),
            "dividends": sum(1 for t in kept if t["type"] == "DIVIDEND"),
            "account_activity": len(account_activity),
            "filtered": filtered,
            "drip_detected": sum(1 for t in kept if t["type"] == "BUY" and "[DRIP]" in (t["notes"] or "")),
            "splits_applied": 0,
        },
    }


PARSERS = {
    "generic_transactions": parse_generic_transactions,
    "snowball": parse_snowball_csv,
    "snowball_holdings": parse_snowball_holdings_csv,
    "snowball_categories": parse_snowball_categories_csv,
    "schwab": parse_schwab_csv,
    "schwab_all_accounts": parse_schwab_all_accounts_csv,
    "schwab_transactions": parse_schwab_transactions_csv,
    "etrade": parse_etrade_csv,
    "etrade_transactions": parse_etrade_transactions_xlsx,
    "fidelity": parse_fidelity_positions_xlsx,
    "fidelity_all_accounts": parse_fidelity_all_accounts_positions,
    "fidelity_transactions": parse_fidelity_transactions_xlsx,
    "robinhood": parse_robinhood_positions_pdf,
    "robinhood_transactions": parse_robinhood_transactions_csv,
    "shear_group": parse_shear_group_positions,
    "shear_group_activity": parse_shear_group_activity,
    "shear_group_all_accounts": parse_shear_group_all_accounts_positions,
    "shear_group_all_accounts_activity": parse_shear_group_all_accounts_activity,
    "interactive_brokers": parse_interactive_brokers_positions,
    "interactive_brokers_transactions": parse_interactive_brokers_transactions,
    "rbc": parse_rbc_holdings,
    "rbc_transactions": parse_rbc_activity,
    "wells_fargo": parse_wells_fargo_positions,
    "wells_fargo_transactions": parse_wells_fargo_activity,
}

# Labels shown in the UI format dropdown
PARSER_LABELS = {
    "generic_transactions": "Generic Transactions",
    "snowball": "Snowball Analytics",
    "snowball_holdings": "Snowball Holdings (Migration)",
    "snowball_categories": "Snowball Categories",
    "schwab": "Charles Schwab (Positions)",
    "schwab_all_accounts": "Charles Schwab (All Accounts Positions)",
    "schwab_transactions": "Charles Schwab (Transactions)",
    "etrade": "E*Trade (Positions)",
    "etrade_transactions": "E*Trade (Transactions)",
    "fidelity": "Fidelity (Positions)",
    "fidelity_all_accounts": "Fidelity (All Accounts Positions)",
    "fidelity_transactions": "Fidelity (Transactions)",
    "robinhood": "Robinhood (Positions PDF)",
    "robinhood_transactions": "Robinhood (Transactions)",
    "shear_group": "Shear Group (Positions)",
    "shear_group_activity": "Shear Group (Activity)",
    "shear_group_all_accounts": "Shear Group (All Accounts Positions)",
    "shear_group_all_accounts_activity": "Shear Group (All Accounts Activity)",
    "interactive_brokers": "Interactive Brokers (Positions)",
    "interactive_brokers_transactions": "Interactive Brokers (Transactions)",
    "rbc": "RBC Direct Investing (Holdings)",
    "rbc_transactions": "RBC Direct Investing (Activity)",
    "wells_fargo": "Wells Fargo (Positions)",
    "wells_fargo_transactions": "Wells Fargo (Activity)",
}
