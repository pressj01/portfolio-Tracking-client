"""Sync Schwab share counts and cash into Owner's Schwab portfolios, through SnapTrade.

Owner's copy only, like snaptrade_personal (docs/snaptrade-personal.md): it
refuses to load in a packaged app and every installer leaves it out.

Nothing is written until the user has reviewed the differences and chosen what
to apply:

- ``build_plan`` compares a SnapTrade snapshot (snaptrade_personal.snapshot)
  with each matched portfolio's holdings and cash. It writes nothing.
- ``apply`` writes only what the user ticked, and only what a plan built from a
  **fresh** snapshot still shows. The browser never supplies a number that is
  written: it names tickers, and echoes the numbers it showed so that anything
  that changed since the review is skipped instead of applied.

What an applied change does (the owner's choices, Dec 2026):

- A different share count sets the holding's quantity, as a share-count edit
  in Holdings does. Cost per share stays; total cost follows the shares. No
  transaction is written and no transaction is changed.
- When the portfolio's last Schwab file import is newer than SnapTrade's data,
  the import's numbers stay: the difference is shown and cannot be applied.
- A ticker only Schwab has is added only when ticked, at Schwab's cost per share.
  A ticker only the app has is removed only when ticked, the way a positions file
  that no longer lists it removes it; its transactions are kept.
- Cash is set to Schwab's USD cash balance when ticked.

Only Owner's Schwab portfolios are touched: snaptrade_personal matches each
SnapTrade account to one, and refuses everything else before it is fetched.
"""
from __future__ import annotations

import math
import re
import sys
import threading
from collections.abc import Mapping
from datetime import date, datetime, timezone

import snaptrade_personal as st

if getattr(sys, "frozen", False):
    raise ImportError("SnapTrade Personal data is not part of customer builds")


SYNC_SOURCE = "snaptrade_sync"
QTY_TOLERANCE = 1e-4
CASH_TOLERANCE = 0.005
# A cost per share further than this from the price is not believed (it may be
# a total, or wrong); such a ticker is not offered for adding.
COST_PRICE_RATIO = 10.0
MAX_ACCOUNTS = 50
MAX_TICKERS = 500
MAX_DESCRIPTION = 200

# Cash written by these did not come from a broker file, so it says nothing
# about when Schwab was last imported.
_NOT_IMPORT_CASH_SOURCES = {"manual", "profile_cleared", "profile_reset", SYNC_SOURCE}
# Kinds the app carries as holdings, priced per share. Options, futures, bonds
# and the rest are left to the file imports. "cash" is the balance, not a holding.
_HOLDING_KINDS = {"stock", "etf", "mutualfund", "cef", "adr", "preferred_stock", "other"}
_TICKER_RE = re.compile(r"[A-Z0-9][A-Z0-9.\-/]{0,19}")
_APPLY_LOCK = threading.Lock()


class SyncError(ValueError):
    """A refused sync request. Safe to show."""


# ── Small helpers ───────────────────────────────────────────────────────────

