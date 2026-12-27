"""Transaction History Import

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import math
import os
import pandas as pd
import re

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Transaction History Import ────────────────────────────────────────────────

def _combined_export_profile_id(profile_name, fallback_profile_id, conn):
    name = str(profile_name or "").strip()
    if not name:
        return fallback_profile_id
    row = conn.execute("SELECT id FROM profiles WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"] if isinstance(row, dict) else row[0]
    cur = conn.execute("INSERT INTO profiles (name) VALUES (?)", (name,))
    conn.commit()
    return cur.lastrowid


def _combined_export_clean_float(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "-"}:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace("$", "").replace(",", "")
    if text.endswith("%"):
        text = text[:-1]
    try:
        parsed = float(text)
        return -parsed if negative else parsed
    except ValueError:
        return None


def _combined_export_clean_text(value):
    """Return spreadsheet text without leaking pandas NaN sentinels.

    ``str(float('nan'))`` becomes the literal string ``"nan"``.  That used to
    make blank Notes cells in a Holdings + Transactions workbook appear as a
    real note after import, and could also turn a blank profile/ticker cell into
    misleading text while parsing.
    """
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    return str(value).strip()


def _combined_export_clean_date(value):
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    try:
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.notna(parsed):
            return parsed.strftime("%Y-%m-%d")
    except Exception:
        pass
    # Never pass an unparseable date through to the transaction table.  Older
    # exports could preserve a typo such as ``20226-04-10`` here; because dates
    # are stored as text, that malformed value could then sort ahead of every
    # valid 2025/2026 lot and break aggregate performance charts.
    return ""


def _combined_export_has_columns(df, required):
    cols = {str(c).strip().lower() for c in df.columns}
    return all(c.lower() in cols for c in required)


def _parse_export_account_activity(path, activity_sheet, coverage_sheet):
    """Read the workbook's Account Activity and Activity Coverage sheets."""
    activity = []
    coverage = []
    if activity_sheet:
        df = pd.read_excel(path, sheet_name=activity_sheet, engine="openpyxl")
        if not df.empty and _combined_export_has_columns(df, ["Date", "Activity Type"]):
            colmap = {str(c).strip().lower(): c for c in df.columns}

            def cell(row, name):
                column = colmap.get(name)
                return row.get(column) if column is not None else None

            for _, row in df.iterrows():
                day = _combined_export_clean_date(cell(row, "date"))
                activity_type = _combined_export_clean_text(cell(row, "activity type")).upper()
                if not day or not activity_type:
                    continue
                activity.append({
                    "profile": _combined_export_clean_text(cell(row, "profile")),
                    "date": day,
                    "activity_type": activity_type,
                    "direction": _combined_export_clean_text(cell(row, "direction")).upper() or "UNKNOWN",
                    "performance_treatment": (
                        _combined_export_clean_text(cell(row, "treatment")).upper() or "REVIEW"
                    ),
                    "amount": _combined_export_clean_float(cell(row, "amount")),
                    "base_amount": _combined_export_clean_float(cell(row, "base amount")),
                    "currency": _combined_export_clean_text(cell(row, "currency")).upper() or "USD",
                    "ticker": _combined_export_clean_text(cell(row, "ticker")).upper() or None,
                    "quantity": _combined_export_clean_float(cell(row, "quantity")),
                    "price_per_share": _combined_export_clean_float(cell(row, "price")),
                    "fees": _combined_export_clean_float(cell(row, "fees")) or 0.0,
                    "raw_type": _combined_export_clean_text(cell(row, "broker action")),
                    "description": _combined_export_clean_text(cell(row, "description")),
                    "source": _combined_export_clean_text(cell(row, "source")) or "portfolio_export",
                })
    if coverage_sheet:
        df = pd.read_excel(path, sheet_name=coverage_sheet, engine="openpyxl")
        if not df.empty and _combined_export_has_columns(df, ["Start Date", "End Date"]):
            colmap = {str(c).strip().lower(): c for c in df.columns}
            for _, row in df.iterrows():
                start = _combined_export_clean_date(row.get(colmap["start date"]))
                end = _combined_export_clean_date(row.get(colmap["end date"]))
                if not start or not end:
                    continue
                coverage.append({
                    "profile": _combined_export_clean_text(
                        row.get(colmap["profile"]) if "profile" in colmap else None
                    ),
                    "start_date": start,
                    "end_date": end,
                    "source": _combined_export_clean_text(
                        row.get(colmap["source"]) if "source" in colmap else None
                    ) or "portfolio_export",
                })
    return activity, coverage

