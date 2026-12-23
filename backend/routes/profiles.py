"""Profiles

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import math
import os

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Profiles ───────────────────────────────────────────────────────────────────

@_route("/api/profiles", methods=["GET"])
def list_profiles():
    conn = _app.get_connection()
    rows = conn.execute("""
        SELECT id, name, created_at, display_order, hidden_from_selector,
               broker_source, is_user_owned, include_in_owner, owner_active,
               CASE WHEN id = 1 THEN 1 ELSE 0 END AS is_owner
        FROM profiles
        WHERE id != 1 OR owner_active = 1
        ORDER BY display_order, id
    """).fetchall()
    conn.close()
    return jsonify(_app.rows_to_dicts(rows))


@_route("/api/profiles", methods=["POST"])
def create_profile():
    data = request.get_json()
    name = data.get("name", "").strip()
    broker_source = (data.get("broker_source") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400
    conn = _app.get_connection()
    next_order = conn.execute(
        "SELECT COALESCE(MAX(display_order), 0) + 1 AS next_order FROM profiles"
    ).fetchone()["next_order"]
    cur = conn.execute(
        "INSERT INTO profiles (name, broker_source, include_in_owner, display_order) VALUES (?, ?, 0, ?)",
        (name, broker_source, next_order),
    )
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify({
        "id": pid,
        "name": name,
        "broker_source": broker_source,
        "is_user_owned": 1,
        "include_in_owner": 0,
        "is_owner": False,
    }), 201


@_route("/api/owner", methods=["POST"])
def create_owner_profile():
    """Activate the reserved Owner rollup only when the user asks for it."""
    conn = _app.get_connection()
    try:
        if _app._owner_profile_is_active(conn):
            return jsonify({"error": "Owner already exists"}), 409
        conn.execute(
            """UPDATE profiles
                  SET name = 'Owner', broker_source = '', include_in_owner = 1,
                      positions_managed = 0, display_order = 1,
                      hidden_from_selector = 0, is_user_owned = 1,
                      cash_value = 0, cash_source = NULL, cash_updated_at = NULL,
                      owner_active = 1
                WHERE id = 1"""
        )
        conn.commit()
        row = conn.execute(
            """SELECT id, name, created_at, display_order, hidden_from_selector,
                      broker_source, is_user_owned, include_in_owner, owner_active,
                      1 AS is_owner
                 FROM profiles WHERE id = 1"""
        ).fetchone()
        return jsonify(dict(row)), 201
    finally:
        conn.close()


@_route("/api/profiles/order", methods=["PUT"])
def update_profile_order():
    """Persist the complete profile order shown in Manage Portfolios."""
    data = request.get_json() or {}
    ordered_ids = data.get("ordered_ids")
    if not isinstance(ordered_ids, list):
        return jsonify({"error": "ordered_ids must be a list"}), 400
    try:
        ordered_ids = [int(pid) for pid in ordered_ids]
    except (TypeError, ValueError):
        return jsonify({"error": "ordered_ids must contain portfolio ids"}), 400

    conn = _app.get_connection()
    try:
        existing_ids = [
            row["id"] for row in conn.execute(
                "SELECT id FROM profiles WHERE id != 1 OR owner_active = 1"
            ).fetchall()
        ]
        if len(ordered_ids) != len(existing_ids) or set(ordered_ids) != set(existing_ids):
            return jsonify({"error": "ordered_ids must include every portfolio exactly once"}), 400
        for position, pid in enumerate(ordered_ids, start=1):
            conn.execute("UPDATE profiles SET display_order = ? WHERE id = ?", (position, pid))
        conn.commit()
        return jsonify({"ordered_ids": ordered_ids})
    finally:
        conn.close()


@_route("/api/profiles/<int:pid>/selector-visibility", methods=["PUT"])
def set_profile_selector_visibility(pid):
    """Hide or show an individual portfolio in the navbar selector."""
    data = request.get_json() or {}
    visible = bool(data.get("visible", True))
    conn = _app.get_connection()
    try:
        if pid == 1 and not _app._owner_profile_is_active(conn):
            return jsonify({"error": "Owner has not been created"}), 404
        row = conn.execute("SELECT id FROM profiles WHERE id = ?", (pid,)).fetchone()
        if not row:
            return jsonify({"error": "Portfolio not found"}), 404
        conn.execute(
            "UPDATE profiles SET hidden_from_selector = ? WHERE id = ?",
            (0 if visible else 1, pid),
        )
        conn.commit()
        return jsonify({"id": pid, "visible": visible})
    finally:
        conn.close()


@_route("/api/profiles/<int:pid>", methods=["PUT"])
def update_profile(pid):
    data = request.get_json() or {}
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400
    conn = _app.get_connection()
    if pid == 1:
        if not _app._owner_profile_is_active(conn):
            conn.close()
            return jsonify({"error": "Owner has not been created"}), 404
        if _app._get_owner_source_profile_ids(conn):
            # A member rollup has no broker of its own. A standalone legacy
            # Owner can set its broker just like any other single account.
            conn.execute(
                "UPDATE profiles SET name = 'Owner', broker_source = '' WHERE id = 1"
            )
            conn.commit()
            conn.close()
            return jsonify({"id": 1, "name": "Owner", "broker_source": ""})
    if "broker_source" in data:
        broker_source = (data.get("broker_source") or "").strip()
        conn.execute(
            "UPDATE profiles SET name = ?, broker_source = ? WHERE id = ?",
            (name, broker_source, pid),
        )
    else:
        conn.execute("UPDATE profiles SET name = ? WHERE id = ?", (name, pid))
        row = conn.execute("SELECT broker_source FROM profiles WHERE id = ?", (pid,)).fetchone()
        broker_source = row["broker_source"] if row else ""
    conn.commit()
    conn.close()
    return jsonify({"id": pid, "name": name, "broker_source": broker_source})


@_route("/api/profiles/<int:pid>/ownership", methods=["PUT"])
def set_profile_ownership(pid):
    """Classify a portfolio as user-owned or test/non-owned."""
    data = request.get_json() or {}
    is_user_owned = 1 if data.get("is_user_owned", True) else 0
    if pid == 1 and not is_user_owned:
        return jsonify({"error": "Owner must remain a user-owned portfolio"}), 400

    conn = _app.get_connection()
    try:
        row = conn.execute("SELECT id FROM profiles WHERE id = ?", (pid,)).fetchone()
        if not row:
            return jsonify({"error": "Portfolio not found"}), 404
        conn.execute(
            "UPDATE profiles SET is_user_owned = ?, "
            "include_in_owner = CASE WHEN ? = 0 THEN 0 ELSE include_in_owner END "
            "WHERE id = ?",
            (is_user_owned, is_user_owned, pid),
        )
        conn.commit()
        return jsonify({"id": pid, "is_user_owned": is_user_owned})
    finally:
        conn.close()


@_route("/api/profiles/<int:pid>/cash", methods=["PUT"])
def set_profile_cash(pid):
    """Hand-enter an account's cash balance between broker imports.

    Deliberately no lock. Cash is the one field where the broker outranks the
    user: a typed figure is a snapshot that starts decaying immediately, and on
    a book of staggered weekly payers something settles nearly every business
    day. So the next import overwrites this without asking, exactly as this
    overwrites the last import — last write wins, whoever wrote it.

    An aggregate or the Owner rollup owns no cash of its own; it sums its
    members. Writing to it would strand a figure nothing reads, so say which
    account to edit instead.
    """
    data = request.get_json() or {}
    raw = data.get("cash_value")
    try:
        cash_value = float(raw)
    except (TypeError, ValueError):
        return jsonify({"error": "Cash value must be a number"}), 400
    # Negative is legitimate and has to stay editable: a margin debit is stored
    # as negative cash, and the importers already write it that way. Rejecting
    # it would leave exactly those accounts uncorrectable by hand.
    if not math.isfinite(cash_value):
        return jsonify({"error": "Cash value must be a real number"}), 400
    cash_value = round(cash_value, 2)

    conn = _app.get_connection()
    try:
        row = conn.execute("SELECT id FROM profiles WHERE id = ?", (pid,)).fetchone()
        if not row:
            return jsonify({"error": "Portfolio not found"}), 404
        source_ids = _app._get_owner_source_profile_ids(conn)
        if pid == 1 and source_ids:
            return jsonify({
                "error": (
                    "Owner totals its accounts' cash rather than holding its own. "
                    "Set cash on the individual account."
                ),
            }), 400
        _app._set_profile_cash_value(conn, pid, cash_value, source="manual")
        conn.commit()
        saved = conn.execute(
            "SELECT cash_value, cash_source, cash_updated_at FROM profiles WHERE id = ?",
            (pid,),
        ).fetchone()
        return jsonify({
            "id": pid,
            "cash_value": float(saved["cash_value"] or 0),
            "cash_source": saved["cash_source"],
            "cash_updated_at": saved["cash_updated_at"],
        })
    finally:
        conn.close()


@_route("/api/profiles/<int:pid>", methods=["DELETE"])
def delete_profile(pid):
    conn = _app.get_connection()
    try:
        name = _profile_name_or_none(conn, pid)
        # Read now: once the profile row is gone there is nothing to ask.
        fed_owner = name is not None and _app._profile_feeds_owner(conn, pid)
        if pid == 1:
            if not _app._owner_profile_is_active(conn):
                return jsonify({"error": "Owner does not exist"}), 404
            member_count = conn.execute(
                "SELECT COUNT(*) FROM profiles WHERE id != 1 AND include_in_owner = 1"
            ).fetchone()[0]
            if member_count:
                return jsonify({
                    "error": (
                        f"Remove all {member_count} brokerage account"
                        f"{'s' if member_count != 1 else ''} from Owner before deleting it."
                    )
                }), 409
    finally:
        conn.close()
    if name is None:
        return jsonify({"error": f"Portfolio {pid} not found"}), 404
    refused = _require_destructive_confirmation(name)
    if refused:
        return refused

    backup_path = _app._create_import_backup(pid)
    conn = _app.get_connection()
    try:
        # Remove child rows before their parents.  Alphabetically sweeping only
        # tables with profile_id fails on populated databases: builder_holdings,
        # for example, points at builder_portfolios without carrying profile_id
        # itself, while ticker_categories points at categories.  The target list
        # includes those indirect children and orders profile-scoped tables from
        # child to parent using the live foreign-key graph.
        deleted = _delete_profile_records(conn, pid)
        if pid == 1:
            # Keep the compatibility slot so legacy profile-1 references have a
            # stable home, but remove it completely from the user's experience.
            # A later Create Owner starts from this clean shell.
            conn.execute("UPDATE profiles SET include_in_owner = 0 WHERE id != 1")
            conn.execute(
                """UPDATE profiles
                      SET name = 'Owner', broker_source = '', include_in_owner = 1,
                          positions_managed = 0, display_order = 1,
                          hidden_from_selector = 1, is_user_owned = 1,
                          cash_value = 0, cash_source = NULL, cash_updated_at = NULL,
                          owner_active = 0
                    WHERE id = 1"""
            )
            conn.execute(
                "DELETE FROM settings WHERE key IN "
                "('owner_import_used', 'owner_rollup_snapshot', 'schwab_import_default_destinations')"
            )
        else:
            conn.execute("DELETE FROM profiles WHERE id = ?", (pid,))
        conn.commit()
    finally:
        conn.close()
    if fed_owner:
        # Owner still holds a copy of the deleted account's positions.
        _app._auto_reconcile_owner()
    return jsonify({
        "deleted": pid,
        "profile_name": name,
        "removed": deleted,
        "total": sum(deleted.values()),
        "backup": os.path.basename(backup_path) if backup_path else None,
        "message": (
            f'Deleted Owner and all {sum(deleted.values())} of its records.'
            if pid == 1
            else f'Deleted "{name}" and all {sum(deleted.values())} of its records.'
        ),
    })


_HOLDING_TICKER_RENAME_TABLES = (
    # Core position plus derived mirrors.
    ("all_account_info", "ticker"),
    ("holdings", "ticker"),
    ("dividends", "ticker"),
    ("income_tracking", "ticker"),
    # Position history.
    ("transactions", "ticker"),
    ("account_activity", "ticker"),
    ("dividend_payments", "ticker"),
    ("dividend_schedule_history", "ticker"),
    # Portfolio configuration tied to the position.
    ("ticker_categories", "ticker"),
    ("drip_settings", "ticker"),
    ("drip_contribution_targets", "ticker"),
    ("weekly_payout_tickers", "ticker"),
    ("monthly_payout_tickers", "ticker"),
    ("swap_candidates", "ticker"),
    ("rebalance_candidate_preferences", "ticker"),
    ("macro_overrides", "ticker"),
    ("income_overrides", "ticker"),
    ("dividend_tax_overrides", "ticker"),
    ("tax_loss_plan", "ticker"),
)

# These tables can legitimately contain many rows for one ticker and profile.
# Every other table above has ticker in a uniqueness constraint, so finding the
# destination symbol there is ambiguous and must stop the rename.
_HOLDING_TICKER_RENAME_MULTIROW_TABLES = {
    "income_tracking",
    "transactions",
    "account_activity",
    "tax_loss_plan",
}

_HOLDING_TICKER_RENAME_LABELS = {
    "all_account_info": "holding",
    "dividend_payments": "dividend history",
    "dividend_schedule_history": "dividend schedule history",
    "ticker_categories": "category assignment",
    "drip_settings": "DRIP setting",
    "drip_contribution_targets": "DRIP contribution target",
    "drip_redirects": "DRIP redirect",
}


def _ticker_rename_has_profile_conflict(conn, table, column, old_ticker, new_ticker, profile_ids):
    """Whether old and new symbols both have rows in any affected profile."""
    if not profile_ids:
        return False
    placeholders = ",".join("?" * len(profile_ids))
    row = conn.execute(
        f'''SELECT 1
              FROM "{table}" old_row
             WHERE old_row."{column}" = ?
               AND old_row.profile_id IN ({placeholders})
               AND EXISTS (
                   SELECT 1 FROM "{table}" new_row
                    WHERE new_row."{column}" = ?
                      AND new_row.profile_id = old_row.profile_id
               )
             LIMIT 1''',
        [old_ticker] + list(profile_ids) + [new_ticker],
    ).fetchone()
    return bool(row)


def _refresh_ticker_dedupe_hashes(conn, ticker, profile_ids):
    """Recompute the duplicate-check keys of ledger rows now filed under `ticker`.

    Both ledgers hash the ticker into the key a re-import is matched against,
    so after a rename the old keys would let the same file import its rows a
    second time. Keys are reassigned in id order, the order the import that
    created them numbered repeated identical rows.
    """
    if not profile_ids:
        return
    placeholders = ",".join("?" * len(profile_ids))
    params = [ticker, *profile_ids]

    if _app.transactions_have_dedupe_hash(conn):
        txn_ids = [
            row[0] for row in conn.execute(
                f"""SELECT id FROM transactions
                     WHERE ticker = ? AND profile_id IN ({placeholders}) ORDER BY id""",
                params,
            )
        ]
        # Cleared first so no row's new key collides with another's stale one.
        conn.executemany(
            "UPDATE transactions SET dedupe_hash = NULL WHERE id = ?", [(i,) for i in txn_ids],
        )
        for txn_id in txn_ids:
            _app.refresh_transaction_dedupe_hash(conn, txn_id)

    if not {"dedupe_hash", "ticker", "profile_id"}.issubset(_app._table_columns(conn, "account_activity")):
        return
    rows = conn.execute(
        f"""SELECT id, profile_id, activity_date, amount, currency, ticker, quantity
             FROM account_activity
             WHERE ticker = ? AND profile_id IN ({placeholders}) ORDER BY id""",
        params,
    ).fetchall()
    if not rows:
        return
    # The key is NOT NULL and unique per profile, so park each row on a
    # placeholder no real (hex) key can equal before handing out new ones.
    conn.executemany(
        "UPDATE account_activity SET dedupe_hash = ? WHERE id = ?",
        [(f"renaming:{row[0]}", row[0]) for row in rows],
    )
    used = {}
    for row in rows:
        profile_id = int(row[1])
        if profile_id not in used:
            used[profile_id] = {
                r[0] for r in conn.execute(
                    "SELECT dedupe_hash FROM account_activity WHERE profile_id = ?", (profile_id,),
                )
            }
        identity_json = _app._account_activity_identity_json(_app._account_activity_values(profile_id, {
            "date": row[2], "amount": row[3], "currency": row[4],
            "ticker": row[5], "quantity": row[6],
        }))
        occurrence = 1
        while _app._account_activity_dedupe_hash(identity_json, occurrence) in used[profile_id]:
            occurrence += 1
        new_hash = _app._account_activity_dedupe_hash(identity_json, occurrence)
        used[profile_id].add(new_hash)
        conn.execute("UPDATE account_activity SET dedupe_hash = ? WHERE id = ?", (new_hash, row[0]))


# The cash distribution actions the Schwab importer used to leave in account
# activity and now records as dividends (transaction_import._SCHWAB_DIVIDEND_ACTIONS).
_SCHWAB_NEWLY_DIVIDEND_ACTIONS = frozenset({"return of capital", "special dividend", "short term cap gain"})


@_route("/api/profiles/<int:pid>/clear", methods=["POST"])
def clear_profile_data(pid):
    """Empty a profile's holdings and transaction ledger, keeping the profile."""
    conn = _app.get_connection()
    try:
        name = _profile_name_or_none(conn, pid)
    finally:
        conn.close()
    if name is None:
        return jsonify({"error": f"Portfolio {pid} not found"}), 404
    refused = _require_destructive_confirmation(name)
    if refused:
        return refused

    # Clear used to be the one destructive path with no snapshot behind it.
    _app._create_import_backup(pid)
    conn = _app.get_connection()
    try:
        _app._clear_profile_data(conn, pid)
        conn.commit()
        _app._reconcile_owner_after_member_change(conn, pid)
    finally:
        conn.close()
    return jsonify({
        "cleared": pid,
        "profile_name": name,
        "message": (
            f'Holdings and transaction history cleared for "{name}". '
            "Option trades and NAV history were kept."
        ),
    })


