"""Transactions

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
import sqlite3

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator




def _transfer_in_cost_per_share(txn_type, price, notes, fallback_basis):
    """Resolve the per-share cost of a '[Transfer in]' BUY.

    Shares that arrive by ACAT keep the cost basis they had at the delivering
    broker, but an activity export reports only the quantity — the row has no
    price on it. The importers therefore store price_per_share = 0 (see the
    ACATI branch in transaction_import.py), which the lot queue cannot tell
    apart from shares that genuinely cost nothing. Every later SELL consumes a
    $0 lot and books the whole proceeds as gain: JNJ's 2026-06-29 sale of
    38.3 shares recorded $9,761.21 of proceeds as $9,761.21 of profit.

    This is the transfer-*in* twin of the bug _untracked_share_basis fixes for
    transfer-outs. That guard only fires once the lot queue runs empty (see
    _consume_sell_lots_with_fallback), so it never covered a queue seeded with
    worthless lots — the queue is full, just valueless.

    The receiving broker reports the carried-over basis on the position
    itself, so the holding's own cost per share is the right substitute: same
    source, same reasoning, as the transfer-out path. Returns
    (cost_per_share, basis_unknown). A position that has since been closed
    leaves no holding row to read, so the basis can be genuinely
    unrecoverable — callers must surface that rather than invent a number.
    """
    price = float(price or 0)
    if (txn_type or "BUY").upper() != "BUY":
        return price, False
    if not _app._is_transfer_txn(notes) or price > 0:
        return price, False
    if fallback_basis and float(fallback_basis) > 0:
        return float(fallback_basis), False
    return 0.0, True


def _refresh_transaction_realized_gains(ticker, profile_id, conn):
    """Recompute realized gains from transactions without changing holdings."""
    order_by = _app._transaction_order_by(conn)
    rows = conn.execute(
        "SELECT id, transaction_type, shares, price_per_share, fees, transaction_date, notes "
        f"FROM transactions WHERE ticker = ? AND profile_id = ? ORDER BY {order_by}",
        (ticker, profile_id),
    ).fetchall()
    if not rows:
        return

    def _val(r, key, idx):
        return r[key] if isinstance(r, dict) else r[idx]

    sell_ids = [
        _val(r, "id", 0)
        for r in rows
        if (_val(r, "transaction_type", 1) or "BUY").upper() == "SELL"
    ]
    alloc_map = _app._load_lot_alloc_map(conn, sell_ids)
    untracked_basis = _untracked_share_basis(conn, ticker, profile_id)

    lots = []
    share_deficit = 0.0
    for r in rows:
        txn_id = _val(r, "id", 0)
        txn_type = (_val(r, "transaction_type", 1) or "BUY").upper()
        shares = abs(float(_val(r, "shares", 2) or 0))
        price = _val(r, "price_per_share", 3) or 0
        fees = _val(r, "fees", 4) or 0
        tdate = _val(r, "transaction_date", 5)
        notes = _val(r, "notes", 6)

        if txn_type == "BUY":
            if share_deficit > 1e-9:
                covered = min(share_deficit, shares)
                share_deficit -= covered
                shares -= covered
            price, basis_unknown = _transfer_in_cost_per_share(
                txn_type, price, notes, untracked_basis
            )
            _apply_buy_to_lots(lots, shares, price, fees, txn_id=txn_id, txn_date=tdate,
                               basis_unknown=basis_unknown)
            conn.execute("UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,))
        elif _app._is_transfer_txn(notes):
            # Shares moved accounts, not sold: still consume the lots so the
            # remaining queue is accurate for later transactions, but record
            # no realized gain/loss.
            _, sell_remaining = _consume_sell_lots(lots, shares, alloc_map.get(txn_id))
            share_deficit += sell_remaining
            conn.execute("UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,))
        else:
            sell_proceeds = (shares * price) - fees
            unknown_out = [0.0]
            cost_of_sold, sell_remaining = _consume_sell_lots_with_fallback(
                lots,
                shares,
                alloc_map.get(txn_id),
                untracked_basis,
                unknown_out=unknown_out,
            )
            share_deficit += sell_remaining
            # Shares whose basis was never recoverable make the gain unknowable.
            # Reporting proceeds-minus-zero here is what produced the phantom
            # 100%-profit sales, so record nothing instead and let the
            # transfer-basis report surface the transaction for repair.
            realized = (
                None if unknown_out[0] > 1e-9
                else round(sell_proceeds - cost_of_sold, 2)
            )
            conn.execute(
                "UPDATE transactions SET realized_gain = ? WHERE id = ?",
                (realized, txn_id),
            )


def _infer_reinvested_share_gap_basis(conn, ticker, profile_id, share_delta, holding_shares, fallback_price=0.0):
    """Infer cost for small broker-share gaps caused by unlogged DRIP buys.

    Some broker transaction exports record the cash dividend but omit the paired
    reinvestment BUY, while the positions export already includes the fractional
    shares. If the gap is small and recorded dividend cash can fund it, treat it
    as reinvested basis instead of leaving the whole original basis stale.
    """
    try:
        gap_shares = float(share_delta or 0)
        expected_shares = float(holding_shares or 0)
    except (TypeError, ValueError):
        return None
    if gap_shares <= 1e-9 or expected_shares <= 1e-9:
        return None
    if gap_shares > max(0.5, expected_shares * 0.02):
        return None

    holding = conn.execute(
        """SELECT reinvest, current_price, price_paid, broker_price_paid,
                  total_divs_received, total_cash_reinvested
           FROM all_account_info
           WHERE ticker = ? AND profile_id = ?""",
        (ticker, profile_id),
    ).fetchone()
    if not holding:
        return None
    reinvest = holding["reinvest"] if isinstance(holding, dict) else holding[0]
    if (reinvest or "").upper() != "Y":
        return None

    payment_row = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS cash FROM dividend_payments "
        "WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    payment_cash = _app._num_or_zero(payment_row["cash"] if isinstance(payment_row, dict) else payment_row[0])
    dividend_cash = max(
        payment_cash,
        _app._num_or_zero(holding["total_divs_received"] if isinstance(holding, dict) else holding[4]),
        _app._num_or_zero(holding["total_cash_reinvested"] if isinstance(holding, dict) else holding[5]),
    )
    if dividend_cash <= 1e-9:
        return None

    price = (
        _app._num_or_zero(holding["current_price"] if isinstance(holding, dict) else holding[1])
        or _app._num_or_zero(holding["broker_price_paid"] if isinstance(holding, dict) else holding[3])
        or _app._num_or_zero(holding["price_paid"] if isinstance(holding, dict) else holding[2])
        or _app._num_or_zero(fallback_price)
    )
    if price <= 1e-9:
        return None

    inferred_cost = gap_shares * price
    if inferred_cost > (dividend_cash * 1.5) + 1.0:
        return None
    return {
        "shares": gap_shares,
        "cost": inferred_cost,
        "price": price,
        "dividend_cash": dividend_cash,
    }


# Notes on the BUY that _seed_transaction_if_needed writes to stand in for a
# position that predates the ledger.
_SEED_TXN_NOTE = "Initial seed from existing holding"


def _original_basis_from_lots(conn, ticker, profile_id, rows, lots, total_shares,
                              total_cost, reset_seed_premium=False):
    """Original cost of the open lots: (price_per_share, total, seed_premium).

    Every lot the ledger holds open was bought at a real price, so what was
    originally paid for the position is simply what those lots cost — with one
    exception. The seed lot is priced from the holding's working basis at the
    moment transactions were first used, and on a broker-fed account that is
    the broker's *adjusted* figure (return of capital, wash sales) rather than
    what was paid. That difference, per seeded share, is the only part of the
    Original / Broker-adjusted split the ledger cannot reproduce. It is
    measured once, kept in original_seed_premium, and re-applied to however
    many seeded shares are still open.

    The rollup used to protect that split by freezing original_* outright,
    which also stopped the basis following the position. SLV went from 561.78
    to 599.78 shares on a $2,082.40 buy while its original cost stayed
    $42,324.51 at $75.34 — a total for shares it no longer described, beside a
    ledger reading $44,406.91 at $74.04.

    `rows` are the ledger rows in the column order the rebuild passes select
    them, and `lots` the queue left after replaying them. Read before the
    caller rewrites original_*: the premium is measured against the stored
    values. Returns a premium of None while there is no seed lot to carry one.
    """
    total_shares = float(total_shares or 0)
    if total_shares <= 1e-9:
        return 0.0, 0.0, None

    def _val(r, key, idx):
        return r[key] if isinstance(r, dict) else r[idx]

    seed_rows = [
        r for r in rows
        if (_val(r, "transaction_type", 1) or "BUY").upper() == "BUY"
        and str(_val(r, "notes", 6) or "").startswith(_SEED_TXN_NOTE)
    ]
    if not seed_rows:
        return total_cost / total_shares, total_cost, None

    holding = conn.execute(
        "SELECT original_price_paid, original_purchase_value, broker_price_paid, "
        "original_seed_premium FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    premium = _val(holding, "original_seed_premium", 3) if holding else None
    if reset_seed_premium:
        premium = 0.0
    elif premium is None:
        premium = 0.0
        seed_shares = sum(abs(float(_val(r, "shares", 2) or 0)) for r in seed_rows)
        orig_price = _val(holding, "original_price_paid", 0) if holding else None
        orig_total = _val(holding, "original_purchase_value", 1) if holding else None
        broker_price = _val(holding, "broker_price_paid", 2) if holding else None
        # Only a broker-fed account has an adjusted basis distinct from what
        # was paid. Elsewhere the ledger is the sole authority, and a seed
        # price the user has since corrected must not be second-guessed.
        if (
            seed_shares > 1e-9
            and None not in (orig_price, orig_total, broker_price)
            and _app._profile_is_positions_managed(profile_id, conn)
        ):
            seed_price = sum(
                abs(float(_val(r, "shares", 2) or 0)) * float(_val(r, "price_per_share", 3) or 0)
                + float(_val(r, "fees", 4) or 0)
                for r in seed_rows
            ) / seed_shares
            gap = float(orig_price) - seed_price
            # The stored original has to still be the pre-seed figure for the
            # gap to mean anything: priced off the broker's basis, and a total
            # that describes exactly the seeded shares.
            priced_off_broker = abs(seed_price - float(broker_price)) <= 0.005
            untouched = (
                abs(float(orig_total) - float(orig_price) * seed_shares)
                <= max(1.0, 0.006 * seed_shares)
            )
            if priced_off_broker and untouched and abs(gap) > 0.005:
                premium = gap

    seed_ids = {_val(r, "id", 0) for r in seed_rows}
    seed_open = sum(lot["shares"] for lot in lots if lot.get("id") in seed_ids)
    original_total = max(0.0, total_cost + float(premium) * seed_open)
    return original_total / total_shares, original_total, float(premium)


_BASIS_TOTALS_REPAIR_KEY = "basis_totals_follow_position_v1"
_SPECIFIC_LOT_BASIS_REPAIR_KEY = "specific_lot_original_basis_v1"


_LONE_BUY_BASIS_REPLAY_KEY = "lone_buy_basis_gain_replay_v1"


def _basis_total_is_stale(total, price, quantity, base_quantity=None):
    """True when a stored basis total no longer describes the shares held.

    A cent of rounding per share is the most a healthy row is off by. A total
    that matches base_quantity instead is the DRIP simulation at work — it adds
    reinvested shares on top of a cost that deliberately still covers only the
    shares bought — and is not stale.
    """
    if total is None or price is None:
        return False
    total, price, quantity = float(total), float(price), _app._num_or_zero(quantity)
    if abs(total - quantity * price) <= max(0.05, 0.006 * quantity):
        return False
    base_quantity = _app._num_or_zero(base_quantity)
    if base_quantity > 1e-9 and abs(total - base_quantity * price) <= max(0.05, 0.006 * base_quantity):
        return False
    return True


def _sql_timestamp(value):
    """A stored timestamp in SQLite's 'YYYY-MM-DD HH:MM:SS' form, or ''."""
    return str(value or "").replace("T", " ")[:19]


def _broker_snapshot_cutoff(holding):
    """When a broker positions file last set this holding's share count.

    Returns (date, timestamp). A holding imported before the time was recorded
    falls back to its import date from the first moment of that day, so a
    trade entered that day counts as later than the file.
    """
    snap_date = str(holding.get("broker_snapshot_date") or holding.get("import_date") or "")[:10]
    if not snap_date:
        return None, None
    snap_at = _sql_timestamp(holding.get("broker_snapshot_at")) or f"{snap_date} 00:00:00"
    return snap_date, snap_at


def _trade_is_after_broker_snapshot(txn_date, created_at, cutoff_date, cutoff_at):
    """True for a trade the broker's positions file cannot already include."""
    if not cutoff_date:
        return True
    day = str(txn_date or "")[:10]
    if not day:
        return False
    if day != cutoff_date:
        return day > cutoff_date
    # Same day as the file: new only if it was entered after the import.
    entered = _sql_timestamp(created_at)
    return bool(entered and entered > cutoff_at)