_PORTFOLIO_EXPORT_SCOPES = ("both", "positions", "transactions")


def _portfolio_export_scope(value):
    """Normalize the half of an app-export workbook the caller asked to import."""
    scope = str(value or "both").strip().lower()
    return scope if scope in _PORTFOLIO_EXPORT_SCOPES else "both"


def _ledger_has_trade(conn, ticker, profile_id, txn_type, txn_date, shares, price):
    """Whether the account already holds this fill, matched as the import dedupes."""
    row = conn.execute(
        "SELECT 1 FROM transactions WHERE ticker = ? AND profile_id = ? "
        "AND transaction_type = ? AND transaction_date = ? "
        "AND ABS(shares - ?) < 0.0001 AND ABS(COALESCE(price_per_share, 0) - ?) < ? LIMIT 1",
        (ticker, profile_id, txn_type, txn_date, shares, price, _app._txn_price_match_tolerance(shares)),
    ).fetchone()
    return row is not None


def _import_split_warnings(parsed, profile_id):
    """Pre-split warnings for the BUY/SELL rows an import preview will add.

    Each row is checked against Yahoo's split-adjusted range for its month,
    or failing that the same ticker's later rows in the file and this
    account's ledger. ``index`` points into ``parsed["transactions"]`` so
    the import can restate the rows the user chooses. Never raises; a ticker
    whose split history cannot be read gets no warning.
    """
    from collections import defaultdict

    trades_by_ticker = defaultdict(list)
    for index, txn in enumerate(parsed.get("transactions") or []):
        if txn.get("type") in ("BUY", "SELL") and txn.get("ticker"):
            trades_by_ticker[txn["ticker"]].append((index, txn))
    warnings = []
    if not trades_by_ticker:
        return warnings
    conn = _app.get_connection()
    try:
        for ticker, trades in sorted(trades_by_ticker.items()):
            try:
                if not any(_app._split_check_possible(txn.get("date")) for _index, txn in trades):
                    continue
                history = _app._yahoo_split_history(ticker)
                if not history or not history["splits"]:
                    continue
                file_rows = [
                    {"date": txn.get("date"), "price_per_share": txn.get("price_per_share"), "index": index}
                    for index, txn in trades
                ]
                ledger_rows = _app._ledger_trade_prices(conn, ticker, profile_id)
                reference_price = _app._holding_reference_price(conn, ticker, profile_id)
                for index, txn in trades:
                    others = ledger_rows + [row for row in file_rows if row["index"] != index]
                    warning = _app.split_check.pre_split_warning(
                        ticker, txn["type"], txn.get("date"), txn.get("shares"),
                        txn.get("price_per_share"), history["splits"], others,
                        current_price=reference_price,
                        monthly_ranges=history.get("monthly_ranges"),
                    )
                    if not warning:
                        continue
                    warning["index"] = index
                    # A re-import of a row already saved as entered would add
                    # a second copy if converted; that row is fixed by editing
                    # it. One already saved in post-split shares is matched,
                    # and skipped as a duplicate, once this row is converted.
                    warning["already_in_ledger"] = _ledger_has_trade(
                        conn, ticker, profile_id, txn["type"], txn.get("date"),
                        warning["shares"], warning["price_per_share"],
                    )
                    warning["post_split_in_ledger"] = _ledger_has_trade(
                        conn, ticker, profile_id, txn["type"], txn.get("date"),
                        warning["suggested_shares"], warning["suggested_price_per_share"],
                    )
                    warnings.append(warning)
            except Exception:
                continue
    finally:
        conn.close()
    return warnings