# Tables emptied by a full "start the import over" reset: the position and
# transaction record plus everything derived from it. Deliberately excluded are
# things no import rebuilds — NAV history, saved rebalance/tax-loss/builder
# plans, and the category definitions themselves (only the per-ticker
# assignments in ticker_categories go).
_PROFILE_RESET_TABLES = (
    # Current positions and their derived mirrors.
    "all_account_info", "holdings", "dividends", "income_tracking", "holding_refresh_status",
    # Position history.
    "transactions", "account_activity", "account_activity_coverage",
    "dividend_payments", "dividend_schedule_history", "option_trades",
    # Payout tracking rebuilt from positions.
    "weekly_payouts", "monthly_payouts", "weekly_payout_tickers", "monthly_payout_tickers",
    # Per-holding configuration pointing at tickers the reset removes.
    "drip_settings", "drip_contribution_targets", "drip_redirects",
    "drip_monthly_contribution", "swap_candidates", "ticker_categories",
)

# Tables emptied by Clear. The ledger has to go: a transaction import skips
# rows already on file, so leftover history would discard the corrected file.
# Option trades and drip_monthly_contribution stay; no positions/transactions
# file rebuilds them. Reset drops those too.
_PROFILE_CLEAR_TABLES = (
    # Current positions and their derived mirrors.
    "all_account_info", "holdings", "dividends", "income_tracking", "holding_refresh_status",
    # The ledger a Holdings + Transactions import replays.
    "transactions", "account_activity", "account_activity_coverage",
    "dividend_payments", "dividend_schedule_history",
    # Payout tracking rebuilt from positions.
    "weekly_payouts", "monthly_payouts", "weekly_payout_tickers", "monthly_payout_tickers",
    # Per-holding configuration pointing at tickers Clear removes.
    "drip_settings", "drip_contribution_targets", "drip_redirects",
    "swap_candidates", "ticker_categories",
)

