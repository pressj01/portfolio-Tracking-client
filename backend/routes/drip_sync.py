"""Sync DRIP flags

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Sync DRIP flags from sub-profiles to Owner ──────────────────────────────

@_route("/api/dividend-safety", methods=["GET"])
def dividend_safety_data():
    """Return dividend cut-risk metrics for current profile holdings."""
    profile_id = _app.get_profile_id()
    refresh = request.args.get("refresh") in {"1", "true", "yes"}
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    rows = conn.execute(
        """SELECT ticker, description, classification_type, current_value,
                  current_annual_yield, estim_payment_per_year,
                  div_frequency, div
           FROM all_account_info
           WHERE purchase_value IS NOT NULL AND purchase_value > 0
             AND IFNULL(quantity, 0) > 0
             AND profile_id = ?
           ORDER BY ticker""",
        (profile_id,),
    ).fetchall()
    holdings = [dict(r) for r in rows]
    safety = _app.get_dividend_safety_for_holdings(conn, profile_id, holdings, refresh=refresh)
    out = []
    for holding in holdings:
        payload = safety.get(str(holding["ticker"]).upper(), {})
        merged = dict(holding)
        merged.update(payload)
        out.append(merged)
    _app._attach_known_fund_assets(conn, out)
    summary = _app.summarize_dividend_safety(out)
    conn.close()
    return jsonify(rows=out, summary=summary)


@_route("/api/sync-drip-to-owner", methods=["POST"])
def sync_drip_to_owner():
    """Copy reinvest flags from sub-profiles to Owner.

    First brings each member account's flag up to its newest payment evidence,
    then for each ticker in Owner (profile 1):
    - Set reinvest='Y' if ANY sub-profile has reinvest='Y' (only 'N' if all are 'N').
    - Set drip_quantity = sum of shares from sub-profiles where reinvest='Y'.
      This way DRIP income calculations use only the DRIP-eligible shares,
      not the full aggregate quantity.
    """
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    owner_id = 1

    rows = conn.execute(
        "SELECT id FROM profiles WHERE id != ? AND include_in_owner = 1",
        (owner_id,),
    ).fetchall()
    if not rows:
        conn.close()
        return jsonify({"message": "No sub-profiles found", "updated": 0})

    _app._refresh_reinvest_flags(conn, [owner_id])
    updated = _app._sync_owner_drip_flags(conn)
    conn.commit()
    conn.close()

    # Refresh derived tables for owner
    _app.populate_holdings(owner_id)
    _app.populate_dividends(owner_id)

    return jsonify({"message": f"Synced DRIP flags to Owner — {updated} tickers updated", "updated": updated})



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