@_route("/api/import/transactions/preview", methods=["POST"])
def api_import_transactions_preview():
    """Parse a transaction history CSV and return a preview (no DB writes)."""
    profile_id = _app.get_profile_id()
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    fmt = request.form.get("format", "snowball")
    if fmt not in _app.TXN_PARSERS:
        return jsonify({"error": f"Unknown format: {fmt}"}), 400
    conn = _app.get_connection()
    profile_broker_source = ""
    try:
        profile_broker_source = _app._profile_broker_source(profile_id, conn)
        blocked_msg = None
        if fmt == "portfolio_export" and _app._request_aggregate_id() is not None:
            blocked_msg = "Portfolio export imports cannot be run from an Aggregate view. Select a specific portfolio first."
        elif fmt in _app._MULTI_ACCOUNT_IMPORT_FORMATS:
            # Every account block names its own portfolio, so the portfolio the
            # user happens to be viewing is not the import target.
            blocked_msg = None
        elif fmt != "portfolio_export":
            blocked_msg = _app._broker_import_target_error(profile_id, fmt, conn)
    finally:
        conn.close()
    if blocked_msg:
        return jsonify({"error": blocked_msg}), 400

    import uuid
    import broker_accounts
    path = _app._upload_path("txn_", f.filename)
    f.save(path)
    file_account = broker_accounts.account_from_file(fmt, f.filename, path)
    try:
        result = _app.TXN_PARSERS[fmt](path, f.filename)
        result = _app._filter_shear_group_result_for_profile(result, profile_id)
        result = _app._filter_fidelity_activity_for_profile(result, profile_id)
        result = _app._convert_rbc_amounts_to_usd(result)
        result = _app._apply_investment_tickers(result, request.form.get("investment_tickers"))
        result = _app.normalize_parsed_tickers(result)
        if result.get("format_type") in {"positions_multi", "transactions_multi"}:
            return jsonify(_app._annotate_multi_account_import(result))
        if result.get("format_type") == "categories":
            result["target_profile_name"] = _app._get_profile_name(profile_id)
        elif result.get("format_type") == "combined_export":
            scope = _app._requested_portfolio_export_scope()
            result["target_profile_name"] = _app._get_profile_name(profile_id)
            result["export_scope"] = scope
            result["preserve_positions"] = True
            if scope == "positions":
                result["preserve_positions_message"] = (
                    "Positions only: the portfolio sheets will be imported and the Transactions "
                    "sheet will be skipped. Run the same file again as Transactions only to add history."
                )
            elif scope == "transactions":
                result["preserve_positions_message"] = (
                    "Transactions only: transaction and dividend history will be imported for "
                    "recordkeeping. Your current holdings are left untouched."
                )
            else:
                result["preserve_positions_message"] = (
                    "This import restores holdings first, then imports transaction history for recordkeeping. "
                    "The imported holdings stay in control of current position values."
                )
        elif result.get("format_type") != "positions":
            conn = _app.get_connection()
            try:
                preserve_positions = _app._should_preserve_positions_for_transaction_import(profile_id, fmt, conn)
            finally:
                conn.close()
            result["preserve_positions"] = preserve_positions
            if preserve_positions:
                result["preserve_positions_message"] = (
                    "This account already has holdings, so this import will update transaction and dividend "
                    "history for recordkeeping only. Live holdings will be preserved."
                )
            # Generic files are assembled by hand, which is where a lot copied
            # from a pre-split statement comes in. Broker exports are left out:
            # their whole history would cost a Yahoo lookup per ticker.
            if fmt == "generic_transactions":
                result["split_warnings"] = _import_split_warnings(result, profile_id)
        if result.get("account_name"):
            result["target_profile_name"] = _app._get_profile_name(profile_id)
            result["account_match"] = _app._account_match_info(
                result.get("account_name"),
                result["target_profile_name"],
                fmt,
                profile_broker_source,
            )
        if file_account:
            # The broker account the file is for, against the account this
            # portfolio has imported from before (broker_accounts.py).
            result["broker_account"] = file_account
            conn = _app.get_connection()
            try:
                mismatch = broker_accounts.check(conn, profile_id, file_account)
            finally:
                conn.close()
            if mismatch and (result.get("account_match") or {}).get("matched", True):
                result["target_profile_name"] = _app._get_profile_name(profile_id)
                result["account_match"] = mismatch
        return jsonify(result)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Failed to parse file: {e}"}), 400
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def _finalize_positions_snapshot(profile_id, conn, tickers=None):
    """Give an imported positions snapshot ownership of the current holding.

    Every broker parser and the generic positions uploader must finish here.
    The snapshot owns quantity and broker basis; transaction history supplies
    original basis and realized gains only when its open lots reconcile to the
    snapshot. Keeping this rule in one place prevents a later transaction
    replay from replacing an imported position with a FIFO-derived holding.
    """
    _app._ensure_basis_columns(conn)
    _app._set_profile_positions_managed(profile_id, True, conn)

    if tickers is None:
        rows = conn.execute(
            "SELECT ticker FROM all_account_info WHERE profile_id = ?",
            (profile_id,),
        ).fetchall()
        tickers = [row["ticker"] if isinstance(row, dict) else row[0] for row in rows]

    results = {
        "updated": 0,
        "share_mismatch": 0,
        "no_transactions": 0,
    }
    for ticker in sorted({str(value or "").strip().upper() for value in tickers if value}):
        # Generic uploads historically did not populate the split basis
        # columns. Initialize only missing values so a real original/broker
        # distinction already on the row is never flattened.
        conn.execute(
            """UPDATE all_account_info
                  SET broker_price_paid = COALESCE(broker_price_paid, price_paid),
                      broker_purchase_value = COALESCE(broker_purchase_value, purchase_value),
                      original_price_paid = COALESCE(original_price_paid, price_paid),
                      original_purchase_value = COALESCE(original_purchase_value, purchase_value)
                WHERE ticker = ? AND profile_id = ?""",
            (ticker, profile_id),
        )
        conn.execute(
            """UPDATE all_account_info
                  SET broker_snapshot_date = COALESCE(import_date, date('now')),
                      broker_snapshot_at = CURRENT_TIMESTAMP
                WHERE ticker = ? AND profile_id = ?""",
            (ticker, profile_id),
        )
        result = _app._refresh_original_basis_from_transactions(ticker, profile_id, conn)
        status = result.get("status")
        if status in results:
            results[status] += 1
        _app._sync_preserved_position_purchase_date(ticker, profile_id, conn)
        _app._refresh_drip_tracking_from_transactions(ticker, profile_id, conn)

    # The file now holds whatever paid up to its date.
    _app._rebase_distributions_since_file(conn, profile_id)
    return results