# What each action leaves behind, echoed to the UI so every warning can say so.
_PROFILE_SCOPE_PRESERVED = {
    "clear": (
        "Option trades and the DRIP contribution schedule",
        "NAV / portfolio value history",
        "Category and sub-category definitions, and manual overrides",
        "Saved rebalance, tax-loss, builder, and simulator plans",
        "Portfolio name, broker source, and aggregate membership",
    ),
    "reset": (
        "NAV / portfolio value history",
        "Category and sub-category definitions",
        "Manual dividend, income, and tax overrides",
        "Saved rebalance, tax-loss, builder, and simulator plans",
        "Portfolio name, broker source, and aggregate membership",
    ),
    "delete": (),
}

_PROFILE_SCOPES = ("clear", "reset", "delete")


def _profile_scoped_tables(conn):
    """Every table carrying a profile_id, discovered from the live schema.

    Delete removes the profile row itself, so it must sweep whatever the
    current schema stores per profile — a hard-coded list would silently
    orphan rows each time a new profile-scoped table is added.
    """
    names = [
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
    ]
    scoped = []
    for name in names:
        cols = {row[1] for row in conn.execute(f'PRAGMA table_info("{name}")').fetchall()}
        if "profile_id" in cols:
            scoped.append(name)

    # A deterministic alphabetical sweep is not a safe deletion order.  Several
    # profile-scoped tables reference one another (ticker_categories ->
    # categories, subcategories -> categories).  Visit every child before its
    # parent so DELETE works with PRAGMA foreign_keys=ON, as production does.
    scoped_set = set(scoped)
    children_by_parent = {name: set() for name in scoped}
    for child in scoped:
        for fk in conn.execute(f'PRAGMA foreign_key_list("{child}")').fetchall():
            parent = fk[2]
            if parent in scoped_set and parent != child:
                children_by_parent[parent].add(child)

    ordered = []
    state = {}

    def visit(table):
        if state.get(table) == "done":
            return
        if state.get(table) == "visiting":
            # The current schema has no cycles.  If a future migration adds one,
            # leave SQLite to enforce it instead of recursing forever.
            return
        state[table] = "visiting"
        for child in sorted(children_by_parent[table]):
            visit(child)
        state[table] = "done"
        ordered.append(table)

    for table in scoped:
        visit(table)
    return ordered