def _finite(value):
    """A finite float, or None. NaN and infinity are never written."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _moment(value, naive_is_utc):
    """An aware UTC datetime from an ISO string, or None.

    The app stores some times as naive UTC (SQLite CURRENT_TIMESTAMP,
    broker_accounts) and others as naive local time (profiles.cash_updated_at).
    """
    text = str(value or "").strip()
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T", 1))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc) if naive_is_utc else moment.astimezone()
    return moment.astimezone(timezone.utc)


def _iso(moment):
    return moment.isoformat() if moment else None


def _key(symbol):
    return st._symbol_key(symbol)


def _clean_ticker(symbol):
    ticker = str(symbol or "").strip().upper()
    return ticker if _TICKER_RE.fullmatch(ticker) else None


def _last4(masked):
    digits = re.sub(r"\D", "", str(masked or ""))
    return f"...{digits[-4:]}" if len(digits) >= 3 else None


def _columns(conn, table):
    return {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}


# ── When was Schwab last imported ───────────────────────────────────────────

def last_import_at(conn, profile_id):
    """The latest time a Schwab file changed this portfolio, as aware UTC, or None.

    The latest of: the account link's ``last_seen`` (every single-account Schwab
    file), the cash a positions file wrote, and a transactions import that
    settled a holding (``broker_snapshot_at``).
    """
    found = []
    try:
        row = conn.execute("SELECT MAX(last_seen) FROM broker_accounts WHERE broker = 'schwab' AND profile_id = ?",
                           (profile_id,)).fetchone()
        found.append(_moment(row[0] if row else None, naive_is_utc=True))
    except Exception:  # table missing on an old database
        pass
    if {"cash_source", "cash_updated_at"} <= _columns(conn, "profiles"):
        row = conn.execute("SELECT cash_source, cash_updated_at FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if row and str(row[0] or "").strip().lower() not in _NOT_IMPORT_CASH_SOURCES:
            found.append(_moment(row[1], naive_is_utc=False))
    if "broker_snapshot_at" in _columns(conn, "all_account_info"):
        row = conn.execute("SELECT MAX(broker_snapshot_at) FROM all_account_info WHERE profile_id = ?",
                           (profile_id,)).fetchone()
        found.append(_moment(row[0] if row else None, naive_is_utc=True))
    found = [moment for moment in found if moment]
    return max(found) if found else None


# ── Plan ────────────────────────────────────────────────────────────────────

def _holdings(conn, profile_id):
    rows = conn.execute(
        "SELECT ticker, quantity, price_paid, current_price, description FROM all_account_info WHERE profile_id = ?",
        (profile_id,)).fetchall()
    return [dict(row) for row in rows]


def _schwab_positions(positions):
    """({key: position}, skipped keys, duplicate keys, notes) from normalized positions."""
    usable, skipped, dupes, notes = {}, set(), set(), []
    for position in positions or []:
        key = _key(position.get("symbol"))
        if not key:
            continue
        kind = str(position.get("kind") or "").lower()
        units = _finite(position.get("units"))
        reason = None
        if kind and kind not in _HOLDING_KINDS:
            reason = f"{kind} positions are left to the Schwab file imports"
        elif str(position.get("currency") or "").upper() != "USD":
            reason = "not priced in USD"
        elif units is None or units < 0:
            reason = "Schwab did not report a usable long share count"
        if reason:
            skipped.add(key)
            notes.append({"symbol": position.get("symbol"), "reason": reason})
            continue
        if key in usable:
            dupes.add(key)
        usable[key] = position
    for key in dupes:
        usable.pop(key, None)
        skipped.add(key)
        notes.append({"symbol": key, "reason": "Schwab listed this symbol more than once"})
    return usable, skipped, notes


def _row(ticker, status, app=None, schwab=None, applicable=False, reason=None):
    app, schwab = app or {}, schwab or {}
    app_qty, schwab_qty = _finite(app.get("quantity")), _finite(schwab.get("units"))
    price = _finite(schwab.get("price")) or _finite(app.get("current_price"))
    cost = _finite(app.get("price_paid"))
    return {
        "ticker": ticker,
        "description": (str(app.get("description") or schwab.get("description") or "")[:MAX_DESCRIPTION] or None),
        "status": status,
        "app_quantity": app_qty,
        "schwab_quantity": schwab_qty,
        "difference": None if app_qty is None or schwab_qty is None else round(schwab_qty - app_qty, 6),
        "price": price,
        "cost_per_share": cost,
        "new_total_cost": round(cost * schwab_qty, 2) if cost is not None and schwab_qty is not None else None,
        "schwab_cost_per_share": _finite(schwab.get("cost_basis")),
        "applicable": applicable,
        "reason": reason,
    }


def _cost_believable(cost, price):
    return cost is not None and price is not None and cost > 0 and price > 0 \
        and 1 / COST_PRICE_RATIO <= cost / price <= COST_PRICE_RATIO


def _account_plan(conn, account, accounts_per_profile):
    profile_id = account.get("profile_id")
    positions = account.get("positions") or {}
    balances = account.get("balances") or {}
    shares_as_of = st._as_of(positions.get("as_of")) if account.get("positions") else None
    cash_as_of = st._as_of(balances.get("as_of")) if account.get("balances") else None
    imported = last_import_at(conn, profile_id)

    blocked = None
    if accounts_per_profile.get(profile_id, 0) > 1:
        blocked = "More than one SnapTrade account matches this portfolio, so none of them is used."
    elif account.get("connection_disabled"):
        blocked = "The Schwab connection in SnapTrade is broken. Reconnect it in the SnapTrade dashboard."

    plan = {
        "profile_id": profile_id,
        "portfolio": account.get("portfolio"),
        "account_name": account.get("name"),
        "account": _last4(account.get("masked_number")),
        "shares_as_of": _iso(shares_as_of),
        "cash_as_of": _iso(cash_as_of),
        "last_import_at": _iso(imported),
        "blocked": blocked,
        "shares_note": None,
        "cash_note": None,
        "errors": list(account.get("errors") or []),
        "rows": [],
        "skipped": [],
        "cash": None,
    }

    # Shares
    shares_block = blocked
    if not shares_block and not account.get("positions"):
        shares_block = "Schwab's positions could not be read."
    elif not shares_block and shares_as_of is None:
        shares_block = "SnapTrade did not say how fresh these positions are, so they are shown only."
    elif not shares_block and imported and imported >= shares_as_of:
        shares_block = "Your last Schwab import is newer than SnapTrade's data, so the import's share counts stay."
    plan["shares_note"] = shares_block

    if account.get("positions"):
        usable, skipped, notes = _schwab_positions(positions.get("positions"))
        plan["skipped"] = notes
        held = _holdings(conn, profile_id)
        by_key = {}
        for holding in held:
            by_key.setdefault(_key(holding["ticker"]), []).append(holding)
        none_reported = not usable and not skipped
        for key, rows in sorted(by_key.items()):
            if len(rows) > 1:
                for holding in rows:
                    plan["rows"].append(_row(holding["ticker"], "ambiguous", holding, usable.get(key),
                                             reason="The app holds this symbol under two spellings."))
                continue
            holding = rows[0]
            if key in usable:
                schwab = usable[key]
                app_qty, schwab_qty = _finite(holding["quantity"]) or 0.0, _finite(schwab["units"])
                if abs(schwab_qty - app_qty) <= QTY_TOLERANCE:
                    plan["rows"].append(_row(holding["ticker"], "match", holding, schwab))
                else:
                    plan["rows"].append(_row(holding["ticker"], "changed", holding, schwab,
                                             applicable=not shares_block, reason=shares_block))
            elif key in skipped:
                plan["rows"].append(_row(holding["ticker"], "not_supported", holding,
                                         reason="Schwab's position for this is not one the sync handles."))
            elif (_finite(holding["quantity"]) or 0) > QTY_TOLERANCE:
                reason = shares_block or ("Schwab returned no positions at all, so nothing is removed."
                                          if none_reported else None)
                plan["rows"].append(_row(holding["ticker"], "missing", holding, {"units": 0},
                                         applicable=reason is None, reason=reason))
        for key, schwab in sorted(usable.items()):
            if key in by_key:
                continue
            ticker = _clean_ticker(schwab.get("symbol"))
            cost, price = _finite(schwab.get("cost_basis")), _finite(schwab.get("price"))
            reason = shares_block
            if not reason and not ticker:
                reason = "Schwab's symbol is not one the app can store."
            elif not reason and (schwab_units := _finite(schwab.get("units"))) is not None and schwab_units <= QTY_TOLERANCE:
                reason = "Schwab reports no shares."
            elif not reason and not _cost_believable(cost, price):
                reason = "Schwab's cost per share is missing or does not fit the price. Add it in Holdings instead."
            plan["rows"].append(_row(ticker or str(schwab.get("symbol") or key), "new", None, schwab,
                                     applicable=reason is None, reason=reason))

    # Cash
    cash_block = blocked
    if account.get("balances"):
        entries = balances.get("cash") or []
        usd = [_finite(e.get("amount")) for e in entries if str(e.get("currency") or "").upper() == "USD"]
        other = [e for e in entries if str(e.get("currency") or "").upper() != "USD"]
        schwab_cash = round(sum(v for v in usd if v is not None), 2) if usd and None not in usd else None
        if not cash_block and other:
            cash_block = "Schwab reported cash in another currency, so cash is shown only."
        elif not cash_block and schwab_cash is None:
            cash_block = "Schwab did not report a USD cash balance."
        elif not cash_block and cash_as_of is None:
            cash_block = "SnapTrade did not say how fresh this balance is, so it is shown only."
        elif not cash_block and imported and imported >= cash_as_of:
            cash_block = "Your last Schwab import is newer than SnapTrade's data, so the import's cash stays."
        row = conn.execute("SELECT cash_value FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        app_cash = _finite(row[0]) if row else None
        app_cash = 0.0 if app_cash is None else round(app_cash, 2)
        same = schwab_cash is not None and abs(schwab_cash - app_cash) <= CASH_TOLERANCE
        plan["cash"] = {
            "app": app_cash, "schwab": schwab_cash,
            "difference": None if schwab_cash is None else round(schwab_cash - app_cash, 2),
            "status": "match" if same else "changed",
            "applicable": not same and cash_block is None,
            "reason": cash_block,
        }
    else:
        cash_block = cash_block or "Schwab's balances could not be read."
    plan["cash_note"] = cash_block
    return plan


def build_plan(conn, snapshot):
    """The differences between a SnapTrade snapshot and the app. Writes nothing."""
    accounts = [a for a in snapshot.get("accounts") or [] if a.get("profile_id")]
    per_profile = {}
    for account in accounts:
        per_profile[account["profile_id"]] = per_profile.get(account["profile_id"], 0) + 1
    return {
        "retrieved_at": snapshot.get("retrieved_at"),
        "accounts": [_account_plan(conn, account, per_profile) for account in accounts],
        "owner_portfolios": snapshot.get("owner_portfolios") or [],
        "skipped_not_owner": snapshot.get("skipped_not_owner") or 0,
        "skipped_other_brokerages": snapshot.get("skipped_other_brokerages") or 0,
        "broken_connections": len(snapshot.get("broken_connections") or []),
    }


# ── Selection ───────────────────────────────────────────────────────────────

def parse_selection(data):
    """Check the browser's choice. Raises SyncError for anything malformed.

    ``{"accounts": [{"profile_id": 2, "cash": true, "expected_cash": {"app": 10, "schwab": 12},
       "items": [{"ticker": "ABC", "action": "update", "app_quantity": 5, "schwab_quantity": 6}]}]}``

    The numbers are only compared with a fresh plan; none of them is written.
    """
    if not isinstance(data, Mapping) or not isinstance(data.get("accounts"), list):
        raise SyncError("Nothing was chosen to apply.")
    if len(data["accounts"]) > MAX_ACCOUNTS:
        raise SyncError("Too many accounts in one request.")
    chosen, seen = [], set()
    for entry in data["accounts"]:
        if not isinstance(entry, Mapping):
            raise SyncError("A chosen account is malformed.")
        pid = entry.get("profile_id")
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 1 or pid in seen:
            raise SyncError("A chosen account names an unknown portfolio.")
        seen.add(pid)
        items = entry.get("items") or []
        if not isinstance(items, list) or len(items) > MAX_TICKERS:
            raise SyncError("Too many holdings in one request.")
        parsed_items, tickers = [], set()
        for item in items:
            if not isinstance(item, Mapping) or item.get("action") not in ("update", "add", "remove"):
                raise SyncError("A chosen holding is malformed.")
            ticker = _clean_ticker(item.get("ticker"))
            if not ticker or ticker in tickers:
                raise SyncError("A chosen holding has a malformed or repeated ticker.")
            tickers.add(ticker)
            parsed_items.append({"ticker": ticker, "action": item["action"],
                                 "app_quantity": _finite(item.get("app_quantity")),
                                 "schwab_quantity": _finite(item.get("schwab_quantity"))})
        cash = entry.get("cash") is True
        expected_cash = entry.get("expected_cash") if isinstance(entry.get("expected_cash"), Mapping) else {}
        chosen.append({"profile_id": pid, "items": parsed_items, "cash": cash,
                       "expected_cash": {"app": _finite(expected_cash.get("app")),
                                         "schwab": _finite(expected_cash.get("schwab"))}})
    if not any(entry["items"] or entry["cash"] for entry in chosen):
        raise SyncError("Nothing was chosen to apply.")
    return chosen


_ACTION_FOR_STATUS = {"changed": "update", "new": "add", "missing": "remove"}


def _same(a, b, tolerance):
    return a is not None and b is not None and abs(a - b) <= tolerance


def resolve(plan, chosen):
    """[(account_plan, [row], cash_row_or_None)] for what may be applied, and [skipped notes]."""
    by_profile = {account["profile_id"]: account for account in plan["accounts"]}
    work, skipped = [], []
    for entry in chosen:
        account = by_profile.get(entry["profile_id"])
        if account is None:
            raise SyncError("A chosen portfolio is not one of Owner's Schwab portfolios on SnapTrade.")
        rows = {row["ticker"]: row for row in account["rows"]}
        apply_rows = []
        for item in entry["items"]:
            row = rows.get(item["ticker"])
            if row is None or not row["applicable"] or _ACTION_FOR_STATUS.get(row["status"]) != item["action"]:
                skipped.append(f"{account['portfolio']} {item['ticker']}: no longer something to apply.")
            elif not (_same(row["schwab_quantity"], item["schwab_quantity"], QTY_TOLERANCE)
                      and (row["status"] == "new" or _same(row["app_quantity"], item["app_quantity"], QTY_TOLERANCE))):
                skipped.append(f"{account['portfolio']} {item['ticker']}: changed since you reviewed it. Sync again.")
            else:
                apply_rows.append(row)
        cash = None
        if entry["cash"]:
            row = account.get("cash")
            if not row or not row["applicable"]:
                skipped.append(f"{account['portfolio']} cash: no longer something to apply.")
            elif not (_same(row["schwab"], entry["expected_cash"]["schwab"], CASH_TOLERANCE)
                      and _same(row["app"], entry["expected_cash"]["app"], CASH_TOLERANCE)):
                skipped.append(f"{account['portfolio']} cash: changed since you reviewed it. Sync again.")
            else:
                cash = row
        if apply_rows or cash:
            work.append((account, apply_rows, cash))
    return work, skipped


# ── Apply ───────────────────────────────────────────────────────────────────

_EXISTING_COLUMNS = (
    "quantity, price_paid, current_price, purchase_value, current_value, "
    "total_divs_received, estim_payment_per_year, broker_price_paid, "
    "broker_purchase_value, original_price_paid, original_purchase_value, "
    "div, div_frequency, ex_div_date, div_pay_date"
)
_WRITABLE = (
    "description", "price_paid", "current_price", "quantity", "purchase_value", "original_price_paid",
    "original_purchase_value", "broker_price_paid", "broker_purchase_value", "current_value", "gain_or_loss",
    "gain_or_loss_percentage", "percent_change", "paid_for_itself",
)


def _set_quantity(app, conn, profile_id, row):
    """The share-count edit Holdings makes: cost per share stays, totals follow."""
    existing = conn.execute(f"SELECT {_EXISTING_COLUMNS} FROM all_account_info WHERE ticker = ? AND profile_id = ?",
                            (row["ticker"], profile_id)).fetchone()
    if existing is None:
        raise SyncError(f"{row['ticker']} is no longer held.")
    quantity = row["schwab_quantity"]
    payload = app._prepare_manual_holding_payload({"quantity": quantity}, existing)
    sets = [f"{field} = ?" for field in _WRITABLE if field in payload]
    values = [payload[field] for field in _WRITABLE if field in payload]
    # The DRIP simulation restarts from this count, as after a manual edit.
    sets += ["base_quantity = ?", "import_date = ?"]
    values += [quantity, date.today().isoformat()]
    if "broker_file_position" in _columns(conn, "all_account_info"):
        # A count an older file was holding back is superseded by Schwab's newer one.
        sets.append("broker_file_position = NULL")
    conn.execute(f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
                 (*values, row["ticker"], profile_id))
    app._recompute_position_income_fields(conn, profile_id, row["ticker"],
                                          previous_quantity=existing["quantity"],
                                          previous_annual_income=existing["estim_payment_per_year"])


def _add(app, conn, profile_id, row):
    if conn.execute("SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?",
                    (row["ticker"], profile_id)).fetchone():
        raise SyncError(f"{row['ticker']} is already held.")
    payload = app._prepare_manual_holding_payload({
        "quantity": row["schwab_quantity"], "price_paid": row["schwab_cost_per_share"],
        "current_price": row["price"], "description": row["description"]})
    cols = ["ticker", "profile_id"] + [f for f in _WRITABLE if payload.get(f) is not None]
    vals = [row["ticker"], profile_id] + [payload[f] for f in _WRITABLE if payload.get(f) is not None]
    cols += ["base_quantity", "import_date"]
    vals += [row["schwab_quantity"], date.today().isoformat()]
    conn.execute(f"INSERT INTO all_account_info ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals)
    app._recompute_position_income_fields(conn, profile_id, row["ticker"])


def _set_cash(app, conn, profile_id, cash, as_of):
    """Schwab's balance, dated by SnapTrade's as-of time (local, as the column holds)."""
    stamp = (as_of.astimezone().replace(tzinfo=None) if as_of else datetime.now()).isoformat()
    conn.execute("UPDATE profiles SET cash_value = ?, cash_source = ?, cash_updated_at = ? WHERE id = ?",
                 (round(cash["schwab"], 2), SYNC_SOURCE, stamp, profile_id))
    app._rebase_distributions_since_file(conn, profile_id)


def apply(app, get_plan, chosen):
    """Write the chosen, still-valid changes. ``app`` is the app module (helpers).

    ``get_plan`` builds the plan from a fresh snapshot. It is called while the
    apply lock is held, so a second apply always compares against what the
    first one wrote. One database transaction for everything: if any write
    fails, nothing is kept. A backup of the database is taken first.
    """
    if not _APPLY_LOCK.acquire(blocking=False):
        raise SyncError("A Schwab sync is already being applied. Wait for it to finish.")
    try:
        work, skipped = resolve(get_plan(), chosen)
        if not work:
            return {"applied": [], "skipped": skipped, "backup": False, "warning": None}
        backup = app._create_import_backup(None)
        if not backup:
            raise SyncError("The database could not be backed up, so nothing was changed.")
        conn = app.get_connection()
        applied = []
        try:
            for account, rows, cash in work:
                pid = account["profile_id"]
                for row in rows:
                    if row["status"] == "changed":
                        _set_quantity(app, conn, pid, row)
                    elif row["status"] == "new":
                        _add(app, conn, pid, row)
                    elif row["status"] == "missing":
                        app._delete_profile_ticker_records(conn, pid, row["ticker"])
                    applied.append({"portfolio": account["portfolio"], "ticker": row["ticker"],
                                    "action": _ACTION_FOR_STATUS[row["status"]],
                                    "from": row["app_quantity"], "to": row["schwab_quantity"]})
                if cash:
                    _set_cash(app, conn, pid, cash, st._as_of(account["cash_as_of"]))
                    applied.append({"portfolio": account["portfolio"], "ticker": None, "action": "cash",
                                    "from": cash["app"], "to": cash["schwab"]})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        # Committed. The derived tables follow; if that fails the changes stand,
        # so say so rather than report that nothing changed.
        warning = None
        try:
            for account, _rows, _cash in work:
                app.populate_holdings(account["profile_id"])
                app.populate_dividends(account["profile_id"])
            app._auto_reconcile_owner()
        except Exception:
            app.app.logger.exception("Schwab sync: totals were not recalculated")
            warning = "The changes were saved, but totals were not recalculated. Run Refresh to update them."
        return {"applied": applied, "skipped": skipped, "backup": True, "warning": warning}
    finally:
        _APPLY_LOCK.release()