# When transaction history is layered on top of broker-managed positions, the
# same real-world event often shows up in more than one feed (e.g. a Snowball
# export and the broker's own transactions export) with small representational
# differences: a price rounded to a different number of decimals, or a dividend
# stamped with the pay date in one feed and the settlement date in another.
# These tolerances let the importer recognise those near-duplicates so layered
# imports don't double-count buys, sells, and dividends.
_LAYERED_DIV_WINDOW_DAYS = 3

# Wider than any 2-decimal rounding gap, narrower than a real price change.
_TXN_PRICE_MATCH_TOLERANCE = 0.01

# Cash settles to the cent, and a feed with no execution price of its own
# divides that cash by the shares.  On a fraction of a share one cent is a
# large price gap (NVDA: 0.059 shares for $6.09 is $103.19 at the broker and
# $103.22 in Snowball), so the gap rounding can explain grows as the share
# count shrinks.  From one share up this is the flat tolerance above.
_TXN_CASH_ROUNDING = 0.01


# Broker and portfolio-tracker feeds can calculate the displayed DRIP price
# from slightly different cash figures.  Date + exact fractional shares + a
# reinvestment marker are still a strong identity, so permit a small relative
# price gap for those rows only.  Ordinary BUY/SELL fills retain the strict
# absolute tolerance above.
_LAYERED_DRIP_PRICE_MATCH_REL_TOLERANCE = 0.01

# Brokers print reinvested shares to three decimals, so 0.010 shares is
# anything from 0.0095 to 0.0105.  One feed reports the execution price and
# another divides the cash by those rounded shares, which puts the two prices
# for one small reinvestment several percent apart (NVDA: $186.53 vs $180.00).
# The price gap that rounding can explain grows as the share count shrinks.
_LAYERED_DRIP_SHARE_ROUNDING = 0.0005
_LAYERED_DRIP_PRICE_MATCH_MAX_REL_TOLERANCE = 0.5


# Half-width of the window that identifies "the same distribution" for a payout
# frequency. Kept under half the payout period so two consecutive real
# distributions never collapse into one, while a projected pay date that drifts
# by a few days still matches the distribution it was projecting.
_DISTRIBUTION_WINDOW_DAYS = {"W": 3, "BW": 6, "SM": 6, "M": 12, "Q": 40, "SA": 75, "A": 150}
_DEFAULT_DISTRIBUTION_WINDOW_DAYS = 12