# Records owned by a profile through a parent id or a logical scope rather than
# a profile_id column of their own.  These have to be removed explicitly before
# the profile-scoped parent rows.  Keeping the predicates here also lets Delete's
# preview count the same records that the action will remove.
_PROFILE_DELETE_INDIRECT_TARGETS = (
    (
        "cash_flow_month_overrides",
        "item_id IN (SELECT i.id FROM cash_flow_items i JOIN cash_flow_plans p ON p.id = i.plan_id "
        "WHERE p.scope_type = 'profile' AND p.scope_id = ?)",
    ),
    (
        "cash_flow_item_payments",
        "item_id IN (SELECT i.id FROM cash_flow_items i JOIN cash_flow_plans p ON p.id = i.plan_id "
        "WHERE p.scope_type = 'profile' AND p.scope_id = ?)",
    ),
    (
        "cash_flow_settings",
        "plan_id IN (SELECT id FROM cash_flow_plans WHERE scope_type = 'profile' AND scope_id = ?)",
    ),
    (
        "cash_flow_items",
        "plan_id IN (SELECT id FROM cash_flow_plans WHERE scope_type = 'profile' AND scope_id = ?)",
    ),
    ("cash_flow_plans", "scope_type = 'profile' AND scope_id = ?"),
    ("investment_decisions", "scope_type = 'profile' AND scope_id = ?"),
    (
        "builder_holdings",
        "portfolio_id IN (SELECT id FROM builder_portfolios WHERE profile_id = ?)",
    ),
    (
        "simulator_holdings",
        "portfolio_id IN (SELECT id FROM simulator_portfolios WHERE profile_id = ?)",
    ),
    ("aggregate_config", "member_profile_id = ?"),
    ("action_center_completions", "scope_key = 'profile:' || CAST(? AS TEXT)"),
    ("portfolio_guardrails", "scope_key = 'profile:' || CAST(? AS TEXT)"),
    (
        "assistant_messages",
        "conversation_id IN (SELECT id FROM assistant_conversations "
        "WHERE scope_key = 'profile:' || CAST(? AS TEXT))",
    ),
    ("assistant_conversations", "scope_key = 'profile:' || CAST(? AS TEXT)"),
    ("income_forecasts", "instr(',' || account_ids || ',', ',' || CAST(? AS TEXT) || ',') > 0"),
)


