"""Portfolio Builder CRUD

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import sqlite3

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator




# Model portfolio settings: the starting balance and the ones that steer
# target-yield balancing: (label, upper bound, unit). Blank, null, and zero
# clear a setting.
_BUILDER_TARGET_FIELDS = {
    "target_yield_pct": ("The target yield", 500.0, "%"),
    "target_monthly_income": ("The monthly income target", 1e12, ""),
    "max_weight_pct": ("The max per holding", 100.0, "%"),
    "starting_balance": ("The starting balance", 1e12, ""),
}
# A target is a yield or dollars a month, never both: setting one clears the other.
_BUILDER_TARGET_PAIRS = {
    "target_yield_pct": "target_monthly_income",
    "target_monthly_income": "target_yield_pct",
}


def _builder_target_updates(data):
    """({column: value}, error) for the target settings present in ``data``."""
    updates = {}
    for field in _BUILDER_TARGET_FIELDS:
        if field not in data:
            continue
        value, error = _app._builder_clean_target_field(field, data.get(field))
        if error:
            return None, error
        updates[field] = value
    for field, other in _BUILDER_TARGET_PAIRS.items():
        if updates.get(field) is not None:
            if updates.get(other) is not None:
                return None, "Set the target as a yield or as monthly income, not both"
            updates[other] = None
    return updates, None


def _builder_live_holdings(conn):
    """The selected account's (or aggregate's) real positions at market value.

    Same rows and weights Dashboard grades: every held ticker with a positive
    current value, summed across accounts.
    """
    _is_agg, pids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"""SELECT ticker, SUM(current_value) AS current_value
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND quantity > 0 AND current_value > 0
            GROUP BY ticker
            ORDER BY SUM(current_value) DESC""",
        pids,
    ).fetchall()
    holdings = []
    for r in rows:
        ticker = _app._builder_clean_ticker(r["ticker"])
        amount = _app._builder_clean_amount(r["current_value"])
        if ticker and amount:
            holdings.append({"ticker": ticker, "dollar_amount": amount})
    _app._builder_fill_holding_names(holdings, conn=conn)
    return holdings


@_route("/api/builder/live-holdings", methods=["GET"])
def builder_live_holdings():
    """Tickers and market values from the selected account (or aggregate).

    Used by Portfolio Builder to pick a subset of real holdings when seeding a
    new model. Same universe Dashboard grades: positive quantity and value.
    """
    conn = _app.get_connection()
    try:
        holdings = _builder_live_holdings(conn)
    finally:
        conn.close()
    total = round(sum(h["dollar_amount"] for h in holdings), 2)
    return jsonify({"holdings": holdings, "total_value": total, "count": len(holdings)})


@_route("/api/builder/portfolios", methods=["GET"])
def builder_list_portfolios():
    """Every account's model portfolios, the selected account's first.

    ``account_name`` is the account a model is saved in and ``current_account``
    marks the selected account's own (where a new model is saved). Other
    accounts follow, grouped by account name, newest first within each.
    """
    pid = _app.get_profile_id()
    conn = _app.get_connection()
    try:
        rows = conn.execute("""
            SELECT p.id, p.name, p.notes, p.target_yield_pct, p.target_monthly_income,
                   p.max_weight_pct, p.starting_balance, p.created_at, p.updated_at,
                   p.profile_id, COALESCE(pr.name, 'Account ' || p.profile_id) AS account_name,
                   (SELECT COUNT(*) FROM builder_holdings h WHERE h.portfolio_id = p.id) AS holding_count,
                   (SELECT COALESCE(SUM(h.dollar_amount), 0) FROM builder_holdings h WHERE h.portfolio_id = p.id) AS total_value
            FROM builder_portfolios p
            LEFT JOIN profiles pr ON pr.id = p.profile_id
            ORDER BY CASE WHEN p.profile_id = ? THEN 0 ELSE 1 END,
                     LOWER(COALESCE(pr.name, '')), p.profile_id,
                     p.updated_at DESC, p.id DESC
        """, (pid,)).fetchall()
    finally:
        conn.close()
    portfolios = _app.rows_to_dicts(rows)
    for p in portfolios:
        p["current_account"] = p["profile_id"] == pid
    return jsonify({"portfolios": portfolios})


@_route("/api/builder/portfolios", methods=["POST"])
def builder_create_portfolio():
    """Create a model portfolio, optionally seeded with holdings.

    ``holdings`` copies a list in one step (Save As / pick from account).
    ``from_holdings`` copies the selected account's real positions at market
    value. Optional ``tickers`` with ``from_holdings`` keeps only those names,
    so a model can start from a subset of the account.
    """
    pid = _app.get_profile_id()
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400
    notes = str(data.get("notes") or "").strip()
    targets, error = _builder_target_updates(data)
    if error:
        return jsonify({"error": error}), 400
    holdings = []
    conn = _app.get_connection()
    try:
        if data.get("from_holdings"):
            holdings = _builder_live_holdings(conn)
            if data.get("tickers") is not None:
                if not isinstance(data.get("tickers"), list):
                    return jsonify({"error": "tickers must be a list"}), 400
                wanted = {
                    t for t in (_app._builder_clean_ticker(raw) for raw in data.get("tickers"))
                    if t
                }
                holdings = [h for h in holdings if h["ticker"] in wanted]
            if not holdings:
                return jsonify({"error": "The selected account has no priced holdings to copy."}), 400
        elif data.get("holdings") is not None:
            holdings, error = _app._builder_clean_holdings(data.get("holdings"))
            if error:
                return jsonify({"error": error}), 400
        try:
            cur = conn.execute(
                "INSERT INTO builder_portfolios (profile_id, name, notes, target_yield_pct, "
                "target_monthly_income, max_weight_pct, starting_balance) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (pid, name, notes, targets.get("target_yield_pct"),
                 targets.get("target_monthly_income"), targets.get("max_weight_pct"),
                 targets.get("starting_balance")))
        except sqlite3.IntegrityError:
            return jsonify({"error": f'A portfolio named "{name}" already exists.'}), 409
        new_id = cur.lastrowid
        if holdings:
            _app._builder_write_holdings(conn, new_id, holdings, replace=True)
        conn.commit()
    finally:
        conn.close()
    return jsonify({"id": new_id, "name": name, "holding_count": len(holdings)}), 201


@_route("/api/builder/portfolios/<int:port_id>", methods=["PATCH"])
def builder_update_portfolio(port_id):
    data = request.get_json(silent=True) or {}
    fields, vals = [], []
    if "name" in data:
        name = str(data.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Name is required"}), 400
        fields.append("name = ?")
        vals.append(name)
    if "notes" in data:
        fields.append("notes = ?")
        vals.append(str(data.get("notes") or "").strip())
    targets, error = _builder_target_updates(data)
    if error:
        return jsonify({"error": error}), 400
    for column, value in targets.items():
        fields.append(f"{column} = ?")
        vals.append(value)
    if not fields:
        return jsonify({"error": "Nothing to update"}), 400
    fields.append("updated_at = CURRENT_TIMESTAMP")
    vals.append(port_id)
    conn = _app.get_connection()
    try:
        # Any account may edit a model; a rename stays unique within the
        # account it is saved in (UNIQUE (profile_id, name)).
        cur = conn.execute(
            f"UPDATE builder_portfolios SET {', '.join(fields)} WHERE id = ?", vals)
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": f'A portfolio named "{data.get("name", "").strip()}" already exists.'}), 409
    finally:
        conn.close()
    if cur.rowcount == 0:
        return jsonify({"error": "Portfolio not found"}), 404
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