def _accounts_from_dividend_notes(notes):
    return {
        match.strip().casefold()
        for match in re.findall(r"\[acct:([^\]]+)\]", str(notes or ""))
        if match and match.strip()
    }


def _account_activity_number(value, digits=8):
    """Normalize optional numeric activity fields for stable deduplication."""
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


# Only what the broker reported identifies a row. The derived classification
# (type, direction, treatment) stays out so an improved classifier cannot turn
# a re-import into a second copy of every deposit; the wording (raw_type,
# description) stays out so one withdrawal read from both an IB Transaction
# History and an Activity Statement remains a single external flow.
_ACCOUNT_ACTIVITY_IDENTITY_KEYS = (
    "profile_id", "date", "amount", "currency", "ticker", "quantity",
)


def _insert_account_activity(conn, values, source, dedupe_hash):
    return conn.execute(
        """INSERT OR IGNORE INTO account_activity
           (profile_id, activity_date, activity_type, direction,
            performance_treatment, amount, base_amount, currency, ticker,
            quantity, price_per_share, fees, raw_type, description,
            source_format, dedupe_hash)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            values["profile_id"], values["date"], values["activity_type"],
            values["direction"], values["performance_treatment"],
            values["amount"], values["base_amount"], values["currency"],
            values["ticker"], values["quantity"], values["price_per_share"],
            values["fees"], values["raw_type"], values["description"],
            source, dedupe_hash,
        ),
    )


# Money and shares a user can record by hand on the Holdings screen. Only
# external flows: interest, fees and trades already show up in the account's
# recorded value, so they never need entering for account alpha.
_MANUAL_ACTIVITY_KINDS = {
    "deposit": ("DEPOSIT", "IN", "Deposit"),
    "withdrawal": ("WITHDRAWAL", "OUT", "Withdrawal"),
    "transfer_in": ("SECURITY_TRANSFER_IN", "IN", "Shares transferred in"),
    "transfer_out": ("SECURITY_TRANSFER_OUT", "OUT", "Shares transferred out"),
}


def _account_activity_scope(conn):
    """Profiles to read, the single profile a write targets (or None), and why not."""
    is_aggregate, profile_ids = _app.get_profile_filter()
    read_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
    if is_aggregate:
        return read_ids, None, (
            "An aggregate combines several accounts. Select the account the money "
            "moved in or out of to add or change its records."
        )
    profile_id = int(profile_ids[0])
    if _app._owner_import_target_error(profile_id, conn):
        return read_ids, None, (
            "Owner combines its member accounts. Select the account the money "
            "moved in or out of to add or change its records."
        )
    return read_ids, profile_id, None


def _parse_activity_date(value, label):
    try:
        day = datetime.date.fromisoformat(str(value or "").strip()[:10])
    except ValueError:
        raise ValueError(f"{label} must be a date (YYYY-MM-DD).")
    if day > datetime.date.today():
        raise ValueError(f"{label} cannot be in the future.")
    return day


@_route("/api/account-activity", methods=["GET"])
def api_account_activity_list():
    """External flows and covered periods behind the Dashboard's Account Alpha."""
    import account_performance as ap

    conn = _app.get_connection()
    try:
        read_ids, write_id, reason = _account_activity_scope(conn)
        names = _app._load_profile_name_map(conn, read_ids)
        placeholders = ",".join("?" * len(read_ids))
        flows = [
            dict(row) for row in conn.execute(
                f"""SELECT id, profile_id, activity_date, activity_type, direction,
                           performance_treatment, amount, base_amount, currency, ticker,
                           quantity, price_per_share, raw_type, description, source_format
                    FROM account_activity
                    WHERE profile_id IN ({placeholders})
                      AND performance_treatment IN ('EXTERNAL_FLOW', 'REVIEW')
                    ORDER BY activity_date DESC, id DESC
                    LIMIT 2000""",
                read_ids,
            ).fetchall()
        ]
        coverage = [
            dict(row) for row in conn.execute(
                f"""SELECT id, profile_id, start_date, end_date, source_format
                    FROM account_activity_coverage
                    WHERE profile_id IN ({placeholders})
                    ORDER BY start_date, end_date""",
                read_ids,
            ).fetchall()
        ]
    finally:
        conn.close()

    for row in [*flows, *coverage]:
        row["profile_name"] = names.get(int(row["profile_id"]), "")
    covered_runs = []
    for pid in read_ids:
        spans = [(row["start_date"], row["end_date"]) for row in coverage if row["profile_id"] == pid]
        for start, end in ap.merge_coverage(spans):
            covered_runs.append({
                "profile_id": pid,
                "profile_name": names.get(int(pid), ""),
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
            })
    return jsonify({
        "editable": write_id is not None,
        "profile_id": write_id,
        "reason": reason,
        "flows": flows,
        "coverage": coverage,
        "covered_runs": covered_runs,
    })


@_route("/api/account-activity/<int:activity_id>/review", methods=["POST"])
def review_account_activity(activity_id):
    """Resolve one identified member row, never the aggregate or its other members."""
    from transaction_import import is_schwab_futures_sweep

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get("profile_id")) is not int:
        return jsonify(error="Select an account activity to review."), 400
    pid = data["profile_id"]
    choice = data.get("classification")
    conn = _app.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        read_ids, _, _ = _account_activity_scope(conn)
        if pid not in read_ids:
            return jsonify(error="This activity is outside the selected portfolio."), 403
        record = conn.execute(
            """SELECT * FROM account_activity WHERE id=? AND profile_id=?
               AND performance_treatment='REVIEW'""", (activity_id, pid)).fetchone()
        if not record:
            return jsonify(error="Activity already resolved or missing. Run the comparison again."), 409
        row = dict(record)
        sweep = row["source_format"] == "schwab_transactions" and is_schwab_futures_sweep(row)
        amount = row["base_amount"]
        direction = "IN" if amount and amount > 0 else "OUT" if amount else "NONE"
        if choice == "external" and amount and math.isfinite(amount):
            kind, treatment = "TRANSFER_" + direction, "EXTERNAL_FLOW"
        elif choice in ("shares_in", "shares_out") and row["ticker"] and row["quantity"] and not amount:
            if not (row["price_per_share"] or 0) > 0:
                return jsonify(error="External shares need a recorded price."), 400
            direction = "IN" if choice == "shares_in" else "OUT"
            kind, treatment = "SECURITY_TRANSFER_" + direction, "EXTERNAL_FLOW"
        elif choice == "internal":
            kind, treatment = "INTERNAL_TRANSFER", "NEUTRAL"
        elif choice == "corporate":
            kind, treatment = "CORPORATE_ACTION", "NEUTRAL"
        elif choice == "ordinary":
            kind, treatment = "OTHER", "NEUTRAL"
        else:
            return jsonify(error="Choose a valid classification for this activity."), 400
        if data.get("remember") is True:
            if not sweep or choice not in ("external", "internal"):
                return jsonify(error="Only Schwab futures sweeps can use this rule."), 400
            conn.execute("UPDATE profiles SET futures_sweep_treatment=? WHERE id=?", (treatment, pid))
        if sweep and choice in ("external", "internal"):
            kind = "FUTURES_SWEEP"
        conn.execute(
            """UPDATE account_activity SET activity_type=?, direction=?, performance_treatment=?,
                      reviewed_at=CURRENT_TIMESTAMP WHERE profile_id=? AND id=?""",
            (kind, direction, treatment, pid, activity_id))
        conn.commit()
        _app._ACCOUNT_ALPHA_CACHE.clear()
        return jsonify(resolved=activity_id, treatment=treatment)
    finally:
        conn.close()