def _profile_delete_targets(conn):
    """Return every profile-owned DELETE target in dependency-safe order."""
    existing = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    targets = [
        (table, predicate)
        for table, predicate in _PROFILE_DELETE_INDIRECT_TARGETS
        if table in existing
    ]
    targets.extend(
        (table, "profile_id = ?") for table in _profile_scoped_tables(conn)
    )
    return targets


def _delete_profile_records(conn, pid):
    """Delete all direct and indirect records owned by one profile."""
    # Another portfolio may borrow this portfolio's cash-flow plan.  Detach the
    # link before removing the source so the survivor does not retain a dangling
    # source_plan_id (this column predates formal foreign keys).
    existing = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    if "cash_flow_plans" in existing:
        plan_cols = {
            row[1] for row in conn.execute('PRAGMA table_info("cash_flow_plans")').fetchall()
        }
        if "source_plan_id" in plan_cols:
            conn.execute(
                "UPDATE cash_flow_plans SET source_plan_id = NULL "
                "WHERE source_plan_id IN ("
                "SELECT id FROM cash_flow_plans WHERE scope_type = 'profile' AND scope_id = ?)",
                (pid,),
            )

    deleted = {}
    for table, predicate in _profile_delete_targets(conn):
        result = conn.execute(
            f'DELETE FROM "{table}" WHERE {predicate}',
            (pid,),
        )
        deleted[table] = max(0, result.rowcount or 0)
    return deleted


def _profile_tables_for_scope(conn, scope):
    """Tables a given action empties, filtered to those this database has."""
    if scope == "delete":
        return _profile_scoped_tables(conn)
    existing = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    wanted = _PROFILE_CLEAR_TABLES if scope == "clear" else _PROFILE_RESET_TABLES
    return [table for table in wanted if table in existing]


def _profile_reset_summary(counts):
    """Group raw table counts into the buckets the warning dialog shows."""
    grouped = {
        "positions": counts.get("all_account_info", 0),
        "transactions": counts.get("transactions", 0),
        "option_trades": counts.get("option_trades", 0),
        "dividend_payments": counts.get("dividend_payments", 0),
    }
    accounted = {"all_account_info", "transactions", "option_trades", "dividend_payments"}
    grouped["other_records"] = sum(v for k, v in counts.items() if k not in accounted)
    return grouped


def _profile_name_or_none(conn, pid):
    row = conn.execute("SELECT name FROM profiles WHERE id = ?", (pid,)).fetchone()
    if not row:
        return None
    return row["name"] if isinstance(row, dict) else row[0]


def _require_destructive_confirmation(name):
    """Refuse a destructive call whose body does not echo the portfolio name.

    Server-side backstop for the UI warning: no Clear, Reset, or Delete can
    fire from a stray request, a replayed URL, or a stale portfolio id — only
    from a caller that read the right name back first.
    """
    data = request.get_json(silent=True) or {}
    if str(data.get("confirm_name") or "").strip() == str(name).strip():
        return None
    return jsonify({
        "error": (
            f'Not performed — confirmation missing. Send the exact portfolio name "{name}" '
            "as confirm_name."
        )
    }), 400


@_route("/api/profiles/<int:pid>/data-preview", methods=["GET"])
def profile_data_preview(pid):
    """Report exactly what Clear, Reset, or Delete would remove.

    Every destructive button reads this first so its warning states real
    numbers instead of a generic "are you sure".
    """
    scope = (request.args.get("scope") or "reset").strip().lower()
    if scope not in _PROFILE_SCOPES:
        return jsonify({"error": f"Unknown scope: {scope}"}), 400
    conn = _app.get_connection()
    try:
        name = _profile_name_or_none(conn, pid)
        if name is None:
            return jsonify({"error": f"Portfolio {pid} not found"}), 404
        counts = _app._profile_reset_counts(conn, pid, scope)
    finally:
        conn.close()
    return jsonify({
        "profile_id": pid,
        "profile_name": name,
        "scope": scope,
        "counts": counts,
        "summary": _profile_reset_summary(counts),
        "total": sum(counts.values()),
        "preserved": list(_PROFILE_SCOPE_PRESERVED[scope]),
        "removes_portfolio": scope == "delete",
    })