def _trades_after_broker_snapshot(conn, ticker, profile_id, cutoff_date, cutoff_at, proposed=None):
    """Net shares and costs of the trades dated after the broker's file.

    `proposed` is a trade about to be written: a new one (no id), or the new
    values of an existing one, which keeps the fields it does not name. It
    lets a sell be checked against the broker's count before it is saved;
    `proposed_after` then says whether that trade itself falls after the file.
    """
    created = "created_at" if "created_at" in _app._table_columns(conn, "transactions") else "NULL AS created_at"
    rows = [
        dict(row) for row in conn.execute(
            "SELECT id, transaction_type, transaction_date, shares, price_per_share, fees, "
            f"{created} FROM transactions WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        ).fetchall()
    ]
    if proposed is not None:
        replaced = next(
            (row for row in rows if proposed.get("id") is not None and row["id"] == proposed["id"]),
            None,
        )
        merged = {**(replaced or {}), **proposed, "_proposed": True}
        if replaced is None and not merged.get("created_at"):
            merged["created_at"] = _sql_timestamp(
                datetime.datetime.now(datetime.timezone.utc).isoformat()
            )
        rows = [row for row in rows if row is not replaced]
        rows.append(merged)
    totals = {"shares": 0.0, "buy_cost": 0.0, "sold": 0.0, "proposed_after": False}
    for row in rows:
        if not _trade_is_after_broker_snapshot(
            row.get("transaction_date"), row.get("created_at"), cutoff_date, cutoff_at,
        ):
            continue
        if row.get("_proposed"):
            totals["proposed_after"] = True
        shares = abs(_app._num_or_zero(row.get("shares")))
        if str(row.get("transaction_type") or "BUY").upper() == "SELL":
            totals["shares"] -= shares
            totals["sold"] += shares
        else:
            totals["shares"] += shares
            totals["buy_cost"] += (
                shares * _app._num_or_zero(row.get("price_per_share")) + _app._num_or_zero(row.get("fees"))
            )
    return totals


def _broker_holding_baseline(conn, ticker, profile_id):
    """Capture what a manual transaction edit must move rather than rebuild.

    In a portfolio fed by broker positions files, the file owns the share
    count (see _finalize_positions_snapshot). Rebuilding the count from the
    transaction history after a manual edit is only right when that history is
    complete. A money-market fund's history has its sweep buys but not the
    cash that left, so adding 5 shares to 71 gave 16,238. An export that starts
    after the first purchase leaves the history short, so 100 shares + 5 gave 45.

    So an edit moves the broker's count by what it changes among trades dated
    after the file. An edit to anything the file already reflects only
    corrects the history and leaves the count alone.

    Take it before the edit is written. Returns None where the history owns the
    count: a portfolio with no broker positions import, or a ticker it does not
    hold.
    """
    if not _app._profile_is_positions_managed(profile_id, conn):
        return None
    _app._ensure_basis_columns(conn)
    row = conn.execute(
        "SELECT * FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if not row:
        return None
    holding = dict(row)
    if _app._num_or_zero(holding.get("quantity")) <= 0:
        return None
    cutoff_date, cutoff_at = _broker_snapshot_cutoff(holding)
    return {
        "holding": holding,
        "cutoff_date": cutoff_date,
        "cutoff_at": cutoff_at,
        "trades": _trades_after_broker_snapshot(conn, ticker, profile_id, cutoff_date, cutoff_at),
    }


def _closed_position_baseline(conn, ticker, profile_id):
    """The broker's zero for a ticker its positions files no longer hold.

    _broker_holding_baseline covers held tickers only, so an edit to a closed
    position's history rebuilt the count from that history. A closed
    position's history is often partial or being corrected: an export window
    that misses the original buys, or a per-ticker import of them that is
    wrong (a pre-split 2 shares beside the post-split 40). Rebuilding from it
    opened a phantom holding the broker says was sold.

    So the zero is the count as of the account's latest positions file. Trades
    dated after that file move it; edits to anything before it only correct
    the history and realized gains.

    Take it before the edit is written. Returns None where the history owns the
    count: a portfolio with no broker positions import, a ticker it still
    holds, or no file date on record.
    """
    if not _app._profile_is_positions_managed(profile_id, conn):
        return None
    _app._ensure_basis_columns(conn)
    held = conn.execute(
        "SELECT quantity FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if held and _app._num_or_zero(held["quantity"] if isinstance(held, dict) else held[0]) > 0:
        return None
    # Every positions import stamps all of the account's rows, so the latest
    # stamp is the latest file.
    cutoffs = [
        _broker_snapshot_cutoff(dict(row))
        for row in conn.execute(
            "SELECT broker_snapshot_date, broker_snapshot_at, import_date "
            "FROM all_account_info WHERE profile_id = ?",
            (profile_id,),
        ).fetchall()
    ]
    cutoffs = [cutoff for cutoff in cutoffs if cutoff[0]]
    if not cutoffs:
        return None
    cutoff_date, cutoff_at = max(cutoffs)
    return {
        "holding": {
            "ticker": ticker,
            "profile_id": profile_id,
            "quantity": 0.0,
            "import_date": datetime.date.today().isoformat(),
        },
        "cutoff_date": cutoff_date,
        "cutoff_at": cutoff_at,
        "trades": _trades_after_broker_snapshot(conn, ticker, profile_id, cutoff_date, cutoff_at),
    }


def _broker_count_covers_sell(conn, ticker, profile_id, baseline, proposed):
    """True when a sell dated after the broker's file fits the broker's count.

    The history-based check refuses a sale the history cannot cover, which is
    any sale from a position whose history starts after its first purchase.
    """
    if not baseline:
        return False
    after = _trades_after_broker_snapshot(
        conn, ticker, profile_id, baseline["cutoff_date"], baseline["cutoff_at"], proposed=proposed,
    )
    if not after["proposed_after"]:
        return False
    quantity = _app._num_or_zero(baseline["holding"].get("quantity"))
    remaining = quantity + after["shares"] - baseline["trades"]["shares"]
    return remaining >= -_app._basis_share_tolerance(quantity)


def _apply_broker_holding_baseline(conn, ticker, profile_id, baseline, ledger_quantity):
    """Restore a broker-managed holding after a rollup, moved by the edit.

    When the rebuilt history matches the broker's count as moved, the
    rollup's figures stand: that is the ordinary case and it is unchanged.
    Otherwise the count and basis go back to the broker's, plus what the edit
    changed among trades dated after the file. The rollup's realized gains and
    DRIP figures come from the history and are kept either way.
    """
    holding = baseline["holding"]
    before = baseline["trades"]
    after = _trades_after_broker_snapshot(
        conn, ticker, profile_id, baseline["cutoff_date"], baseline["cutoff_at"],
    )
    old_qty = _app._num_or_zero(holding.get("quantity"))
    new_qty = old_qty + after["shares"] - before["shares"]
    tolerance = _app._basis_share_tolerance(max(old_qty, abs(new_qty)))

    row = conn.execute(
        "SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    snapshot_keep = (
        holding.get("broker_snapshot_date") or baseline["cutoff_date"],
        holding.get("broker_snapshot_at") or baseline["cutoff_at"],
        holding.get("import_date"),
    )
    if abs(_app._num_or_zero(ledger_quantity) - new_qty) <= tolerance:
        if row:
            # The rollup stamps import_date with today; the drop guard reads it
            # as the file's date, so it goes back to the file's.
            conn.execute(
                """UPDATE all_account_info
                      SET broker_snapshot_date = ?, broker_snapshot_at = ?,
                          import_date = COALESCE(?, import_date)
                    WHERE ticker = ? AND profile_id = ?""",
                (*snapshot_keep, ticker, profile_id),
            )
        return
    if new_qty <= tolerance:
        conn.execute(
            "DELETE FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )
        return
    if not row:
        # The rollup deletes a holding its history says was sold out.
        columns = list(holding.keys())
        conn.execute(
            f"INSERT INTO all_account_info ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            [holding[column] for column in columns],
        )

    old_cost = _app._num_or_zero(holding.get("purchase_value"))
    average_cost = old_cost / old_qty if old_qty > 0 else 0.0
    basis_change = (
        (after["buy_cost"] - before["buy_cost"])
        - (after["sold"] - before["sold"]) * average_cost
    )

    def moved(total):
        return round(max(0.0, _app._num_or_zero(total) + basis_change), 2)

    purchase_value = moved(old_cost)
    broker_total = moved(_app._first_not_none(holding.get("broker_purchase_value"), old_cost))
    original_total = moved(_app._first_not_none(holding.get("original_purchase_value"), old_cost))
    price = _app._num_or_zero(holding.get("current_price"))
    current_value = round(new_qty * price, 2) if price > 0 else None
    gain = round(current_value - purchase_value, 2) if current_value is not None else None
    gain_pct = round(gain / purchase_value, 6) if gain is not None and purchase_value > 0 else None
    conn.execute(
        """UPDATE all_account_info
              SET quantity = ?, base_quantity = ?,
                  price_paid = ?, purchase_value = ?,
                  broker_price_paid = ?, broker_purchase_value = ?,
                  original_price_paid = ?, original_purchase_value = ?,
                  original_seed_premium = ?,
                  purchase_date = COALESCE(?, purchase_date),
                  current_value = ?, gain_or_loss = ?,
                  gain_or_loss_percentage = ?, percent_change = ?,
                  broker_snapshot_date = ?, broker_snapshot_at = ?,
                  import_date = COALESCE(?, import_date)
            WHERE ticker = ? AND profile_id = ?""",
        (
            round(new_qty, 6), round(new_qty, 6),
            round(purchase_value / new_qty, 4), purchase_value,
            round(broker_total / new_qty, 4), broker_total,
            round(original_total / new_qty, 4), original_total,
            holding.get("original_seed_premium"),
            holding.get("purchase_date"),
            current_value, gain, gain_pct, gain_pct,
            *snapshot_keep,
            ticker, profile_id,
        ),
    )
    _app._recompute_position_income_fields(
        conn,
        profile_id,
        ticker,
        previous_quantity=old_qty,
        previous_annual_income=holding.get("estim_payment_per_year"),
    )


def _latest_trade_price(rows):
    """Price of the last BUY/SELL in `rows` (already in ledger order), or None."""
    for row in reversed(list(rows or [])):
        txn_type = str(row["transaction_type"] or "").upper()
        try:
            price = float(row["price_per_share"] or 0)
        except (TypeError, ValueError):
            price = 0.0
        if txn_type in {"BUY", "SELL"} and price > 0:
            return price
    return None


def _seed_transaction_if_needed(ticker, profile_id, conn):
    """Auto-create a seed transaction from existing all_account_info data
    when a user first uses transactions for this ticker."""
    existing = conn.execute(
        "SELECT COUNT(*) as cnt FROM transactions WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    cnt = existing["cnt"] if isinstance(existing, dict) else existing[0]
    if cnt > 0:
        return  # already has transactions

    holding = conn.execute(
        "SELECT quantity, price_paid, purchase_date FROM all_account_info "
        "WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if not holding:
        return
    qty = holding["quantity"] if isinstance(holding, dict) else holding[0]
    price = holding["price_paid"] if isinstance(holding, dict) else holding[1]
    pdate = holding["purchase_date"] if isinstance(holding, dict) else holding[2]
    if not qty:
        return
    _app.insert_equity_transaction(
        conn,
        ticker,
        profile_id,
        transaction_type="BUY",
        transaction_date=pdate,
        shares=qty,
        price_per_share=price,
        fees=0,
        notes=_SEED_TXN_NOTE,
    )
    # A premium left over from an earlier ledger (every transaction deleted,
    # then started again) belongs to a seed lot that no longer exists. Left
    # uncommitted with the seed itself, which a rejected sell still discards.
    if "original_seed_premium" in _app._table_columns(conn, "all_account_info"):
        conn.execute(
            "UPDATE all_account_info SET original_seed_premium = NULL "
            "WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )


def _consume_sell_lots(lots, sell_shares, allocations=None, unknown_out=None):
    """Consume lots for a sell and return (cost_of_sold, remaining_sell_shares).

    Pass a single-element list as `unknown_out` to learn whether any consumed
    lot carried an unestablished basis (see _apply_buy_to_lots); it is set to
    the share count taken from such lots. Callers that don't care omit it, so
    the return shape stays as it was.
    """
    cost_of_sold = 0.0
    sell_remaining = float(sell_shares or 0)
    unknown_shares = 0.0

    def _take(lot, take):
        nonlocal cost_of_sold, unknown_shares
        cost_of_sold += take * lot["cost_per_share"]
        if lot.get("basis_unknown"):
            unknown_shares += take

    if allocations:
        for alloc in allocations:
            buy_id = alloc["buy_txn_id"]
            alloc_shares = float(alloc["shares"] or 0)
            for lot in lots:
                if lot["id"] != buy_id:
                    continue
                take = min(alloc_shares, lot["shares"])
                _take(lot, take)
                lot["shares"] -= take
                sell_remaining -= take
                break
    else:
        while sell_remaining > 1e-9 and lots:
            lot = lots[0]
            if lot["shares"] <= sell_remaining + 1e-9:
                _take(lot, lot["shares"])
                sell_remaining -= lot["shares"]
                lots.pop(0)
            else:
                _take(lot, sell_remaining)
                lot["shares"] -= sell_remaining
                sell_remaining = 0

    lots[:] = [lot for lot in lots if lot["shares"] > 1e-9]
    if unknown_out is not None:
        unknown_out[0] = unknown_shares
    return cost_of_sold, max(0.0, sell_remaining)


def _untracked_share_basis(conn, ticker, profile_id):
    """Per-share cost to charge sell shares the lot queue cannot account for.

    A '[Transfer out]' consumes the whole lot queue without a matching
    '[Transfer in]' ever being recorded (broker migrations export the leg that
    leaves but not the one that arrives). Every later SELL then finds an empty
    queue, and _consume_sell_lots returns a cost of $0 — so the entire sale
    proceeds get booked as realized gain. RDGL showed +10.8% total return
    against a -58.4% price return that way: 6,000 shares sold at ~$0.14 on a
    $0.14 basis were recorded as $825.88 of pure profit.

    The broker's own cost per share on the surviving position is the best
    available basis for those shares, so charge the uncovered remainder at that
    rate instead of at zero. Failing that, a position that has only ever
    traded at one single price has that price as its basis by definition —
    see _uniform_buy_price. Returns None when neither is available, which
    preserves the old behaviour rather than inventing a number.
    """
    # Read paths call this too, and a database that has not yet been through
    # _ensure_basis_columns has only price_paid. Ask for the columns that are
    # actually there rather than letting a GET fail on a legacy schema.
    available = {r[1] for r in conn.execute("PRAGMA table_info(all_account_info)").fetchall()}
    candidates = [
        c for c in ("price_paid", "broker_price_paid", "original_price_paid")
        if c in available
    ]
    expr = None
    if candidates:
        expr = candidates[0] if len(candidates) == 1 else f"COALESCE({', '.join(candidates)})"
    if expr:
        row = conn.execute(
            f"SELECT {expr} AS basis FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        ).fetchone()
        if row:
            basis = row["basis"] if isinstance(row, dict) or hasattr(row, "keys") else row[0]
            try:
                basis = float(basis)
            except (TypeError, ValueError):
                basis = 0.0
            if basis > 0:
                return basis
    return _uniform_buy_price(conn, ticker, profile_id)


def _uniform_buy_price(conn, ticker, profile_id):
    """The single price every purchase of this position was made at, if there is one.

    A stable-NAV cash fund is the case that forces this. SPAXX is Fidelity's
    core sweep: it is always worth exactly $1.00, and the account's whole cash
    flow runs through it as buys and sells. Money also reaches the sweep by
    routes the activity export does not record as SPAXX purchases (dividends,
    trade settlements), so the ledger ends up with far more shares sold than
    bought — 4.07M against 2.45M in profile 18. The lot queue drains, the
    position is not a holding so there is no basis to fall back on, and every
    later sale books its full proceeds as capital gain: $1.85M of invented
    gains across ten money-market positions, on funds that mathematically
    cannot produce one.

    Uniform price answers it without special-casing cash. When every recorded
    trade — buys and sales alike — is at the same price, that price is the
    cost of any share the queue lost track of. Zero-priced buys are excluded
    so a transferred-in lot stays 'basis unknown' instead of resolving to free.

    The sales have to agree as well as the buys. One buy is trivially "every
    purchase at one price", and a lone 1.446-share dividend reinvestment at
    $56.25 was being used to cost 90 shares of MO that the ledger never saw
    bought, reporting a $1,323.98 loss nobody could vouch for. A security that
    sells at any other price is not stable-NAV, so what its untracked shares
    cost is unknown rather than inferable.
    """
    rows = conn.execute(
        """SELECT UPPER(COALESCE(transaction_type, 'BUY')) AS side,
                  price_per_share, notes
             FROM transactions
            WHERE ticker = ? AND profile_id = ?
              AND UPPER(COALESCE(transaction_type, 'BUY')) IN ('BUY', 'SELL')
              AND price_per_share IS NOT NULL
              AND price_per_share > 0""",
        (ticker, profile_id),
    ).fetchall()
    buy_prices, sell_prices = set(), set()
    for row in rows:
        side = row["side"] if hasattr(row, "keys") else row[0]
        raw_price = row["price_per_share"] if hasattr(row, "keys") else row[1]
        notes = row["notes"] if hasattr(row, "keys") else row[2]
        try:
            price = round(float(raw_price), 6)
        except (TypeError, ValueError):
            return None
        if side == "BUY":
            buy_prices.add(price)
        elif not _app._is_transfer_txn(notes):
            # A transfer-out is not a trade, so the value a broker happens to
            # print on it says nothing about what the security sells for.
            sell_prices.add(price)
    if len(buy_prices) != 1:
        return None
    price = next(iter(buy_prices))
    if sell_prices - {price}:
        return None
    return price if price > 0 else None


def _consume_sell_lots_with_fallback(lots, shares, allocations, fallback_cost_per_share,
                                     unknown_out=None):
    """_consume_sell_lots, but uncovered shares cost `fallback_cost_per_share`.

    Returns (cost_of_sold, sell_remaining). `sell_remaining` is still reported
    so callers keep their share-deficit bookkeeping — only the cost changes.

    Uncovered shares with no fallback to charge them at are counted into
    `unknown_out` alongside the unknown-basis lots. Their basis is missing for
    a different reason — the queue ran empty rather than filling with $0 lots —
    but the consequence is identical: costing them at zero reports the whole
    sale as profit. JNJ reached this path after a transfer-out drained its
    queue and the position was later closed, leaving no holding row to read a
    basis from, and booked $9,761.21 of proceeds as $9,761.21 of gain.
    """
    cost_of_sold, sell_remaining = _consume_sell_lots(
        lots, shares, allocations, unknown_out=unknown_out
    )
    if sell_remaining > 1e-9:
        if fallback_cost_per_share:
            cost_of_sold += sell_remaining * fallback_cost_per_share
        elif unknown_out is not None:
            unknown_out[0] = (unknown_out[0] or 0.0) + sell_remaining
    return cost_of_sold, sell_remaining


def _apply_buy_to_lots(lots, shares, price, fees, txn_id=None, txn_date=None,
                       basis_unknown=False):
    """Append a BUY lot and return its weighted cost per share.

    `basis_unknown` marks a lot whose cost could not be established at all —
    a transfer-in on a position that has since been closed, leaving no holding
    row to read the carried-over basis from. Such a lot still holds shares (so
    the queue stays share-accurate) but its $0 cost is a placeholder, not a
    fact, and any sell that consumes it must decline to report a gain rather
    than book the entire proceeds as profit.
    """
    shares = float(shares or 0)
    price = float(price or 0)
    fees = float(fees or 0)
    lot_cost = (shares * price) + fees
    cost_per = lot_cost / shares if shares else 0
    if shares > 1e-9:
        lot = {"shares": shares, "cost_per_share": cost_per}
        if txn_id is not None:
            lot["id"] = txn_id
        if txn_date is not None:
            lot["date"] = txn_date
        if basis_unknown:
            lot["basis_unknown"] = True
        lots.append(lot)
    return cost_per


def _validate_sell_quantity_available(
    conn,
    ticker,
    profile_id,
    shares,
    transaction_date=None,
    exclude_txn_id=None,
    sort_txn_id=None,
):
    """Reject a sell that would make the position negative at that point in time."""
    replay_order_expr = _app._transaction_order_expression(conn)
    rows = conn.execute(
        "SELECT id, transaction_type, transaction_date, shares, "
        f"{replay_order_expr} AS replay_order "
        "FROM transactions WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchall()

    max_id = 0
    existing_order = None
    existing_date = None
    day_max_order = 0
    events = []
    for row in rows:
        txn_id = row["id"] if isinstance(row, dict) else row[0]
        max_id = max(max_id, int(txn_id or 0))
        row_date = row["transaction_date"] if isinstance(row, dict) else row[2]
        row_order = row["replay_order"] if isinstance(row, dict) else row[4]
        if (row_date or "") == (transaction_date or ""):
            day_max_order = max(day_max_order, int(row_order or 0))
        if sort_txn_id is not None and txn_id == sort_txn_id:
            existing_order = int(row_order or txn_id or 0)
            existing_date = row_date
        if exclude_txn_id is not None and txn_id == exclude_txn_id:
            continue
        events.append({
            "id": txn_id,
            "type": ((row["transaction_type"] if isinstance(row, dict) else row[1]) or "BUY").upper(),
            "date": row_date,
            "order": int(row_order or txn_id or 0),
            "shares": abs(float((row["shares"] if isinstance(row, dict) else row[3]) or 0)),
            "proposed": False,
        })

    proposed_order = (
        existing_order
        if existing_order is not None and (existing_date or "") == (transaction_date or "")
        else day_max_order + 1
    )
    events.append({
        "id": sort_txn_id if sort_txn_id is not None else max_id + 1,
        "type": "SELL",
        "date": transaction_date,
        "order": proposed_order,
        "shares": float(shares or 0),
        "proposed": True,
    })

    events.sort(key=lambda e: (
        (e["date"] or ""), int(e["order"] or 0), int(e["id"] or 0)
    ))
    running_shares = 0.0
    seen_proposed = False
    for event in events:
        if event["type"] == "BUY":
            running_shares += event["shares"]
            continue

        if (event["proposed"] or seen_proposed) and event["shares"] - running_shares > 1e-6:
            date_label = event["date"] or "the selected date"
            raise ValueError(
                f"Cannot sell {event['shares']:.6f} shares on {date_label}; "
                f"only {max(0.0, running_shares):.6f} shares are available."
            )
        running_shares -= event["shares"]
        if event["proposed"]:
            seen_proposed = True


def _transaction_sequence_floor(rows, transaction_date=None):
    """Return the lowest running balance, optionally only during one date."""
    running_shares = 0.0
    floor = 0.0 if transaction_date is None else None
    floor_event = None
    for row in rows:
        row_date = str(row.get("transaction_date") or "")
        if transaction_date is not None and row_date > transaction_date:
            break
        if transaction_date is not None and row_date == transaction_date and floor is None:
            floor = running_shares
        txn_type = str(row.get("transaction_type") or "BUY").upper()
        shares = abs(float(row.get("shares") or 0))
        if txn_type == "BUY":
            running_shares += shares
        else:
            running_shares -= shares
        if transaction_date is not None and row_date != transaction_date:
            continue
        if floor is None or running_shares < floor:
            floor = running_shares
            floor_event = row
    return (floor if floor is not None else running_shares), floor_event


def _specific_lot_sequence_error(rows, alloc_map):
    """Return an error when reordering makes a selected BUY lot unavailable."""
    lots = []
    for row in rows:
        txn_id = int(row.get("id") or 0)
        txn_type = str(row.get("transaction_type") or "BUY").upper()
        shares = abs(float(row.get("shares") or 0))
        if txn_type == "BUY":
            lots.append({"id": txn_id, "shares": shares})
            continue

        allocations = alloc_map.get(txn_id) or []
        if allocations:
            for alloc in allocations:
                buy_id = int(alloc["buy_txn_id"])
                alloc_shares = float(alloc["shares"] or 0)
                lot = next((item for item in lots if item["id"] == buy_id), None)
                if lot is None or alloc_shares - lot["shares"] > 1e-6:
                    return (
                        f"SELL transaction {txn_id} uses specific BUY lot {buy_id}, "
                        "so that BUY must remain above the sale with enough shares available."
                    )
                lot["shares"] -= alloc_shares
        else:
            remaining = shares
            while remaining > 1e-9 and lots:
                lot = lots[0]
                take = min(remaining, lot["shares"])
                lot["shares"] -= take
                remaining -= take
                if lot["shares"] <= 1e-9:
                    lots.pop(0)
        lots[:] = [lot for lot in lots if lot["shares"] > 1e-9]
    return None


def _get_open_lots(conn, ticker, profile_ids, exclude_txn_id=None):
    """Return open BUY lots for a ticker after applying sells and allocations."""
    placeholders = ",".join("?" * len(profile_ids))
    order_by = _app._transaction_order_by(conn)
    rows = conn.execute(
        f"SELECT id, transaction_type, shares, price_per_share, fees, transaction_date "
        f"FROM transactions WHERE ticker = ? AND profile_id IN ({placeholders}) "
        f"ORDER BY {order_by}",
        [ticker] + profile_ids,
    ).fetchall()

    sell_ids = []
    for row in rows:
        txn_id = row["id"] if isinstance(row, dict) else row[0]
        txn_type = ((row["transaction_type"] if isinstance(row, dict) else row[1]) or "BUY").upper()
        if txn_id == exclude_txn_id:
            continue
        if txn_type == "SELL":
            sell_ids.append(txn_id)
    alloc_map = _app._load_lot_alloc_map(conn, sell_ids)

    lots = []
    share_deficit = 0.0
    for row in rows:
        txn_id = row["id"] if isinstance(row, dict) else row[0]
        if txn_id == exclude_txn_id:
            continue

        txn_type = ((row["transaction_type"] if isinstance(row, dict) else row[1]) or "BUY").upper()
        shares = abs(float((row["shares"] if isinstance(row, dict) else row[2]) or 0))
        price = float((row["price_per_share"] if isinstance(row, dict) else row[3]) or 0)
        fees = float((row["fees"] if isinstance(row, dict) else row[4]) or 0)
        txn_date = row["transaction_date"] if isinstance(row, dict) else row[5]

        if txn_type == "BUY":
            if share_deficit > 1e-9:
                covered = min(share_deficit, shares)
                share_deficit -= covered
                shares -= covered
            cost_per = _apply_buy_to_lots(lots, shares, price, fees, txn_id=txn_id, txn_date=txn_date)
            if shares > 1e-9:
                lots[-1]["price_per_share"] = price
                lots[-1]["cost_per_share"] = cost_per
                lots[-1]["fees"] = fees
                lots[-1]["transaction_date"] = txn_date
        else:
            _, sell_remaining = _consume_sell_lots(lots, shares, alloc_map.get(txn_id))
            share_deficit += sell_remaining

    result = []
    for lot in lots:
        if lot["shares"] <= 1e-9:
            continue
        result.append({
            "id": lot["id"],
            "shares_remaining": round(lot["shares"], 6),
            "price_per_share": lot["price_per_share"],
            "cost_per_share": round(lot["cost_per_share"], 4),
            "fees": lot["fees"],
            "transaction_date": lot["transaction_date"],
        })
    return result


def _normalize_lot_allocations(conn, ticker, profile_id, shares, lot_allocations, exclude_txn_id=None):
    """Validate specific-lot allocations and return a clean list."""
    if not lot_allocations:
        return []

    try:
        shares = float(shares or 0)
    except (TypeError, ValueError):
        raise ValueError("Shares is required")

    open_lots = _get_open_lots(conn, ticker, [profile_id], exclude_txn_id=exclude_txn_id)
    available_by_id = {lot["id"]: float(lot["shares_remaining"] or 0) for lot in open_lots}
    cleaned = {}

    for alloc in lot_allocations:
        try:
            buy_id = int(alloc["buy_txn_id"])
            alloc_shares = float(alloc["shares"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Each lot allocation must include buy_txn_id and shares")

        if alloc_shares <= 0:
            continue
        if buy_id not in available_by_id:
            raise ValueError("One or more selected lots are no longer available")
        cleaned[buy_id] = cleaned.get(buy_id, 0.0) + alloc_shares

    if not cleaned:
        raise ValueError("Specific-lot mode requires at least one lot allocation")

    for buy_id, alloc_shares in cleaned.items():
        available = available_by_id[buy_id]
        if alloc_shares - available > 1e-6:
            raise ValueError(
                f"Allocated shares exceed what is available for lot {buy_id} "
                f"({alloc_shares:.6f} > {available:.6f})"
            )

    total_alloc = sum(cleaned.values())
    if abs(total_alloc - shares) > 1e-6:
        raise ValueError(
            f"Specific-lot allocations must add up to shares sold "
            f"({total_alloc:.6f} allocated vs {shares:.6f} entered)"
        )

    return [
        {"buy_txn_id": buy_id, "shares": round(alloc_shares, 6)}
        for buy_id, alloc_shares in cleaned.items()
    ]


def _annotate_transaction_rows(rows, alloc_map, fallback_basis=None):
    """Attach lot metadata and running position/cost info to transaction rows.

    `fallback_basis` is the holding's own cost per share, used to price
    transfer-in rows that arrived without one so the running average cost
    shown on the holdings screen matches what the rollup computed.
    """
    annotated = []
    lots = []
    share_deficit = 0.0

    for row in rows:
        txn = dict(row) if isinstance(row, dict) else dict(zip(row.keys(), row))
        txn_id = txn["id"]
        txn_type = (txn.get("transaction_type") or "BUY").upper()
        shares = abs(float(txn.get("shares") or 0))
        price = float(txn.get("price_per_share") or 0)
        fees = float(txn.get("fees") or 0)
        txn["shares"] = shares

        txn_allocs = alloc_map.get(txn_id, [])
        txn["lot_allocations"] = [
            {"buy_txn_id": alloc["buy_txn_id"], "shares": round(float(alloc["shares"] or 0), 6)}
            for alloc in txn_allocs
        ]
        txn["cost_basis_method"] = "SPECIFIC" if txn_allocs else "FIFO"

        if txn_type == "BUY":
            if share_deficit > 1e-9:
                covered = min(share_deficit, shares)
                share_deficit -= covered
                shares -= covered
            price, basis_unknown = _transfer_in_cost_per_share(
                txn_type, price, txn.get("notes"), fallback_basis
            )
            txn["basis_unknown"] = basis_unknown
            if basis_unknown:
                txn["basis_note"] = (
                    "Transferred in without a cost basis. Enter the original "
                    "cost per share so gains on these shares can be calculated."
                )
            _apply_buy_to_lots(lots, shares, price, fees, txn_id=txn_id,
                               basis_unknown=basis_unknown)
        else:
            _, sell_remaining = _consume_sell_lots(lots, shares, txn_allocs)
            share_deficit += sell_remaining

        total_shares = sum(lot["shares"] for lot in lots) - share_deficit
        total_cost = sum(lot["shares"] * lot["cost_per_share"] for lot in lots)
        avg_cost = total_cost / total_shares if total_shares else 0
        txn["position_after"] = round(total_shares, 6)
        txn["total_cost_after"] = round(total_cost, 2)
        txn["avg_cost_after"] = round(avg_cost, 4) if total_shares else 0
        annotated.append(txn)

    remaining_by_id = {
        lot["id"]: float(lot["shares"])
        for lot in lots
        if lot.get("id") is not None and float(lot.get("shares") or 0) > 1e-9
    }
    for txn in annotated:
        if (txn.get("transaction_type") or "BUY").upper() == "BUY":
            txn["shares_remaining"] = round(remaining_by_id.get(txn["id"], 0.0), 6)
        else:
            txn["shares_remaining"] = None

    return annotated


@_route("/api/holdings/<ticker>/open-lots", methods=["GET"])
def open_lots(ticker):
    """Return open (unsold) BUY lots for a ticker, computed via FIFO of existing sells."""
    is_agg, pids = _app.get_profile_filter()
    ticker = ticker.upper()
    conn = _app.get_connection()
    exclude_txn_id = request.args.get("exclude_txn_id", type=int)
    result = _get_open_lots(conn, ticker, pids, exclude_txn_id=exclude_txn_id)
    conn.close()
    return jsonify(result)


def _scan_cost_basis_gaps(conn, profile_ids):
    """Find transferred-in lots and report whether their basis is recoverable.

    A '[Transfer in]' row stores price_per_share = 0 because the broker's
    activity export has no price on it. Where the position is still open the
    carried-over basis can be read off the holding; where it has since been
    closed there is nothing left to read and the user has to supply the
    number. Returns both groups plus the sells that consumed them.

    `targets` is every position holding a sell, because no static condition
    reliably identifies which ones need the replay. A transfer-out drains the
    lot queue; so does a cash sweep recording more shares sold than bought
    (money reaches SPAXX by routes the activity export never files as a
    purchase); and so does a sell merely dated ahead of the buy that covers
    it, on a position whose totals balance perfectly. Only replaying tells you.
    That is safe to do broadly: _refresh_transaction_realized_gains recomputes
    realized_gain from the ledger and touches nothing else, which is exactly
    what every transaction edit already triggers.
    """
    ids = list(dict.fromkeys(int(p) for p in (profile_ids or []) if p is not None))
    if not ids:
        return {"resolved": [], "unresolved": [], "affected_sells": [], "targets": []}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT id, ticker, profile_id, transaction_date, shares, notes
              FROM transactions
             WHERE profile_id IN ({placeholders})
               AND UPPER(COALESCE(transaction_type, 'BUY')) = 'BUY'
               AND COALESCE(price_per_share, 0) <= 0
               AND INSTR(LOWER(COALESCE(notes, '')), '[transfer') > 0
             ORDER BY ticker, transaction_date, {_app._transaction_order_expression(conn)}, id""",
        ids,
    ).fetchall()

    resolved, unresolved, affected = [], [], []
    for r in rows:
        row = dict(r)
        basis = _untracked_share_basis(conn, row["ticker"], row["profile_id"])
        entry = {
            "transaction_id": row["id"],
            "ticker": row["ticker"],
            "profile_id": row["profile_id"],
            "transfer_date": row["transaction_date"],
            "shares": round(float(row["shares"] or 0), 6),
            "notes": row["notes"],
            "resolved_basis": round(float(basis), 4) if basis else None,
        }
        if basis:
            resolved.append(entry)
            continue
        unresolved.append(entry)
        for s in conn.execute(
            f"""SELECT id, transaction_date, shares, price_per_share, realized_gain
                 FROM transactions
                WHERE ticker = ? AND profile_id = ?
                  AND UPPER(COALESCE(transaction_type, '')) = 'SELL'
                  AND INSTR(LOWER(COALESCE(notes, '')), '[transfer') = 0
                  AND transaction_date >= ?
                ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
            (row["ticker"], row["profile_id"], row["transaction_date"] or ""),
        ).fetchall():
            sell = dict(s)
            affected.append({
                "transaction_id": sell["id"],
                "ticker": row["ticker"],
                "profile_id": row["profile_id"],
                "sell_date": sell["transaction_date"],
                "shares": round(float(sell["shares"] or 0), 6),
                "proceeds": round(
                    float(sell["shares"] or 0) * float(sell["price_per_share"] or 0), 2
                ),
                "realized_gain": sell["realized_gain"],
            })

    targets = [
        (r["ticker"], r["profile_id"])
        for r in conn.execute(
            f"""SELECT DISTINCT ticker, profile_id FROM transactions
                 WHERE profile_id IN ({placeholders})
                   AND UPPER(COALESCE(transaction_type, 'BUY')) = 'SELL'
                 ORDER BY ticker, profile_id""",
            ids,
        ).fetchall()
    ]
    return {
        "resolved": resolved,
        "unresolved": unresolved,
        "affected_sells": affected,
        "targets": targets,
    }


def _positions_needing_basis(conn, profile_ids):
    """List ticker/account pairs whose sells report no gain, worst first.

    These are almost always closed positions, so they have no holdings row to
    click; the caller needs this list to offer a way in at all.
    """
    ids = list(dict.fromkeys(int(p) for p in (profile_ids or []) if p is not None))
    if not ids:
        return []
    placeholders = ",".join("?" * len(ids))
    labels = _app._load_profile_name_map(conn, ids)
    return [
        {
            "ticker": r["ticker"],
            "profile_id": r["profile_id"],
            "profile_name": labels.get(int(r["profile_id"])),
            "unpriced_sells": r["n"],
            "unpriced_proceeds": round(float(r["proceeds"] or 0), 2),
        }
        for r in conn.execute(
            f"""SELECT ticker, profile_id, COUNT(*) AS n,
                       COALESCE(SUM(ABS(shares) * COALESCE(price_per_share,0)), 0) AS proceeds
                  FROM transactions
                 WHERE profile_id IN ({placeholders})
                   AND UPPER(COALESCE(transaction_type,'')) = 'SELL'
                   AND realized_gain IS NULL
                   AND INSTR(LOWER(COALESCE(notes,'')), '[transfer') = 0
                 GROUP BY ticker, profile_id
                 ORDER BY proceeds DESC""",
            ids,
        ).fetchall()
    ]


def _count_unpriced_sells(conn, profile_ids):
    """Count sells carrying no realized gain because no basis could be found."""
    ids = list(dict.fromkeys(int(p) for p in (profile_ids or []) if p is not None))
    if not ids:
        return 0
    placeholders = ",".join("?" * len(ids))
    return conn.execute(
        f"""SELECT COUNT(*) AS n FROM transactions
             WHERE profile_id IN ({placeholders})
               AND UPPER(COALESCE(transaction_type, '')) = 'SELL'
               AND realized_gain IS NULL
               AND INSTR(LOWER(COALESCE(notes, '')), '[transfer') = 0""",
        ids,
    ).fetchone()["n"]


@_route("/api/transactions/cost-basis-report", methods=["GET"])
def cost_basis_report():
    """Report positions whose realized gains rest on a missing cost basis.

    'resolved' transfer-in lots are priced automatically from the position's
    own basis. 'unresolved' ones belong to closed positions with no basis left
    to read; their sells report no gain until a cost per share is entered by
    hand. 'targets' additionally covers positions whose lot queue runs dry —
    transfers out, and cash sweeps that record more shares sold than bought.
    """
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        read_pids, _ = _app._get_transaction_read_scope(conn, is_agg, pids)
        report = _scan_cost_basis_gaps(conn, read_pids)
        # What still looks wrong right now, so a caller can tell an outstanding
        # repair from one that has already been run. `targets` cannot: it lists
        # every position with a sell whether or not anything is amiss.
        full_proceeds = _app._count_full_proceeds_sells(conn, read_pids)
    finally:
        conn.close()
    report["full_proceeds_sells"] = full_proceeds
    report["counts"] = {
        "resolved": len(report["resolved"]),
        "unresolved": len(report["unresolved"]),
        "affected_sells": len(report["affected_sells"]),
        "full_proceeds_sells": full_proceeds["count"],
        "positions_to_replay": len(report["targets"]),
    }
    return jsonify(report)


@_route("/api/transactions/repair-cost-basis", methods=["POST"])
def repair_cost_basis():
    """Recompute realized gains for positions whose basis went missing.

    Existing databases carry gains computed when transferred-in lots were
    priced at $0, and when a drained lot queue left sold shares costing
    nothing — both of which booked whole sale proceeds as profit. This replays
    the realized gain for those positions with the recovered basis applied. It
    rewrites transactions.realized_gain only — holdings, quantities and lot
    allocations are left alone — so it is safe to run repeatedly.
    """
    is_agg, pids = _app.get_profile_filter()
    backup_path = _app._create_import_backup()
    conn = _app.get_connection()
    try:
        read_pids, _ = _app._get_transaction_read_scope(conn, is_agg, pids)
        report = _scan_cost_basis_gaps(conn, read_pids)
        # Measured before the replay so the caller can report what actually
        # changed rather than asserting that something did.
        before = _app._count_full_proceeds_sells(conn, read_pids)
        unpriced_before = _count_unpriced_sells(conn, read_pids)
        targets = report["targets"]
        for ticker, profile_id in targets:
            _refresh_transaction_realized_gains(ticker, profile_id, conn)
        conn.commit()
        after = _app._count_full_proceeds_sells(conn, read_pids)
        # Count what the replay could not price, so the caller knows how much
        # still needs a basis entered by hand rather than assuming it is done.
        unpriced = _count_unpriced_sells(conn, read_pids)
        needs_basis = _positions_needing_basis(conn, read_pids)
    finally:
        conn.close()
    return jsonify({
        "repaired_positions": len(targets),
        "tickers": sorted({t for t, _ in targets}),
        "sells_still_unpriced": unpriced,
        "transfer_lots_needing_basis": len(report["unresolved"]),
        "unresolved": report["unresolved"],
        "backup": os.path.basename(backup_path) if backup_path else None,
        # _create_import_backup swallows its own failures and returns None, so
        # say so outright. The replay is recoverable from the ledger either way,
        # but the caller should not be told a backup exists when none does.
        "backup_failed": backup_path is None,
        "corrected_sells": max(0, before["count"] - after["count"]),
        "full_proceeds_sells_before": before["count"],
        "full_proceeds_sells_after": after["count"],
        # A sale the replay could not price goes from a number to a blank. That
        # is the visible change users will actually notice, so report it rather
        # than only the corrections.
        "sells_newly_unpriced": max(0, unpriced - unpriced_before),
        "positions_needing_basis": needs_basis,
        "corrected_proceeds": round(
            max(0.0, before["proceeds"] - after["proceeds"]), 2
        ),
    })


def _transaction_event_sort_key(event):
    """Chronological ordering shared by ticker and full-ledger views."""
    type_order = {"BUY": 0, "DIVIDEND": 1, "SELL": 2}
    event_type = str(event.get("transaction_type") or "BUY").upper()
    try:
        same_day_order = int(event.get("sort_order") or 0)
    except (TypeError, ValueError):
        same_day_order = 0
    return (
        str(event.get("transaction_date") or ""),
        same_day_order,
        type_order.get(event_type, 3),
        str(event.get("created_at") or ""),
        str(event.get("id") or ""),
    )


def _dividend_transaction_events(conn, profile_ids, ticker=None):
    """Expose actual dividend payments in the transaction-history shape.

    Dividend payments intentionally live in their own table because they do
    not change share count or cost basis.  The holdings history UI previously
    queried only ``transactions``, which made valid imported DIVIDEND rows look
    as though the importer had dropped them.
    """
    ids = list(dict.fromkeys(int(pid) for pid in profile_ids if pid is not None))
    if not ids:
        return []
    placeholders = ",".join("?" * len(ids))
    columns = _app._table_columns(conn, "dividend_payments")
    created_at_expr = "created_at" if "created_at" in columns else "NULL"
    payment_metadata_sql = _app._distribution_payment_metadata_select(conn)
    query = (
        "SELECT id, ticker, profile_id, payment_date, amount, source, notes, "
        f"{created_at_expr} AS created_at, {payment_metadata_sql} "
        "FROM dividend_payments "
        f"WHERE profile_id IN ({placeholders}) "
        "AND LOWER(COALESCE(source, '')) != 'refresh_estimate'"
    )
    params = list(ids)
    if ticker:
        query += " AND UPPER(ticker) = ?"
        params.append(str(ticker).upper())
    query += " ORDER BY payment_date, id"

    events = []
    for row in conn.execute(query, params).fetchall():
        item = dict(row) if hasattr(row, "keys") else {
            "id": row[0], "ticker": row[1], "profile_id": row[2],
            "payment_date": row[3], "amount": row[4], "source": row[5],
            "notes": row[6], "created_at": row[7], "ex_date": row[8],
            "coverage_start_date": row[9], "coverage_end_date": row[10],
        }
        payment_id = item.get("id")
        events.append({
            "id": f"dividend-{payment_id}",
            "dividend_payment_id": payment_id,
            "record_type": "dividend",
            "ticker": str(item.get("ticker") or "").upper(),
            "profile_id": item.get("profile_id"),
            "transaction_type": "DIVIDEND",
            "transaction_date": item.get("payment_date"),
            "ex_date": item.get("ex_date"),
            "shares": None,
            "price_per_share": None,
            "fees": None,
            "realized_gain": None,
            "dividend_amount": float(item.get("amount") or 0),
            "source": item.get("source"),
            "notes": item.get("notes") or "",
            "created_at": item.get("created_at"),
            "lot_allocations": [],
            "shares_remaining": None,
            "position_after": None,
            "avg_cost_after": None,
            "total_cost_after": None,
        })
    return events


# A sale that leaves less than this many shares has closed the position. Broker
# exports round fractional DRIP shares to three places, so a sold-out position
# can replay to a few ten-thousandths of a share rather than to zero.
_ROUND_TRIP_CLOSED_TOLERANCE = 1e-3

# Unsold shares the account no longer holds, above which the ledger is missing
# the sale (or transfer out) that closed the position. Smaller remainders are
# DRIP rounding on a position that really was sold out.
_MISSING_SALE_MIN_SHARES = 0.01


def _lot_key(profile_id, ticker):
    """(account, symbol) with a renamed or CUSIP-exported ticker under its
    current symbol (market_symbols' accounting aliases), so a position bought
    under its old ticker and held under its new one is one position."""
    return (int(profile_id or 1), _app._accounting_symbol_for_ticker(str(ticker or "").upper()))


def _mark_closed_position_events(equity_events, dividend_events, current_positions):
    """Set ``closed_position`` on every ledger event, one round trip at a time.

    A ticker that was sold out and bought back later has two histories: the
    trades up to the sale that emptied the position are finished business, and
    only the trades since belong to what is held now. Asking merely whether the
    ticker is held today labelled all of them Open, so a position closed a year
    before its repurchase never showed as closed.

    ``equity_events`` must be in replay order (oldest first) per account and
    ticker. A dividend belongs to the round trip that was open, or most
    recently open, on its payment date -- the last distribution of a sold-out
    position usually pays after the sale.

    A last round trip that still has shares the account does not hold is not
    a closed position: nothing in the ledger sold them. Calling it closed hid
    it everywhere -- no holding, since the account doesn't hold it, and no
    realized gain, since there is no sale. Its events get ``missing_sale``
    instead, and the positions come back as a list of
    ``{profile_id, ticker, shares}``.
    """
    current_positions = {_lot_key(pid, ticker) for pid, ticker in current_positions}
    grouped = {}
    for event in equity_events:
        key = _lot_key(event.get("profile_id"), event.get("ticker"))
        grouped.setdefault(key, []).append(event)

    missing_sales = []
    # (profile, ticker) -> [(first trade date, closed?, missing sale?)] oldest first
    round_trips = {}
    for key, rows in grouped.items():
        held_now = key in current_positions
        trips = []
        current = []
        running = 0.0
        deficit = 0.0
        for event in rows:
            txn_type = str(event.get("transaction_type") or "BUY").upper()
            shares = abs(float(event.get("shares") or 0))
            current.append(event)
            if txn_type == "BUY":
                covered = min(deficit, shares)
                deficit -= covered
                running += shares - covered
                continue
            running -= shares
            if running < -_ROUND_TRIP_CLOSED_TOLERANCE:
                # More sold than the ledger ever bought: the opening shares are
                # missing, so the count proves nothing about being sold out.
                deficit += -running
                running = 0.0
                continue
            if running <= _ROUND_TRIP_CLOSED_TOLERANCE and deficit <= 1e-9:
                running = 0.0
                trips.append((current, True, False))
                current = []
        if current:
            # Whatever follows the last full exit is the live position, unless
            # the account no longer holds the ticker at all -- and then it is
            # closed only if a sale emptied it.
            missing_sale = not held_now and running >= _MISSING_SALE_MIN_SHARES
            trips.append((current, not held_now and not missing_sale, missing_sale))
            if missing_sale:
                missing_sales.append({
                    "profile_id": key[0],
                    "ticker": key[1],
                    "shares": round(running, 6),
                })
        round_trips[key] = []
        for trip_events, closed, missing_sale in trips:
            for event in trip_events:
                event["closed_position"] = closed
                event["missing_sale"] = missing_sale
            round_trips[key].append(
                (str(trip_events[0].get("transaction_date") or ""), closed, missing_sale)
            )

    for event in dividend_events:
        key = _lot_key(event.get("profile_id"), event.get("ticker"))
        trips = round_trips.get(key)
        if not trips:
            event["closed_position"] = key not in current_positions
            event["missing_sale"] = False
            continue
        paid = str(event.get("transaction_date") or "")
        _, closed, missing_sale = trips[0]
        for started, trip_closed, trip_missing_sale in trips:
            if started and paid and started > paid:
                break
            closed, missing_sale = trip_closed, trip_missing_sale
        event["closed_position"] = closed
        event["missing_sale"] = missing_sale
    return missing_sales


def _current_position_keys(conn, profile_ids):
    """``{(profile_id, TICKER)}`` the accounts hold shares of right now."""
    if not profile_ids:
        return set()
    placeholders = ",".join("?" * len(profile_ids))
    return {
        (int(row["profile_id"]), str(row["ticker"] or "").upper())
        for row in conn.execute(
            "SELECT profile_id, ticker FROM all_account_info "
            f"WHERE profile_id IN ({placeholders}) AND quantity > 0",
            list(profile_ids),
        ).fetchall()
    }


@_route("/api/transactions/history", methods=["GET"])
def transaction_history():
    """Return every saved buy, sell, and actual dividend in the active scope.

    This ledger deliberately includes tickers with no current holding so a
    closed position does not disappear from the only place users inspect their
    imported transaction history.
    """
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        equity_pids, include_account_note = _app._get_transaction_read_scope(conn, is_agg, pids)
        equity_placeholders = ",".join("?" * len(equity_pids))
        ticker_filter = str(request.args.get("ticker") or "").strip().upper()
        equity_query = (
            "SELECT * FROM transactions "
            f"WHERE profile_id IN ({equity_placeholders})"
        )
        equity_params = list(equity_pids)
        if ticker_filter:
            equity_query += " AND UPPER(ticker) = ?"
            equity_params.append(ticker_filter)
        equity_query += f" ORDER BY {_app._transaction_order_by(conn)}"
        equity_rows = conn.execute(equity_query, equity_params).fetchall()
        equity_events = []
        for row in equity_rows:
            event = dict(row) if hasattr(row, "keys") else dict(zip(row.keys(), row))
            transaction_id = event.get("id")
            event["id"] = f"transaction-{transaction_id}"
            event["transaction_id"] = transaction_id
            event["record_type"] = "equity"
            event["dividend_amount"] = None
            equity_events.append(event)

        dividend_pids = _app._dividend_payment_profile_ids_for_read(conn, equity_pids)
        dividend_events = _dividend_transaction_events(
            conn, dividend_pids, ticker=ticker_filter or None,
        )
        all_pids = list(dict.fromkeys([*equity_pids, *dividend_pids]))
        current_positions = _current_position_keys(conn, all_pids)

        events = [*equity_events, *dividend_events]
        missing_sales = _mark_closed_position_events(
            equity_events, dividend_events, current_positions,
        )

        # The full ledger has an Account column even for a single-account view.
        # ``include_account_note`` controls whether that label is also prefixed
        # to Notes; it should not suppress the structured account name.
        profile_names = _app._load_profile_name_map(conn, all_pids)
        for item in missing_sales:
            item["account"] = profile_names.get(item["profile_id"]) or f"Account {item['profile_id']}"
        events = _app._add_transaction_source_notes(events, profile_names, include_account_note)
        events.sort(key=_transaction_event_sort_key, reverse=True)
        summary = {
            "transactions": len(events),
            "buys": sum(1 for event in events if event.get("transaction_type") == "BUY"),
            "sells": sum(1 for event in events if event.get("transaction_type") == "SELL"),
            "dividends": sum(1 for event in events if event.get("transaction_type") == "DIVIDEND"),
            "closed_position_events": sum(1 for event in events if event.get("closed_position")),
            "missing_sale_events": sum(1 for event in events if event.get("missing_sale")),
            "tickers": len({event.get("ticker") for event in events if event.get("ticker")}),
        }
        return jsonify({"events": events, "summary": summary, "missing_sales": missing_sales})
    finally:
        conn.close()


@_route("/api/holdings/<ticker>/transactions", methods=["GET"])
def list_transactions(ticker):
    """List equity lots for a ticker and optionally its dividend payments."""
    is_agg, pids = _app.get_profile_filter()
    ticker = ticker.upper()
    conn = _app.get_connection()
    read_pids, include_account_note = _app._get_transaction_read_scope(conn, is_agg, pids)
    placeholders = ",".join("?" * len(read_pids))
    order_by = _app._transaction_order_by(conn)
    rows = conn.execute(
        f"SELECT * FROM transactions WHERE ticker = ? AND profile_id IN ({placeholders}) ORDER BY {order_by}",
        [ticker] + read_pids,
    ).fetchall()
    sell_ids = [
        row["id"] if isinstance(row, dict) else row[0]
        for row in rows
        if ((row["transaction_type"] if hasattr(row, "keys") else row[1]) or "BUY").upper() == "SELL"
    ]
    alloc_map = _app._load_lot_alloc_map(conn, sell_ids)
    fallback_basis = _untracked_share_basis(conn, ticker, read_pids[0]) if read_pids else None
    transactions = _annotate_transaction_rows(rows, alloc_map, fallback_basis)
    profile_ids_for_names = list(read_pids)
    include_dividends = str(request.args.get("include_dividends") or "").strip().lower() in {
        "1", "true", "yes", "on",
    }
    if include_dividends:
        dividend_pids = _app._dividend_payment_profile_ids_for_read(conn, read_pids)
        transactions.extend(_dividend_transaction_events(conn, dividend_pids, ticker=ticker))
        profile_ids_for_names.extend(dividend_pids)
        transactions.sort(key=_transaction_event_sort_key)
    profile_names = (
        _app._load_profile_name_map(conn, profile_ids_for_names) if include_account_note else {}
    )
    conn.close()
    return jsonify(_app._add_transaction_source_notes(transactions, profile_names, include_account_note))


@_route("/api/holdings/<ticker>/transaction-accounts", methods=["GET"])
@_route("/api/transaction-accounts", methods=["GET"])
def transaction_accounts(ticker=None):
    """Offer explicit source accounts when adding from an Owner/aggregate ledger.

    The ticker plays no part; the bare route serves Transaction History's Add
    Trade, which asks for the account before the ticker is settled.
    """
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        read_pids, _ = _app._get_transaction_read_scope(conn, is_agg, pids)
        # Owner is a synthesized view while it has source accounts.
        source_pids = _app._dividend_payment_profile_ids_for_read(conn, read_pids)
        names = _app._load_profile_name_map(conn, source_pids)
        return jsonify([{"id": pid, "name": name} for pid, name in names.items()])
    finally:
        conn.close()


def _refresh_edited_dividend_totals(conn, ticker, profile_id):
    """Rebuild this holding's actual cash totals without changing its share lots."""
    holding = conn.execute(
        "SELECT purchase_date, purchase_value FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if not holding:
        return
    purchased = _app._date_from_value(holding["purchase_date"])
    today = datetime.date.today()
    payments = conn.execute(
        "SELECT payment_date, amount, source FROM dividend_payments WHERE ticker = ? AND profile_id = ? "
        "AND LOWER(COALESCE(source, '')) != 'refresh_estimate' ORDER BY payment_date, id",
        (ticker, profile_id),
    ).fetchall()
    dated = [(date, float(row["amount"] or 0), row["source"]) for row in payments
             if (date := _app._date_from_value(row["payment_date"])) is not None
             and date <= today and (purchased is None or date >= purchased)]
    total = sum(amount for _, amount, _ in dated)
    ytd = sum(amount for date, amount, _ in dated if date.year == today.year)
    month = sum(amount for date, amount, _ in dated if (date.year, date.month) == (today.year, today.month))
    sources = {_app._normalise_dividend_payment_source(source) for _, _, source in dated}
    source = next(iter(sources)) if len(sources) == 1 else "mixed" if sources else "none"
    conn.execute(
        "UPDATE all_account_info SET total_divs_received = ?, ytd_divs = ?, current_month_income = ?, "
        "dividend_paid = ?, paid_for_itself = ?, dividend_actuals_source = ? WHERE ticker = ? AND profile_id = ?",
        (total, ytd, month, dated[-1][1] if dated else 0,
         total / float(holding["purchase_value"]) if float(holding["purchase_value"] or 0) > 0 else 0,
         source, ticker, profile_id),
    )
    source_ids = _app._get_owner_source_profile_ids(conn)
    if profile_id in source_ids:
        _app._sync_owner_dividend_actuals_from_sources(conn, source_ids)


@_route("/api/holdings/<ticker>/dividend-payments", methods=["POST"])
@_route("/api/holdings/<ticker>/dividend-payments/<int:payment_id>", methods=["PUT", "DELETE"])
def mutate_dividend_payment(ticker, payment_id=None):
    """CRUD for actual cash payments, separate from share-changing transactions."""
    is_agg, pids = _app.get_profile_filter()
    if is_agg or len(pids) != 1:
        return jsonify({"error": "Choose a source account to change a dividend payment"}), 400
    ticker = ticker.upper()
    profile_id = pids[0]
    data = request.get_json(silent=True) or {}
    if request.method != "DELETE":
        payment_date = data.get("payment_date")
        date_error = _transaction_date_error(payment_date)
        if not payment_date or date_error:
            return jsonify({"error": date_error or "Payment date is required"}), 400
        try:
            amount = float(data.get("amount"))
        except (TypeError, ValueError):
            amount = float("nan")
        if not math.isfinite(amount) or amount < 0:
            return jsonify({"error": "Cash amount must be a finite, non-negative number"}), 400
        if data.get("notes") is not None and not isinstance(data["notes"], str):
            return jsonify({"error": "Notes must be text"}), 400
        ex_date = data.get("ex_date") or None
        ex_date_error = _transaction_date_error(ex_date) if ex_date else None
        if ex_date_error:
            return jsonify({"error": f"Ex-dividend date: {ex_date_error}"}), 400
    conn = _app.get_connection()
    try:
        if payment_id is not None:
            existing = conn.execute(
                "SELECT id, source FROM dividend_payments WHERE id = ? AND ticker = ? AND profile_id = ? "
                "AND LOWER(COALESCE(source, '')) != 'refresh_estimate'",
                (payment_id, ticker, profile_id),
            ).fetchone()
            if not existing:
                return jsonify({"error": "Dividend payment does not belong to this holding/account"}), 404
        elif not conn.execute(
            "SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?", (ticker, profile_id),
        ).fetchone():
            return jsonify({"error": "Add a holding in this account before recording its dividend"}), 400
        if request.method == "DELETE":
            conn.execute("DELETE FROM dividend_payments WHERE id = ?", (payment_id,))
        elif payment_id is not None:
            conn.execute(
                "UPDATE dividend_payments SET payment_date = ?, amount = ?, notes = ? WHERE id = ?",
                (payment_date, amount, data.get("notes"), payment_id),
            )
            if "ex_date" in _app._table_columns(conn, "dividend_payments"):
                conn.execute(
                    "UPDATE dividend_payments SET ex_date = ? WHERE id = ?",
                    (ex_date, payment_id),
                )
            effective_date = ex_date or payment_date
            _app._update_dividend_payment_metadata(
                conn,
                payment_id,
                ex_date=ex_date,
                coverage_start_date=(
                    effective_date
                    if str(existing["source"] or "").lower() == "manual"
                    else None
                ),
                coverage_end_date=(
                    effective_date
                    if str(existing["source"] or "").lower() == "manual"
                    else None
                ),
                replace_coverage=(str(existing["source"] or "").lower() == "manual"),
            )
        else:
            payment_id = conn.execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                "VALUES (?, ?, ?, ?, 'manual', ?)",
                (ticker, profile_id, payment_date, amount, data.get("notes")),
            ).lastrowid
            effective_date = ex_date or payment_date
            _app._update_dividend_payment_metadata(
                conn,
                payment_id,
                ex_date=ex_date,
                coverage_start_date=effective_date,
                coverage_end_date=effective_date,
                replace_coverage=True,
            )
        _refresh_edited_dividend_totals(conn, ticker, profile_id)
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({"error": "A dividend payment already exists for this ticker, account and date. Edit that payment instead."}), 409
    finally:
        conn.close()
    _app.populate_dividends(profile_id)
    _app._clear_total_return_caches()
    return jsonify({"id": payment_id, "ticker": ticker, "message": "Dividend payment saved"}), 201 if request.method == "POST" else 200


@_route("/api/holdings/<ticker>/basis-gap", methods=["GET"])
def holding_basis_gap(ticker):
    """Explain why a position's sells report no gain, and what would fix it.

    Two different causes land in the same place and need different remedies.
    A transferred-in BUY priced at zero can be fixed by typing the carried-over
    cost on that row. A position that records more shares sold than bought has
    no row to edit at all -- the purchase history simply does not reach back far
    enough -- and needs the missing opening lot supplied instead. Reporting only
    the first would leave most affected positions with advice that fits nothing
    on their screen.

    Everything is reported per account. The transaction list spans linked
    profiles, but a write resolves to exactly one, so a gap belonging to another
    account cannot be fixed from the current selection -- an opening lot entered
    against the wrong profile joins a lot queue no unpriced sell ever draws
    from, and silently does nothing. The caller needs to know which account owns
    each gap to avoid offering that.

    The shortfall counts only shares consumed by sells and transfers out, never
    shares still held. Held shares are a basis question of their own, and
    including them made the number partly cancel its own fix: recording the
    opening lot raises the holding quantity too, so the gap appeared to shrink
    by less than the shares just supplied.
    """
    ticker = ticker.upper()
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        read_pids, _ = _app._get_transaction_read_scope(conn, is_agg, pids)
        if not read_pids:
            return jsonify({"ticker": ticker, "unpriced_sells": 0, "accounts": []})
        placeholders = ",".join("?" * len(read_pids))
        args = [ticker] + read_pids

        totals = {
            int(r["profile_id"]): dict(r)
            for r in conn.execute(
                f"""SELECT profile_id,
                      COALESCE(SUM(CASE WHEN UPPER(COALESCE(transaction_type,'BUY'))='BUY'
                                        THEN ABS(shares) END), 0) AS bought,
                      COALESCE(SUM(CASE WHEN UPPER(COALESCE(transaction_type,''))='SELL'
                                         AND INSTR(LOWER(COALESCE(notes,'')),'[transfer')=0
                                        THEN ABS(shares) END), 0) AS sold,
                      COALESCE(SUM(CASE WHEN UPPER(COALESCE(transaction_type,''))='SELL'
                                         AND INSTR(LOWER(COALESCE(notes,'')),'[transfer')>0
                                        THEN ABS(shares) END), 0) AS transferred_out,
                      MIN(transaction_date) AS earliest
                    FROM transactions
                   WHERE ticker = ? AND profile_id IN ({placeholders})
                   GROUP BY profile_id""",
                args,
            ).fetchall()
        }

        unpriced = {
            int(r["profile_id"]): dict(r)
            for r in conn.execute(
                f"""SELECT profile_id, COUNT(*) AS n,
                           COALESCE(SUM(ABS(shares) * COALESCE(price_per_share,0)), 0) AS proceeds,
                           MIN(transaction_date) AS first_sell
                      FROM transactions
                     WHERE ticker = ? AND profile_id IN ({placeholders})
                       AND UPPER(COALESCE(transaction_type,''))='SELL'
                       AND realized_gain IS NULL
                       AND INSTR(LOWER(COALESCE(notes,'')),'[transfer')=0
                     GROUP BY profile_id""",
                args,
            ).fetchall()
        }

        zero_buys = {}
        for r in conn.execute(
            f"""SELECT id AS transaction_id, profile_id, transaction_date, shares, notes
                  FROM transactions
                 WHERE ticker = ? AND profile_id IN ({placeholders})
                   AND UPPER(COALESCE(transaction_type,'BUY'))='BUY'
                   AND COALESCE(price_per_share, 0) <= 0
                 ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
            args,
        ).fetchall():
            row = dict(r)
            zero_buys.setdefault(int(row["profile_id"]), []).append(row)

        held = {
            int(r["profile_id"]): float(r["q"] or 0)
            for r in conn.execute(
                f"""SELECT profile_id, COALESCE(SUM(quantity), 0) AS q
                      FROM all_account_info
                     WHERE ticker = ? AND profile_id IN ({placeholders})
                     GROUP BY profile_id""",
                args,
            ).fetchall()
        }
        profile_labels = _app._load_profile_name_map(conn, read_pids)
    finally:
        conn.close()

    writable_pid = _app._resolve_aggregate_profile(ticker, pids) if is_agg else pids[0]

    accounts = []
    for pid in read_pids:
        t = totals.get(pid, {})
        u = unpriced.get(pid, {})
        bought = float(t.get("bought") or 0)
        sold = float(t.get("sold") or 0)
        tout = float(t.get("transferred_out") or 0)
        shortfall = round(sold + tout - bought, 6)
        entry = {
            "profile_id": pid,
            "profile_name": profile_labels.get(pid),
            "editable_here": pid == writable_pid,
            "shares_bought": round(bought, 6),
            "shares_sold": round(sold, 6),
            "shares_transferred_out": round(tout, 6),
            "shares_held": round(held.get(pid, 0.0), 6),
            "shares_missing_purchase": shortfall if shortfall > 1e-6 else 0,
            "unpriced_sells": int(u.get("n") or 0),
            "unpriced_proceeds": round(float(u.get("proceeds") or 0), 2),
            "first_unpriced_sell": u.get("first_sell"),
            "earliest_transaction": t.get("earliest"),
            "zero_priced_buys": zero_buys.get(pid, []),
        }
        if entry["unpriced_sells"] or entry["zero_priced_buys"]:
            accounts.append(entry)

    return jsonify({
        "ticker": ticker,
        "writable_profile_id": writable_pid,
        "writable_profile_name": profile_labels.get(writable_pid),
        "unpriced_sells": sum(a["unpriced_sells"] for a in accounts),
        "unpriced_proceeds": round(sum(a["unpriced_proceeds"] for a in accounts), 2),
        "accounts": accounts,
    })


def _transaction_date_error(value):
    """Return a user-facing error for a malformed transaction date."""
    if not value:
        return None
    try:
        parsed = datetime.date.fromisoformat(str(value).strip())
    except (TypeError, ValueError):
        return "Invalid date format — use YYYY-MM-DD"
    if parsed.year < 1900 or parsed.year > 2099:
        return f"Invalid year {parsed.year} — must be between 1900 and 2099"
    return None


def _opening_lot_plan(conn, ticker, profile_id):
    """Work out whether a position needs its opening purchase recorded.

    The tracker already reconciles a short ledger backward from the saved
    quantity and prices the difference as if it were owned -- silently, and with
    no cost basis. This turns that inference into something a person can see and
    edit. Two gaps look identical on screen and must not share a remedy:

    * the ledger nets to less than the saved quantity, so the opening purchase
      genuinely is not in the file -- recording it is correct, and makes the
      ledger arrive at the quantity the broker reports;
    * the ledger already reconciles and only the open-lot clip creates a gap.
      Writing a lot there would add shares that are already recorded, so this
      refuses and says so.
    """
    holding = conn.execute(
        "SELECT SUM(COALESCE(quantity, 0)) AS qty, MIN(NULLIF(purchase_date, '')) AS lot_start "
        "FROM all_account_info WHERE UPPER(ticker) = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    quantity = float((holding["qty"] if holding else 0) or 0)
    if quantity <= 1e-9:
        return {"needed": False, "reason": "no_position"}

    def ledger_net(clipped):
        sql = ("SELECT COALESCE(SUM(CASE WHEN UPPER(COALESCE(transaction_type,'BUY'))='BUY' "
               "THEN ABS(shares) ELSE -ABS(shares) END), 0) AS net, COUNT(*) AS n "
               "FROM transactions WHERE UPPER(ticker) = ? AND profile_id = ? "
               "AND UPPER(COALESCE(transaction_type,'BUY')) IN ('BUY','SELL')")
        args = [ticker, profile_id]
        if clipped and holding["lot_start"]:
            sql += " AND transaction_date >= ?"
            args.append(holding["lot_start"])
        row = conn.execute(sql, args).fetchone()
        return float(row["net"] or 0), int(row["n"] or 0)

    full_net, txn_count = ledger_net(False)
    clipped_net, _ = ledger_net(True)
    if not txn_count:
        return {"needed": False, "reason": "no_transactions"}

    clipped_gap = quantity - clipped_net
    full_gap = quantity - full_net
    if clipped_gap <= 1e-6:
        return {"needed": False, "reason": "reconciles"}
    if full_gap <= 1e-6:
        # Every share is already on record; only the open-lot clip hides them.
        return {
            "needed": False,
            "reason": "clip_only",
            "shares": round(clipped_gap, 6),
            "lot_start": holding["lot_start"],
        }

    first_txn = conn.execute(
        "SELECT MIN(transaction_date) AS d FROM transactions "
        "WHERE UPPER(ticker) = ? AND profile_id = ? "
        "AND UPPER(COALESCE(transaction_type,'BUY')) IN ('BUY','SELL')",
        (ticker, profile_id),
    ).fetchone()["d"]
    try:
        seed_date = (
            datetime.date.fromisoformat(str(first_txn)[:10])
            - datetime.timedelta(days=1)
        ).isoformat()
    except (TypeError, ValueError):
        return {"needed": False, "reason": "no_first_date"}

    return {
        "needed": True,
        "reason": "missing_opening_lot",
        "shares": round(full_gap, 6),
        "date": seed_date,
        "first_transaction_date": str(first_txn)[:10],
        "ledger_net": round(full_net, 6),
        "saved_quantity": round(quantity, 6),
    }


def _opening_lot_view_profiles(conn, ticker, is_aggregate, profile_ids):
    """Return the real accounts that can own an opening-lot repair.

    Owner is a materialized holdings rollup, but its transaction history lives
    in the linked source accounts. Total Return already replays those accounts,
    so looking for the repair on Owner itself makes the warning and Holding
    screen disagree: the warning is calculated from Pressj05 while the repair
    endpoint checks profile 1 and reports ``no_transactions``.

    Keep writes account-scoped. A rollup may preview which underlying account
    needs attention, but the user must select that account before POST can add
    the transaction.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or [1])))
    is_owner_rollup = not is_aggregate and ids == [1]
    if is_owner_rollup:
        source_ids = _app._get_owner_source_profile_ids(conn)
        if source_ids:
            ids = source_ids

    if not ids:
        return [1], bool(is_aggregate or is_owner_rollup)

    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT profile_id, SUM(COALESCE(quantity, 0)) AS quantity
              FROM all_account_info
             WHERE UPPER(ticker) = ? AND profile_id IN ({placeholders})
          GROUP BY profile_id
            HAVING SUM(COALESCE(quantity, 0)) > 1e-9""",
        [ticker, *ids],
    ).fetchall()
    held_ids = [int(row["profile_id"]) for row in rows]
    # A missing holding should still return a useful no-position plan instead
    # of indexing an empty list below.
    return held_ids or ids[:1], bool(is_aggregate or (is_owner_rollup and ids != [1]))


@_route("/api/holdings/<ticker>/opening-lot", methods=["GET", "POST"])
def holding_opening_lot(ticker):
    """Preview, then record, the purchase a truncated export never contained.

    GET previews; POST writes. The written row is an ordinary BUY, so it can be
    edited or deleted like any other -- which matters, because its price is this
    app's estimate of that day's close, not a figure from a broker.
    """
    ticker = _app._accounting_symbol_for_ticker(ticker)
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        candidate_ids, requires_account_selection = _opening_lot_view_profiles(
            conn, ticker, is_agg, pids,
        )
        names = _app._load_profile_name_map(conn, candidate_ids)
        candidate_plans = []
        for candidate_id in candidate_ids:
            candidate_plan = _opening_lot_plan(conn, ticker, candidate_id)
            candidate_plan["profile_id"] = candidate_id
            candidate_plan["account"] = names.get(candidate_id)
            candidate_plans.append(candidate_plan)

        # Prefer an actionable gap over no-position/reconciled plans. A ticker
        # can live in more than one rollup member, but a POST is deliberately
        # unavailable until one real account is selected, removing ambiguity.
        plan = next(
            (item for item in candidate_plans if item.get("needed")),
            candidate_plans[0],
        )
        profile_id = int(plan["profile_id"])
        plan["ticker"] = ticker
        plan["editable_here"] = not requires_account_selection
        plan["requires_account_selection"] = requires_account_selection
        if requires_account_selection and plan.get("needed"):
            account_label = plan.get("account") or "the underlying account"
            plan["repair_message"] = (
                f"You must be in the {account_label} account to use this repair. "
                "Select that account from the portfolio menu, then use the repair button again."
            )
            if request.method == "POST":
                return jsonify({
                    **plan,
                    "error": plan["repair_message"],
                }), 409
        if not plan.get("needed"):
            return jsonify(plan)

        price = _app._close_on_or_before(ticker, plan["date"])
        plan["price_per_share"] = price
        plan["cost"] = round(plan["shares"] * price, 2) if price else None
        plan["price_source"] = (
            f"Estimated from the {plan['date']} close"
            if price else "No market price available for that date"
        )
        if request.method == "GET":
            return jsonify(plan)

        if price is None:
            return jsonify({
                "error": "No market price is available for "
                         f"{plan['date']}, so the lot cannot be priced. "
                         "Add the purchase manually with the price you paid.",
            }), 422

        holding_before = conn.execute(
            "SELECT quantity, price_paid, purchase_value "
            "FROM all_account_info WHERE UPPER(ticker) = ? AND profile_id = ?",
            (ticker, profile_id),
        ).fetchone()
        new_id = _app.insert_equity_transaction(
            conn, ticker, profile_id,
            transaction_type="BUY",
            transaction_date=plan["date"],
            shares=plan["shares"],
            price_per_share=price,
            fees=0,
            notes=(
                "[Estimated opening lot] Recorded by Portfolio Tracker to cover "
                f"{plan['shares']:g} shares the transaction history does not "
                f"account for. Price is the {plan['date']} close, not a broker "
                "figure — edit it if you have the real purchase price."
            ),
        )
        if new_id is None:
            return jsonify({"error": "That opening lot is already recorded."}), 409
        conn.commit()
        # Taken after the lot is written: it fills in history the broker's
        # count already includes, so it must never move that count.
        broker_baseline = _broker_holding_baseline(conn, ticker, profile_id)
        _app._rollup_transactions(ticker, profile_id, conn, broker_baseline=broker_baseline)
        conn.commit()
        _app._reconcile_owner_after_member_change(conn, profile_id)
        holding_after = conn.execute(
            "SELECT quantity, price_paid, purchase_value "
            "FROM all_account_info WHERE UPPER(ticker) = ? AND profile_id = ?",
            (ticker, profile_id),
        ).fetchone()

        def holding_snapshot(row):
            if not row:
                return None
            return {
                "quantity": round(float(row["quantity"] or 0), 6),
                "average_cost": round(float(row["price_paid"] or 0), 4),
                "transaction_cost_basis": round(float(row["purchase_value"] or 0), 2),
            }

        _app._clear_total_return_caches()
        plan["transaction_id"] = new_id
        plan["holding_before"] = holding_snapshot(holding_before)
        plan["holding_after"] = holding_snapshot(holding_after)
        plan["message"] = (
            f"Recorded {plan['shares']:g} shares of {ticker} on {plan['date']}."
        )
        return jsonify(plan), 201
    finally:
        conn.close()


def _trade_split_warning(conn, ticker, profile_id, txn_type, txn_date, shares, price,
                         exclude_txn_id=None, current_price=None):
    """split_check's pre-split warning for one hand-entered BUY/SELL, or None.

    Never raises: a lookup that fails skips the check, so a save is never
    blocked because Yahoo could not be reached.
    """
    try:
        if not _app._split_check_possible(txn_date):
            return None
        history = _app._yahoo_split_history(ticker)
        if not history or not history["splits"]:
            return None
        return _app.split_check.pre_split_warning(
            ticker, txn_type, txn_date, shares, price, history["splits"],
            _app._ledger_trade_prices(conn, ticker, profile_id, exclude_txn_id),
            current_price=(
                _app._holding_reference_price(conn, ticker, profile_id)
                or _app._optional_float(current_price)
            ),
            monthly_ranges=history.get("monthly_ranges"),
        )
    except Exception:
        return None


def _split_warning_response(split_warning):
    """409 that stops a save so the user can choose the post-split figures.

    Re-sending with ``ignore_split_warning`` saves the row as entered.
    """
    return jsonify({"error": split_warning["message"], "split_warning": split_warning}), 409


@_route("/api/holdings/<ticker>/transactions", methods=["POST"])
def add_transaction(ticker):
    """Add a new transaction for a ticker. Auto-seeds if first transaction."""
    is_agg, pids = _app.get_profile_filter()
    if is_agg:
        profile_id = _app._resolve_aggregate_profile(ticker.upper(), pids)
    else:
        profile_id = pids[0]

    data = request.get_json()
    ticker = ticker.upper()

    try:
        shares = _app._normalize_transaction_shares(data.get("shares"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    conn = _app.get_connection()

    txn_type = (data.get("transaction_type") or "BUY").upper()
    if txn_type not in ("BUY", "SELL"):
        conn.close()
        return jsonify({"error": "transaction_type must be BUY or SELL"}), 400

    # Validate the full date before creating or seeding any rows.
    txn_date = data.get("transaction_date")
    date_error = _transaction_date_error(txn_date)
    if date_error:
        conn.close()
        return jsonify({"error": date_error}), 400

    # Ahead of creating or seeding the holding, so a warning writes nothing.
    if not data.get("ignore_split_warning"):
        split_warning = _trade_split_warning(
            conn, ticker, profile_id, txn_type, txn_date, shares,
            data.get("price_per_share"), current_price=data.get("current_price"),
        )
        if split_warning:
            conn.close()
            return _split_warning_response(split_warning)

    # Check if the holding exists; if not, create it (new ticker via transaction flow)
    existing = conn.execute(
        "SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    # A closed position keeps its history but has no holding row: the rollup
    # deletes it once the history sells out, and a positions import drops it
    # once the broker's file stops listing the ticker. Transaction History
    # adds trades to those so a missing buy or sell can be filled in without
    # re-importing. No placeholder row is written for them: the rollup creates
    # one if the history then holds shares, and a refused trade leaves nothing.
    closed_position = not existing and conn.execute(
        "SELECT 1 FROM transactions WHERE ticker = ? AND profile_id = ? LIMIT 1",
        (ticker, profile_id),
    ).fetchone() is not None
    if closed_position:
        # Taken before anything is written, as for an edit. In a broker-fed
        # account a trade dated before the latest positions file only corrects
        # the history; one dated after it moves the broker's zero.
        broker_baseline = _closed_position_baseline(conn, ticker, profile_id)
    elif not existing:
        # Create a minimal holding — the rollup will fill in quantity/price/value
        if txn_type == "SELL":
            conn.close()
            return jsonify({"error": f"Cannot sell {ticker} because no holding exists yet"}), 400
        from datetime import date as _date
        conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, description, import_date) VALUES (?, ?, ?, ?)",
            (ticker, profile_id, data.get("description", ""), _date.today().isoformat()),
        )
        # If a lookup was done on the frontend, apply those fields
        for field in ["description", "classification_type", "div", "div_frequency",
                      "ex_div_date", "div_pay_date", "current_price", "reinvest"]:
            if data.get(field) is not None:
                conn.execute(
                    f"UPDATE all_account_info SET {field} = ? WHERE ticker = ? AND profile_id = ?",
                    (data[field], ticker, profile_id),
                )
        _app._apply_holding_category_payload(conn, profile_id, ticker, data)
        conn.commit()
        broker_baseline = None
    else:
        # Auto-seed existing holding's current data as the first transaction
        _seed_transaction_if_needed(ticker, profile_id, conn)
        broker_baseline = _broker_holding_baseline(conn, ticker, profile_id)

    try:
        normalized_allocs = []
        if txn_type == "SELL":
            try:
                _validate_sell_quantity_available(
                    conn,
                    ticker,
                    profile_id,
                    shares,
                    transaction_date=data.get("transaction_date"),
                )
            except ValueError:
                if not _broker_count_covers_sell(conn, ticker, profile_id, broker_baseline, {
                    "transaction_type": "SELL",
                    "transaction_date": data.get("transaction_date"),
                    "shares": shares,
                    "price_per_share": data.get("price_per_share"),
                    "fees": data.get("fees", 0),
                }):
                    raise
            normalized_allocs = _normalize_lot_allocations(
                conn,
                ticker,
                profile_id,
                shares,
                data.get("lot_allocations"),
            )
    except ValueError as e:
        conn.close()
        return jsonify({"error": str(e)}), 400

    new_txn_id = _app.insert_equity_transaction(
        conn,
        ticker,
        profile_id,
        transaction_type=txn_type,
        transaction_date=data.get("transaction_date"),
        shares=shares,
        price_per_share=data.get("price_per_share"),
        fees=data.get("fees", 0),
        notes=data.get("notes"),
        acquired_date=data.get("acquired_date") or None,
    )
    if new_txn_id is None:
        conn.close()
        return jsonify({"error": "This transaction matches an existing one and was not added."}), 409
    conn.commit()

    # Store specific-lot allocations if provided
    if txn_type == "SELL" and normalized_allocs:
        for alloc in normalized_allocs:
            conn.execute(
                "INSERT INTO transaction_lot_allocations (sell_txn_id, buy_txn_id, shares) VALUES (?, ?, ?)",
                (new_txn_id, alloc["buy_txn_id"], float(alloc["shares"])),
            )
        conn.commit()

    # Rollup into all_account_info
    _app._rollup_transactions(ticker, profile_id, conn, broker_baseline=broker_baseline)
    _app._reconcile_owner_after_member_change(conn, profile_id)
    conn.close()
    return jsonify({"ticker": ticker, "message": f"Transaction added for {ticker}"}), 201


@_route("/api/holdings/<ticker>/transactions/order", methods=["PUT"])
def reorder_transactions(ticker):
    """Persist the execution order of every equity transaction on one date."""
    is_agg, pids = _app.get_profile_filter()
    ticker = ticker.upper()

    data = request.get_json(silent=True) or {}
    raw_ids = data.get("transaction_ids")
    if not isinstance(raw_ids, list):
        return jsonify({"error": "transaction_ids must be an ordered list"}), 400
    try:
        transaction_ids = [int(txn_id) for txn_id in raw_ids]
    except (TypeError, ValueError):
        return jsonify({"error": "Every transaction id must be a number"}), 400
    if len(transaction_ids) < 2 or len(set(transaction_ids)) != len(transaction_ids):
        return jsonify({"error": "Provide each same-day transaction exactly once"}), 400

    conn = _app.get_connection()
    try:
        if "sort_order" not in _app._table_columns(conn, "transactions"):
            return jsonify({"error": "Transaction ordering is not available until the database migration runs"}), 409

        # Aggregate and Owner transaction lists can contain the same ticker in
        # several source accounts. The ids the user moved identify the account
        # unambiguously; choosing the account with the largest current position
        # instead made valid arrows fail (or target the wrong ledger).
        read_pids, _ = _app._get_transaction_read_scope(conn, is_agg, pids)
        if not read_pids:
            return jsonify({"error": "No transaction accounts are available in this portfolio"}), 404
        profile_placeholders = ",".join("?" * len(read_pids))
        order_by = _app._transaction_order_by(conn)
        replay_order = _app._transaction_order_expression(conn)
        scoped_rows = [
            dict(row) for row in conn.execute(
                "SELECT id, transaction_type, transaction_date, shares, "
                f"profile_id, {replay_order} AS replay_order FROM transactions "
                f"WHERE ticker = ? AND profile_id IN ({profile_placeholders}) "
                f"ORDER BY profile_id, {order_by}",
                [ticker, *read_pids],
            ).fetchall()
        ]
        transaction_id_set = set(transaction_ids)
        selected = [row for row in scoped_rows if int(row["id"]) in transaction_id_set]
        if len(selected) != len(transaction_ids):
            return jsonify({"error": "One or more transactions do not belong to this holding"}), 404
        selected_profile_ids = {int(row["profile_id"]) for row in selected}
        if len(selected_profile_ids) != 1:
            return jsonify({"error": "Only transactions from the same account can be reordered"}), 400
        profile_id = next(iter(selected_profile_ids))
        rows = [row for row in scoped_rows if int(row["profile_id"]) == profile_id]

        selected_dates = {str(row.get("transaction_date") or "") for row in selected}
        if len(selected_dates) != 1:
            return jsonify({"error": "Only transactions on the same date can be reordered"}), 400
        transaction_date = next(iter(selected_dates))
        day_ids = [
            int(row["id"])
            for row in rows
            if str(row.get("transaction_date") or "") == transaction_date
        ]
        if set(day_ids) != transaction_id_set:
            return jsonify({
                "error": "Include every transaction for this ticker on the selected date",
                "expected_transaction_ids": day_ids,
            }), 409

        proposed_index = {txn_id: index for index, txn_id in enumerate(transaction_ids, 1)}
        proposed_rows = sorted(
            rows,
            key=lambda row: (
                str(row.get("transaction_date") or ""),
                proposed_index.get(int(row["id"]), int(row.get("replay_order") or row["id"])),
                int(row["id"]),
            ),
        )

        current_floor, _ = _transaction_sequence_floor(rows, transaction_date)
        proposed_floor, floor_event = _transaction_sequence_floor(proposed_rows, transaction_date)
        if proposed_floor < min(0.0, current_floor) - 1e-6:
            sold = abs(float((floor_event or {}).get("shares") or 0))
            available = max(0.0, sold + proposed_floor)
            return jsonify({
                "error": (
                    f"That order places a sale of {sold:.6f} shares before enough shares "
                    f"have been bought; only {available:.6f} are available at that point."
                )
            }), 409

        sell_ids = [
            int(row["id"])
            for row in rows
            if str(row.get("transaction_type") or "BUY").upper() == "SELL"
        ]
        alloc_map = _app._load_lot_alloc_map(conn, sell_ids)
        current_alloc_error = _specific_lot_sequence_error(rows, alloc_map)
        proposed_alloc_error = _specific_lot_sequence_error(proposed_rows, alloc_map)
        if proposed_alloc_error and proposed_alloc_error != current_alloc_error:
            return jsonify({"error": proposed_alloc_error}), 409

        broker_baseline = _broker_holding_baseline(conn, ticker, profile_id)
        for sort_order, txn_id in enumerate(transaction_ids, 1):
            conn.execute(
                "UPDATE transactions SET sort_order = ? WHERE id = ?",
                (sort_order, txn_id),
            )
        _app._rollup_transactions(ticker, profile_id, conn, broker_baseline=broker_baseline)
        conn.commit()
        _app._reconcile_owner_after_member_change(conn, profile_id)
        _app._clear_total_return_caches()
        return jsonify({
            "ticker": ticker,
            "transaction_date": transaction_date or None,
            "transaction_ids": transaction_ids,
            "message": "Transaction order updated and cost basis recalculated.",
        })
    finally:
        conn.close()


@_route("/api/holdings/<ticker>/transactions/<int:txn_id>", methods=["PUT"])
def update_transaction(ticker, txn_id):
    """Update an existing transaction."""
    is_agg, pids = _app.get_profile_filter()
    ticker = ticker.upper()
    if is_agg:
        profile_id = _app._resolve_aggregate_profile(ticker, pids)
    else:
        profile_id = pids[0]

    data = request.get_json()

    # Validate the full date before updating the stored transaction.
    txn_date = data.get("transaction_date")
    date_error = _transaction_date_error(txn_date)
    if date_error:
        return jsonify({"error": date_error}), 400

    conn = _app.get_connection()

    existing = conn.execute(
        "SELECT id, ticker, profile_id, transaction_type, shares, transaction_date, "
        "price_per_share, notes FROM transactions WHERE id = ?",
        (txn_id,),
    ).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Transaction not found"}), 404
    existing_ticker = (existing["ticker"] if isinstance(existing, dict) else existing[1]).upper()
    existing_profile_id = existing["profile_id"] if isinstance(existing, dict) else existing[2]
    existing_type = ((existing["transaction_type"] if isinstance(existing, dict) else existing[3]) or "BUY").upper()
    existing_shares = existing["shares"] if isinstance(existing, dict) else existing[4]
    existing_date = existing["transaction_date"] if isinstance(existing, dict) else existing[5]
    existing_price = existing["price_per_share"] if isinstance(existing, dict) else existing[6]
    existing_notes = existing["notes"] if isinstance(existing, dict) else existing[7]
    if existing_ticker != ticker or existing_profile_id != profile_id:
        conn.close()
        return jsonify({"error": "Transaction does not belong to this holding/profile"}), 404

    existing_allocs = _app._load_lot_alloc_map(conn, [txn_id]).get(txn_id, [])
    broker_baseline = (
        _broker_holding_baseline(conn, ticker, profile_id)
        or _closed_position_baseline(conn, ticker, profile_id)
    )

    new_type = (data.get("transaction_type") or existing_type).upper()
    try:
        new_shares = _app._normalize_transaction_shares(data.get("shares", existing_shares))
    except ValueError as e:
        conn.close()
        return jsonify({"error": str(e)}), 400
    if new_type not in ("BUY", "SELL"):
        conn.close()
        return jsonify({"error": "transaction_type must be BUY or SELL"}), 400

    if not data.get("ignore_split_warning"):
        split_warning = _trade_split_warning(
            conn, ticker, profile_id, new_type,
            data.get("transaction_date", existing_date), new_shares,
            data["price_per_share"] if "price_per_share" in data else existing_price,
            exclude_txn_id=txn_id,
        )
        if split_warning:
            conn.close()
            return _split_warning_response(split_warning)

    try:
        normalized_allocs = []
        if new_type == "SELL":
            try:
                _validate_sell_quantity_available(
                    conn,
                    ticker,
                    profile_id,
                    new_shares,
                    transaction_date=data.get("transaction_date", existing_date),
                    exclude_txn_id=txn_id,
                    sort_txn_id=txn_id,
                )
            except ValueError:
                proposed = {"id": txn_id, "transaction_type": "SELL", "shares": new_shares}
                for field in ("transaction_date", "price_per_share", "fees"):
                    if field in data:
                        proposed[field] = data[field]
                if not _broker_count_covers_sell(
                    conn, ticker, profile_id, broker_baseline, proposed,
                ):
                    raise
            if "lot_allocations" in data:
                normalized_allocs = _normalize_lot_allocations(
                    conn,
                    ticker,
                    profile_id,
                    new_shares,
                    data.get("lot_allocations"),
                    exclude_txn_id=txn_id,
                )
            elif existing_allocs:
                existing_alloc_total = sum(float(alloc["shares"] or 0) for alloc in existing_allocs)
                if abs(float(new_shares or 0) - existing_alloc_total) > 1e-6:
                    raise ValueError(
                        "This sell uses specific lots. Re-select the lots when changing the share count."
                    )
                normalized_allocs = [
                    {"buy_txn_id": alloc["buy_txn_id"], "shares": float(alloc["shares"] or 0)}
                    for alloc in existing_allocs
                ]
    except ValueError as e:
        conn.close()
        return jsonify({"error": str(e)}), 400

    updates = []
    vals = []
    for field in ["transaction_type", "transaction_date", "shares", "price_per_share",
                  "fees", "notes", "acquired_date"]:
        if field in data:
            updates.append(f"{field} = ?")
            if field == "shares":
                vals.append(new_shares)
            elif field == "acquired_date":
                # Blank clears it, restoring "holding period starts at the
                # transaction date" rather than storing an empty string.
                vals.append(data[field] or None)
            else:
                vals.append(data[field])

    if (
        "transaction_date" in data
        and (data.get("transaction_date") or "") != (existing_date or "")
        and "sort_order" in _app._table_columns(conn, "transactions")
    ):
        next_order_row = conn.execute(
            "SELECT COALESCE(MAX(COALESCE(sort_order, id)), 0) + 1 FROM transactions "
            "WHERE ticker = ? AND profile_id = ? AND id != ? "
            "AND COALESCE(transaction_date, '') = ?",
            (ticker, profile_id, txn_id, data.get("transaction_date") or ""),
        ).fetchone()
        updates.append("sort_order = ?")
        vals.append(next_order_row[0] if next_order_row else 1)

    if not updates:
        conn.close()
        return jsonify({"error": "No fields to update"}), 400

    vals.append(txn_id)
    conn.execute(f"UPDATE transactions SET {', '.join(updates)} WHERE id = ?", vals)
    _app.refresh_transaction_dedupe_hash(conn, txn_id)
    conn.execute("DELETE FROM transaction_lot_allocations WHERE sell_txn_id = ?", (txn_id,))
    if new_type == "SELL" and normalized_allocs:
        for alloc in normalized_allocs:
            conn.execute(
                "INSERT INTO transaction_lot_allocations (sell_txn_id, buy_txn_id, shares) VALUES (?, ?, ?)",
                (txn_id, alloc["buy_txn_id"], float(alloc["shares"])),
            )
    conn.commit()

    # Repricing the seed lot is the user stating what those shares cost, which
    # supersedes a premium measured against the price it was seeded with.
    seed_repriced = (
        str(existing_notes or "").startswith(_SEED_TXN_NOTE)
        and "price_per_share" in data
        and abs((_app._optional_float(data["price_per_share"]) or 0.0) - float(existing_price or 0)) > 1e-9
    )
    _app._rollup_transactions(
        ticker, profile_id, conn,
        reset_seed_premium=seed_repriced,
        broker_baseline=broker_baseline,
    )
    _app._reconcile_owner_after_member_change(conn, profile_id)
    conn.close()
    return jsonify({"ticker": ticker, "message": f"Transaction {txn_id} updated"})


@_route("/api/holdings/<ticker>/transactions/<int:txn_id>", methods=["DELETE"])
def delete_transaction(ticker, txn_id):
    """Delete a transaction and re-rollup."""
    is_agg, pids = _app.get_profile_filter()
    ticker = ticker.upper()
    if is_agg:
        profile_id = _app._resolve_aggregate_profile(ticker, pids)
    else:
        profile_id = pids[0]

    conn = _app.get_connection()
    existing = conn.execute(
        "SELECT ticker, profile_id FROM transactions WHERE id = ?",
        (txn_id,),
    ).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Transaction not found"}), 404
    existing_ticker = (existing["ticker"] if isinstance(existing, dict) else existing[0]).upper()
    existing_profile_id = existing["profile_id"] if isinstance(existing, dict) else existing[1]
    if existing_ticker != ticker or existing_profile_id != profile_id:
        conn.close()
        return jsonify({"error": "Transaction does not belong to this holding/profile"}), 404

    broker_baseline = (
        _broker_holding_baseline(conn, ticker, profile_id)
        or _closed_position_baseline(conn, ticker, profile_id)
    )
    conn.execute("DELETE FROM transactions WHERE id = ?", (txn_id,))
    conn.commit()

    # Check if any transactions remain
    remaining = conn.execute(
        "SELECT COUNT(*) as cnt FROM transactions WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    cnt = remaining["cnt"] if isinstance(remaining, dict) else remaining[0]
    if cnt > 0 or broker_baseline:
        _app._rollup_transactions(ticker, profile_id, conn, broker_baseline=broker_baseline)
        _app._reconcile_owner_after_member_change(conn, profile_id)
    # If no transactions left, the holding stays as-is (user can manage via edit
    # modal) -- apart from a broker-managed count, which drops the deleted trade
    # when it was dated after the broker's file.

    conn.close()
    return jsonify({"ticker": ticker, "message": f"Transaction {txn_id} deleted"})


@_route("/api/transactions/bulk-delete", methods=["POST"])
def bulk_delete_transactions():
    """Delete many ledger rows at once, each in its own account.

    Body: ``{"transactions": [{"id", "profile_id"}], "dividends": [{"id",
    "profile_id"}]}``. Rows are removed first and every affected position is
    then replayed once, where deleting them one at a time would replay a
    position after each of its rows. A row is only touched when it sits in an
    account the current view can read, and under the account it claims.
    """
    data = request.get_json(silent=True) or {}

    def _pairs(key):
        pairs = []
        for item in data.get(key) or []:
            try:
                pairs.append((int(item["id"]), int(item["profile_id"])))
            except (KeyError, TypeError, ValueError):
                raise ValueError(f"Each entry in {key} needs a numeric id and profile_id")
        return list(dict.fromkeys(pairs))

    try:
        txn_pairs = _pairs("transactions")
        dividend_pairs = _pairs("dividends")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not txn_pairs and not dividend_pairs:
        return jsonify({"error": "Select at least one row to delete"}), 400

    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        equity_pids, _ = _app._get_transaction_read_scope(conn, is_agg, pids)
        dividend_pids = _app._dividend_payment_profile_ids_for_read(conn, equity_pids)
        allowed = {int(pid) for pid in [*equity_pids, *dividend_pids]}
        if any(pid not in allowed for _, pid in [*txn_pairs, *dividend_pairs]):
            return jsonify({"error": "A selected row belongs to an account outside this view"}), 400

        positions = {}  # (profile_id, ticker) -> [transaction ids]
        for txn_id, profile_id in txn_pairs:
            row = conn.execute(
                "SELECT ticker FROM transactions WHERE id = ? AND profile_id = ?",
                (txn_id, profile_id),
            ).fetchone()
            if not row:
                continue  # already gone; nothing to undo
            ticker = (row["ticker"] if isinstance(row, dict) else row[0]).upper()
            positions.setdefault((profile_id, ticker), []).append(txn_id)

        deleted_transactions = 0
        touched_profiles = set()
        for (profile_id, ticker), txn_ids in positions.items():
            broker_baseline = (
                _broker_holding_baseline(conn, ticker, profile_id)
                or _closed_position_baseline(conn, ticker, profile_id)
            )
            placeholders = ",".join("?" * len(txn_ids))
            conn.execute(f"DELETE FROM transactions WHERE id IN ({placeholders})", txn_ids)
            conn.commit()
            deleted_transactions += len(txn_ids)
            remaining = conn.execute(
                "SELECT COUNT(*) FROM transactions WHERE ticker = ? AND profile_id = ?",
                (ticker, profile_id),
            ).fetchone()[0]
            # Same rule as a single delete: with no trades left the holding is
            # left as it stands, apart from a broker-managed share count.
            if remaining > 0 or broker_baseline:
                _app._rollup_transactions(ticker, profile_id, conn, broker_baseline=broker_baseline)
                touched_profiles.add(profile_id)

        deleted_dividends = 0
        dividend_positions = set()
        for payment_id, profile_id in dividend_pairs:
            row = conn.execute(
                "SELECT ticker FROM dividend_payments WHERE id = ? AND profile_id = ? "
                "AND LOWER(COALESCE(source, '')) != 'refresh_estimate'",
                (payment_id, profile_id),
            ).fetchone()
            if not row:
                continue
            ticker = (row["ticker"] if isinstance(row, dict) else row[0]).upper()
            conn.execute("DELETE FROM dividend_payments WHERE id = ?", (payment_id,))
            deleted_dividends += 1
            dividend_positions.add((profile_id, ticker))
        for profile_id, ticker in dividend_positions:
            _refresh_edited_dividend_totals(conn, ticker, profile_id)
        conn.commit()

        for profile_id in touched_profiles:
            _app._reconcile_owner_after_member_change(conn, profile_id)
    finally:
        conn.close()

    for profile_id in {pid for pid, _ in dividend_positions}:
        _app.populate_dividends(profile_id)
    _app._clear_total_return_caches()
    return jsonify({
        "deleted_transactions": deleted_transactions,
        "deleted_dividends": deleted_dividends,
        "tickers": sorted({ticker for _, ticker in [*positions.keys(), *dividend_positions]}),
    })


@_route("/api/holdings/<ticker>/has_transactions", methods=["GET"])
def has_transactions(ticker):
    """Check if a ticker has any transactions (used by frontend to toggle read-only)."""
    is_agg, pids = _app.get_profile_filter()
    ticker = ticker.upper()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    row = conn.execute(
        f"SELECT COUNT(*) as cnt FROM transactions WHERE ticker = ? AND profile_id IN ({placeholders})",
        [ticker] + pids,
    ).fetchone()
    conn.close()
    cnt = row["cnt"] if isinstance(row, dict) else row[0]
    return jsonify({"has_transactions": cnt > 0, "count": cnt})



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