@_route("/api/account-activity", methods=["POST"])
def api_account_activity_add():
    """Record a deposit, withdrawal or share transfer by hand."""
    blocked = _app._reject_rollup_import_target("Adding a deposit or withdrawal")
    if blocked:
        return blocked
    data = request.get_json(silent=True) or {}
    kind = str(data.get("kind") or "").strip().lower()
    if kind not in _MANUAL_ACTIVITY_KINDS:
        return jsonify({"error": "Choose deposit, withdrawal, shares transferred in, or shares transferred out."}), 400
    activity_type, direction, label = _MANUAL_ACTIVITY_KINDS[kind]
    try:
        day = _parse_activity_date(data.get("date"), "Date")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    note = str(data.get("note") or "").strip()[:200]
    row = {
        "date": day.isoformat(),
        "activity_type": activity_type,
        "direction": direction,
        "performance_treatment": "EXTERNAL_FLOW",
        "currency": "USD",
        "raw_type": label,
        "description": note,
    }
    if kind in ("deposit", "withdrawal"):
        amount = _combined_export_clean_float(data.get("amount"))
        if amount is None or amount <= 0:
            return jsonify({"error": "Enter an amount greater than zero."}), 400
        signed = round(amount if direction == "IN" else -amount, 2)
        row.update({"amount": signed, "base_amount": signed})
    else:
        ticker = str(data.get("ticker") or "").strip().upper()
        quantity = _combined_export_clean_float(data.get("quantity"))
        price = _combined_export_clean_float(data.get("price"))
        if not ticker:
            return jsonify({"error": "Enter the ticker of the shares that moved."}), 400
        if quantity is None or quantity <= 0:
            return jsonify({"error": "Enter a share quantity greater than zero."}), 400
        if price is not None and price <= 0:
            return jsonify({"error": "Leave the price blank or enter one greater than zero."}), 400
        # Without a price the shares are valued at that day's market close.
        row.update({"ticker": ticker, "quantity": quantity, "price_per_share": price})

    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    try:
        values = _app._account_activity_values(profile_id, row)
        identity_json = _app._account_activity_identity_json(values)
        occurrence = 1
        cursor = _insert_account_activity(
            conn, values, "manual", _app._account_activity_dedupe_hash(identity_json, occurrence),
        )
        if not cursor.rowcount and not data.get("allow_duplicate"):
            # The same money on the same day is already on file, most likely
            # from a broker import; a second copy would double the flow.
            return jsonify({
                "error": "An identical entry on that date is already recorded.",
                "duplicate": True,
            }), 409
        while not cursor.rowcount and occurrence < 1000:
            occurrence += 1
            cursor = _insert_account_activity(
                conn, values, "manual", _app._account_activity_dedupe_hash(identity_json, occurrence),
            )
        conn.commit()
        new_id = cursor.lastrowid
    finally:
        conn.close()
    return jsonify({"ok": True, "id": new_id})