@_route("/api/profiles/<int:pid>/reset", methods=["POST"])
def reset_profile_for_reimport(pid):
    """Delete every position and transaction for one portfolio.

    The caller must echo the portfolio's exact name in `confirm_name`. That is
    a backstop for the UI warning: a reset cannot fire from a stray request or
    a stale portfolio id, only from a caller that read back the right name.
    """
    conn = _app.get_connection()
    try:
        name = _profile_name_or_none(conn, pid)
        if name is None:
            return jsonify({"error": f"Portfolio {pid} not found"}), 404
        refused = _require_destructive_confirmation(name)
        if refused:
            return refused
        counts_before = _app._profile_reset_counts(conn, pid)
    finally:
        conn.close()

    # Snapshot before the delete so a mistaken reset is recoverable from the
    # Import page's backup list.
    backup_path = _app._create_import_backup(pid)

    conn = _app.get_connection()
    try:
        deleted = {}
        for table, count in counts_before.items():
            result = conn.execute(f"DELETE FROM {table} WHERE profile_id = ?", (pid,))
            deleted[table] = result.rowcount if result.rowcount is not None else count
        _app._set_profile_cash_value(conn, pid, 0, source="profile_reset")
        _app._set_profile_positions_managed(pid, False, conn)
        conn.commit()
        _app._reconcile_owner_after_member_change(conn, pid)
    finally:
        conn.close()

    total = sum(deleted.values())
    return jsonify({
        "reset": pid,
        "profile_name": name,
        "deleted": deleted,
        "summary": _profile_reset_summary(deleted),
        "total": total,
        "backup": os.path.basename(backup_path) if backup_path else None,
        "message": (
            f'Deleted {total} record(s) from "{name}". The portfolio is empty and ready to re-import.'
        ),
    })


@_route("/api/profiles/<int:pid>/include-in-owner", methods=["PUT"])
def set_include_in_owner(pid):
    """Toggle whether a regular profile is included in the Owner rollup."""
    if pid == 1:
        return jsonify({"error": "Owner is always included"}), 400
    data = request.get_json() or {}
    val = 1 if data.get("include") else 0
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    if not _app._owner_profile_is_active(conn):
        conn.close()
        return jsonify({"error": "Create Owner before adding brokerage accounts to it"}), 409
    profile = conn.execute(
        "SELECT is_user_owned FROM profiles WHERE id = ?", (pid,)
    ).fetchone()
    if not profile:
        conn.close()
        return jsonify({"error": "Portfolio not found"}), 404
    if val and not profile["is_user_owned"]:
        conn.close()
        return jsonify({
            "error": "Test / non-owned portfolios cannot be included in Owner"
        }), 400
    conn.execute("UPDATE profiles SET include_in_owner = ? WHERE id = ?", (val, pid))
    conn.commit()
    # Newly included sub-accounts share Owner's household bills, so their
    # cash-flow plan follows the flag instead of falling back to placeholders.
    # Only empty, unlinked plans are touched; unflagging leaves the link alone
    # so a budget that was already borrowed does not vanish.
    linked = _app._backfill_owner_subaccount_sources(conn) if val else 0
    conn.close()
    _app._auto_reconcile_owner()
    return jsonify({"id": pid, "include_in_owner": val, "cash_flow_plans_linked": linked})


@_route("/api/profiles/summary", methods=["GET"])
def profiles_summary():
    """Return per-profile stats for the Manage Portfolios page."""
    conn = _app.get_connection()
    # Paid since the broker file, as the Dashboard's Portfolio Value adds it.
    distributions_expr = (
        "COALESCE(SUM(CASE WHEN a.quantity > 0 THEN a.dist_since_file_value END), 0)"
        if "dist_since_file_value" in _app._table_columns(conn, "all_account_info")
        else "0"
    )
    rows = conn.execute(f"""
        SELECT p.id, p.name, p.broker_source, p.created_at, p.include_in_owner,
               p.is_user_owned,
               p.owner_active,
               CASE WHEN p.id = 1 THEN 1 ELSE 0 END AS is_owner,
               p.display_order, p.hidden_from_selector,
               COALESCE(p.cash_value, 0) AS cash_value,
               p.cash_source, p.cash_updated_at,
               COUNT(a.ticker) as holdings_count,
               {distributions_expr} AS distributions_since_import,
               COALESCE(SUM(a.current_value), 0) + COALESCE(p.cash_value, 0)
                   + {distributions_expr} as total_value
        FROM profiles p
        LEFT JOIN all_account_info a ON p.id = a.profile_id
        WHERE p.id != 1 OR p.owner_active = 1
        GROUP BY p.id
        ORDER BY p.display_order, p.id
    """).fetchall()
    flag = conn.execute("SELECT value FROM settings WHERE key = 'owner_import_used'").fetchone()
    profiles = _app.rows_to_dicts(rows)
    # What has paid into each account since its cash figure was written, so a
    # stale balance can say how far behind it is rather than only how old.
    drift = _app._cash_drift_by_profile(conn, [p["id"] for p in profiles])
    for profile in profiles:
        profile["cash_drift"] = drift.get(profile["id"])
    conn.close()
    owner_active = any(bool(p.get("is_owner")) for p in profiles)
    owner_member_count = sum(
        1 for p in profiles if not p.get("is_owner") and p.get("include_in_owner")
    )
    return jsonify({
        "profiles": profiles,
        "owner_import_used": bool(flag),
        "owner_active": owner_active,
        "owner_member_count": owner_member_count,
    })


@_route("/api/aggregates", methods=["GET"])
def list_aggregates():
    conn = _app.get_connection()
    try:
        return jsonify({"aggregates": _app._list_aggregates(conn)})
    finally:
        conn.close()


@_route("/api/aggregates", methods=["POST"])
def create_aggregate():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400
    try:
        member_ids = [int(mid) for mid in (data.get("member_ids") or [])]
    except (TypeError, ValueError):
        return jsonify({"error": "member_ids must contain portfolio ids"}), 400
    if 1 in member_ids:
        return jsonify({"error": "Owner cannot be a member of another aggregate"}), 400
    conn = _app.get_connection()
    try:
        next_order = conn.execute(
            "SELECT COALESCE(MAX(display_order), 0) + 1 AS next_order FROM aggregates"
        ).fetchone()["next_order"]
        cur = conn.execute(
            "INSERT INTO aggregates (name, display_order) VALUES (?, ?)",
            (name, next_order),
        )
        agg_id = cur.lastrowid
        for mid in member_ids:
            conn.execute(
                "INSERT OR IGNORE INTO aggregate_config (aggregate_id, member_profile_id) VALUES (?, ?)",
                (agg_id, mid),
            )
        conn.commit()
        return jsonify({"id": agg_id, "name": name, "member_ids": list(member_ids)})
    finally:
        conn.close()


