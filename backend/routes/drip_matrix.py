"""DRIP Matrix

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── DRIP Matrix ──────────────────────────────────────────────────────────────

@_route("/api/drip-matrix", methods=["GET"])
def drip_matrix():
    """Return DRIP status for every ticker across all sub-profiles included in Owner."""
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    owner_id = 1

    # Get sub-profiles
    profiles = conn.execute(
        "SELECT id, name FROM profiles WHERE id != ? AND include_in_owner = 1 ORDER BY name",
        (owner_id,),
    ).fetchall()
    profile_list = [{"id": r["id"], "name": r["name"]} for r in profiles]
    sub_ids = [p["id"] for p in profile_list]

    if not sub_ids:
        conn.close()
        return jsonify(profiles=[], tickers=[])

    # Bring each account's box up to its newest payment evidence first.
    evidence = _app._refresh_reinvest_flags(conn, sub_ids)
    conn.commit()

    # Get all holdings across sub-profiles
    placeholders = ",".join("?" * len(sub_ids))
    rows = conn.execute(
        f"""SELECT ticker, profile_id, reinvest, COALESCE(quantity, 0) as qty,
                   reinvest_source, reinvest_as_of
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
            ORDER BY ticker""",
        sub_ids,
    ).fetchall()

    # Build ticker -> {profile_id: {reinvest, qty}}
    ticker_map = {}
    for r in rows:
        t = r["ticker"]
        pid = r["profile_id"]
        if t not in ticker_map:
            ticker_map[t] = {}
        found = evidence.get((int(pid), str(t or "").strip().upper()))
        ticker_map[t][pid] = {
            "reinvest": r["reinvest"] == "Y",
            "qty": round(float(r["qty"] or 0), 2),
            "source": r["reinvest_source"],
            "as_of": r["reinvest_as_of"],
            "note": found["note"] if found else None,
        }

    # Get Owner totals
    owner_rows = conn.execute(
        "SELECT ticker, reinvest, COALESCE(quantity, 0) as qty, drip_quantity, "
        "       COALESCE(estim_payment_per_year, 0) as annual_income "
        "FROM all_account_info WHERE profile_id = ? ORDER BY ticker",
        (owner_id,),
    ).fetchall()
    conn.close()

    tickers = []
    for r in owner_rows:
        t = r["ticker"]
        if t not in ticker_map:
            continue
        total_qty = round(float(r["qty"] or 0), 2)
        drip_qty = round(float(r["drip_quantity"]), 2) if r["drip_quantity"] is not None else total_qty
        owner_drip = r["reinvest"] == "Y"
        annual_income = round(float(r["annual_income"] or 0), 2)
        accounts = {}
        for pid in sub_ids:
            if pid in ticker_map.get(t, {}):
                info = ticker_map[t][pid]
                accounts[str(pid)] = {key: info[key] for key in ("reinvest", "qty", "source", "as_of", "note")}
        # Income proportional to DRIP shares vs total shares
        drip_income = round(annual_income * drip_qty / total_qty, 2) if (owner_drip and total_qty > 0) else 0
        tickers.append({
            "ticker": t,
            "total_qty": total_qty,
            "drip_qty": drip_qty if owner_drip else 0,
            "owner_drip": owner_drip,
            "annual_income": annual_income,
            "drip_income": drip_income,
            "accounts": accounts,
        })

    return jsonify(profiles=profile_list, tickers=tickers)


@_route("/api/drip-matrix/toggle", methods=["POST"])
def drip_matrix_toggle():
    """Toggle DRIP for a specific ticker in a specific sub-profile."""
    data = request.get_json(force=True) or {}
    ticker = data.get("ticker")
    profile_id = data.get("profile_id")
    reinvest = data.get("reinvest")  # True/False

    if not ticker or not profile_id:
        return jsonify(error="Missing ticker or profile_id"), 400

    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    new_val = "Y" if reinvest else "N"
    # Ticked by hand: dated today, so it holds until a newer payment says otherwise.
    conn.execute(
        """UPDATE all_account_info SET reinvest = ?, reinvest_source = 'manual', reinvest_as_of = ?
           WHERE ticker = ? AND profile_id = ?""",
        (new_val, datetime.date.today().isoformat(), ticker, profile_id),
    )
    conn.commit()
    conn.close()

    return jsonify(ok=True)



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