@_route("/api/account-activity/<int:activity_id>", methods=["DELETE"])
def api_account_activity_delete(activity_id):
    blocked = _app._reject_rollup_import_target("Removing a deposit or withdrawal")
    if blocked:
        return blocked
    conn = _app.get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM account_activity WHERE id = ? AND profile_id = ?",
            (activity_id, _app.get_profile_id()),
        )
        conn.commit()
    finally:
        conn.close()
    if not cursor.rowcount:
        return jsonify({"error": "That record was not found in this account."}), 404
    return jsonify({"ok": True})


@_route("/api/account-activity/coverage", methods=["POST"])
def api_account_activity_coverage_add():
    """Declare a period whose deposits and withdrawals are all on file.

    This is how an account with no money movements at all, or one kept by hand,
    tells Account Alpha that an empty stretch really means "nothing moved".
    """
    blocked = _app._reject_rollup_import_target("Marking a period complete")
    if blocked:
        return blocked
    data = request.get_json(silent=True) or {}
    try:
        start = _parse_activity_date(data.get("start_date"), "Start date")
        end = _parse_activity_date(data.get("end_date"), "End date")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if start > end:
        return jsonify({"error": "Start date must be on or before the end date."}), 400
    conn = _app.get_connection()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO account_activity_coverage
               (profile_id, start_date, end_date, source_format)
               VALUES (?, ?, ?, 'manual')""",
            (_app.get_profile_id(), start.isoformat(), end.isoformat()),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({"ok": True})


@_route("/api/account-activity/coverage/<int:coverage_id>", methods=["DELETE"])
def api_account_activity_coverage_delete(coverage_id):
    blocked = _app._reject_rollup_import_target("Removing a completed period")
    if blocked:
        return blocked
    conn = _app.get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM account_activity_coverage WHERE id = ? AND profile_id = ?",
            (coverage_id, _app.get_profile_id()),
        )
        conn.commit()
    finally:
        conn.close()
    if not cursor.rowcount:
        return jsonify({"error": "That period was not found in this account."}), 404
    return jsonify({"ok": True})



def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py).

    The first app module registered is the one helpers are read from. A test
    run can import app.py twice under two names (``app`` and ``backend.app``);
    both get the routes, and the first one's helpers and patches apply.
    """
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