@_route("/api/aggregates/<int:agg_id>", methods=["PUT"])
def update_aggregate(agg_id):
    data = request.get_json() or {}
    conn = _app.get_connection()
    try:
        row = conn.execute("SELECT id FROM aggregates WHERE id = ?", (agg_id,)).fetchone()
        if not row:
            return jsonify({"error": "Aggregate not found"}), 404
        if "name" in data:
            name = (data.get("name") or "").strip()
            if not name:
                return jsonify({"error": "Name is required"}), 400
            conn.execute("UPDATE aggregates SET name = ? WHERE id = ?", (name, agg_id))
        if "member_ids" in data:
            try:
                member_ids = [int(mid) for mid in (data.get("member_ids") or [])]
            except (TypeError, ValueError):
                return jsonify({"error": "member_ids must contain portfolio ids"}), 400
            if 1 in member_ids:
                return jsonify({"error": "Owner cannot be a member of another aggregate"}), 400
            conn.execute("DELETE FROM aggregate_config WHERE aggregate_id = ?", (agg_id,))
            for mid in member_ids:
                conn.execute(
                    "INSERT OR IGNORE INTO aggregate_config (aggregate_id, member_profile_id) VALUES (?, ?)",
                    (agg_id, mid),
                )
        if "hidden_from_selector" in data:
            conn.execute(
                "UPDATE aggregates SET hidden_from_selector = ? WHERE id = ?",
                (1 if data.get("hidden_from_selector") else 0, agg_id),
            )
        conn.commit()
        name_row = conn.execute("SELECT name FROM aggregates WHERE id = ?", (agg_id,)).fetchone()
        name = name_row["name"] if isinstance(name_row, dict) else name_row[0]
        members = _app._get_aggregate_member_profile_ids(conn, agg_id, expand_owner=False)
        return jsonify({"id": agg_id, "name": name, "member_ids": members})
    finally:
        conn.close()


@_route("/api/aggregates/order", methods=["PUT"])
def update_aggregate_order():
    """Persist the complete aggregate order shown in Manage Portfolios."""
    data = request.get_json() or {}
    ordered_ids = data.get("ordered_ids")
    if not isinstance(ordered_ids, list):
        return jsonify({"error": "ordered_ids must be a list"}), 400
    try:
        ordered_ids = [int(agg_id) for agg_id in ordered_ids]
    except (TypeError, ValueError):
        return jsonify({"error": "ordered_ids must contain aggregate ids"}), 400

    conn = _app.get_connection()
    try:
        existing_ids = [row["id"] for row in conn.execute("SELECT id FROM aggregates").fetchall()]
        if len(ordered_ids) != len(existing_ids) or set(ordered_ids) != set(existing_ids):
            return jsonify({"error": "ordered_ids must include every aggregate exactly once"}), 400
        for position, agg_id in enumerate(ordered_ids, start=1):
            conn.execute("UPDATE aggregates SET display_order = ? WHERE id = ?", (position, agg_id))
        conn.commit()
        return jsonify({"ordered_ids": ordered_ids})
    finally:
        conn.close()


@_route("/api/aggregates/<int:agg_id>", methods=["DELETE"])
def delete_aggregate(agg_id):
    conn = _app.get_connection()
    try:
        conn.execute("DELETE FROM investment_decisions WHERE scope_type='aggregate' AND scope_id=?", (agg_id,))
        conn.execute("DELETE FROM aggregates WHERE id = ?", (agg_id,))
        conn.execute("DELETE FROM portfolio_guardrails WHERE scope_key = ?", (f"aggregate:{agg_id}",))
        conn.execute("DELETE FROM assistant_messages WHERE conversation_id IN "
                     "(SELECT id FROM assistant_conversations WHERE scope_key = ?)", (f"aggregate:{agg_id}",))
        conn.execute("DELETE FROM assistant_conversations WHERE scope_key = ?", (f"aggregate:{agg_id}",))
        # ON DELETE CASCADE removes aggregate_config rows; ensure FKs enforced
        conn.execute("DELETE FROM aggregate_config WHERE aggregate_id = ?", (agg_id,))
        conn.commit()
        return jsonify({"deleted": agg_id})
    finally:
        conn.close()


@_route("/api/profiles/reconcile-owner", methods=["POST"])
def reconcile_owner():
    """Compare Owner (profile 1) against the sum of the other portfolios and sync mismatches.

    For each ticker across all non-Owner profiles:
    - If missing from Owner: insert it
    - If quantity/value differs: update Owner
    - If ticker exists in Owner but not in any sub-portfolio: remove it
    """
    from datetime import date as _date

    data = request.get_json() or {}
    source_ids = data.get("source_ids", [])

    conn = _app.get_connection()
    owner_id = 1

    if not source_ids:
        # Default: all profiles except Owner that are marked for inclusion
        rows = conn.execute("SELECT id FROM profiles WHERE id != ? AND include_in_owner = 1", (owner_id,)).fetchall()
        source_ids = [r["id"] if isinstance(r, dict) else r[0] for r in rows]

    if not source_ids:
        conn.close()
        return jsonify({"error": "No source portfolios to reconcile from"}), 400

    placeholders = ",".join("?" * len(source_ids))

    # Aggregate holdings from source portfolios
    agg_rows = conn.execute(f"""
        SELECT
            ticker,
            MAX(description) as description,
            MAX(classification_type) as classification_type,
            SUM(quantity) as quantity,
            CASE WHEN SUM(quantity) > 0 THEN SUM(purchase_value) / SUM(quantity) ELSE 0 END as price_paid,
            MAX(current_price) as current_price,
            SUM(purchase_value) as purchase_value,
            CASE WHEN SUM(quantity) > 0 THEN SUM(COALESCE(original_purchase_value, purchase_value)) / SUM(quantity) ELSE 0 END as original_price_paid,
            SUM(COALESCE(original_purchase_value, purchase_value)) as original_purchase_value,
            CASE WHEN SUM(quantity) > 0 THEN SUM(COALESCE(broker_purchase_value, purchase_value)) / SUM(quantity) ELSE 0 END as broker_price_paid,
            SUM(COALESCE(broker_purchase_value, purchase_value)) as broker_purchase_value,
            SUM(current_value) as current_value,
            SUM(gain_or_loss) as gain_or_loss,
            CASE WHEN SUM(purchase_value) > 0 THEN SUM(gain_or_loss) / SUM(purchase_value) ELSE 0 END as gain_or_loss_percentage,
            CASE WHEN SUM(purchase_value) > 0 THEN SUM(gain_or_loss) / SUM(purchase_value) ELSE 0 END as percent_change,
            MAX(div_frequency) as div_frequency,
            MAX(reinvest) as reinvest,
            MAX(ex_div_date) as ex_div_date,
            MAX(div_pay_date) as div_pay_date,
            MAX(div) as div,
            SUM(dividend_paid) as dividend_paid,
            SUM(estim_payment_per_year) as estim_payment_per_year,
            SUM(approx_monthly_income) as approx_monthly_income,
            CASE WHEN SUM(purchase_value) > 0
                 THEN SUM(estim_payment_per_year) / SUM(purchase_value)
                 ELSE 0 END as annual_yield_on_cost,
            CASE WHEN SUM(current_value) > 0
                 THEN SUM(estim_payment_per_year) / SUM(current_value)
                 ELSE 0 END as current_annual_yield,
            SUM(withdraw_8pct_cost_annually) as withdraw_8pct_cost_annually,
            SUM(withdraw_8pct_per_month) as withdraw_8pct_per_month,
            SUM(cash_not_reinvested) as cash_not_reinvested,
            SUM(total_cash_reinvested) as total_cash_reinvested,
            SUM(shares_bought_from_dividend) as shares_bought_from_dividend,
            SUM(shares_bought_in_year) as shares_bought_in_year,
            SUM(shares_in_month) as shares_in_month,
            SUM(ytd_divs) as ytd_divs,
            SUM(total_divs_received) as total_divs_received,
            CASE WHEN SUM(purchase_value) > 0 THEN SUM(total_divs_received) / SUM(purchase_value) ELSE 0 END as paid_for_itself,
            MIN(purchase_date) as purchase_date,
            SUM(current_month_income) as current_month_income
        FROM all_account_info
        WHERE profile_id IN ({placeholders})
        GROUP BY ticker
    """, source_ids).fetchall()

    agg_map = {r["ticker"]: dict(r) for r in agg_rows}

    # Get current Owner holdings
    owner_rows = conn.execute(
        "SELECT ticker, quantity, current_value FROM all_account_info WHERE profile_id = ?",
        (owner_id,),
    ).fetchall()
    owner_tickers = {r["ticker"] for r in owner_rows}
    owner_qty = {r["ticker"]: r["quantity"] for r in owner_rows}

    inserted = 0
    updated = 0
    removed = 0

    # Fields to sync from sub-profiles to Owner. The payout history fields
    # (ytd_divs, total_divs_received, paid_for_itself, current_month_income)
    # are refreshed after the positions, below.
    update_fields = [
        "description", "classification_type", "quantity", "price_paid",
        "current_price", "purchase_value", "original_price_paid", "original_purchase_value",
        "broker_price_paid", "broker_purchase_value", "current_value", "gain_or_loss",
        "gain_or_loss_percentage", "percent_change", "div_frequency", "reinvest",
        "ex_div_date", "div_pay_date", "div", "dividend_paid",
        "estim_payment_per_year", "approx_monthly_income",
        "annual_yield_on_cost", "current_annual_yield",
        "withdraw_8pct_cost_annually", "withdraw_8pct_per_month",
        "cash_not_reinvested", "total_cash_reinvested",
        "shares_bought_from_dividend", "shares_bought_in_year", "shares_in_month",
        "purchase_date",
    ]

    for ticker, agg in agg_map.items():
        if ticker in owner_tickers:
            # Sync quantity/income fields from sub-portfolios
            sets = []
            vals = []
            for f in update_fields:
                v = agg.get(f)
                sets.append(f"{f} = ?")
                vals.append(v)
            sets.append("import_date = ?")
            vals.append(_date.today().isoformat())
            vals.extend([ticker, owner_id])
            conn.execute(
                f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
                vals,
            )
            updated += 1
        else:
            # Insert new ticker into Owner (includes all fields since Owner has no prior data)
            all_fields = update_fields + ["ytd_divs", "total_divs_received", "paid_for_itself", "current_month_income"]
            cols = ["ticker", "profile_id", "import_date"] + all_fields
            vals = [ticker, owner_id, _date.today().isoformat()] + [agg.get(f) for f in all_fields]
            ph = ",".join("?" * len(cols))
            conn.execute(f"INSERT INTO all_account_info ({', '.join(cols)}) VALUES ({ph})", vals)
            inserted += 1

    # Remove tickers from Owner that no longer exist in any sub-portfolio
    agg_tickers = set(agg_map.keys())
    for ticker in owner_tickers - agg_tickers:
        conn.execute(
            "DELETE FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (ticker, owner_id),
        )
        removed += 1

    # Same refresh the automatic reconcile does; see _reconcile_owner_rollup.
    _app._sync_owner_dividend_actuals_from_sources(conn, source_ids, owner_id, only_tracked=True)

    # The field sync copies MAX(reinvest) but not the DRIP share count for a
    # ticker only some accounts reinvest; keep both in step.
    _app._sync_owner_drip_flags(conn)

    conn.commit()

    # Refresh derived tables for Owner
    _app.populate_holdings(owner_id)
    _app.populate_dividends(owner_id)
    _app.populate_income_tracking(owner_id)

    conn.close()

    parts = []
    if updated: parts.append(f"{updated} updated")
    if inserted: parts.append(f"{inserted} added")
    if removed: parts.append(f"{removed} removed")
    msg = f"Owner reconciled: {', '.join(parts)}." if parts else "Owner is already in sync — no changes needed."

    return jsonify({"updated": updated, "inserted": inserted, "removed": removed, "message": msg})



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
