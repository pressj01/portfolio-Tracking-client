"""Macro Classification Overrides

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


# ── Macro Classification Overrides ─────────────────────────────────────────────

@_route("/api/macro/overrides", methods=["GET"])
def macro_overrides_list():
    """Return all macro sensitivity overrides for the current profile."""
    import json
    _, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"SELECT ticker, sensitivity_tags, updated_at FROM macro_overrides WHERE profile_id IN ({placeholders})",
        pids,
    ).fetchall()
    conn.close()
    valid_tags = {k: v for k, v in _app.SENSITIVITY_DISPLAY_NAMES.items() if k not in ("unclassified",)}
    return jsonify(
        overrides={r["ticker"]: json.loads(r["sensitivity_tags"]) for r in rows},
        sensitivity_options=valid_tags,
    )


@_route("/api/macro/overrides", methods=["PUT"])
def macro_overrides_save():
    """Save a macro sensitivity override for a ticker."""
    import json
    data = request.get_json(force=True) or {}
    ticker = (data.get("ticker") or "").strip().upper()
    tags = data.get("sensitivity_tags") or []

    if not ticker:
        return jsonify(error="Ticker is required."), 400
    valid_tags = set(_app.SENSITIVITY_DISPLAY_NAMES.keys()) - {"unclassified"}
    if not tags or not all(t in valid_tags for t in tags):
        return jsonify(error=f"Invalid tags. Valid: {sorted(valid_tags)}"), 400

    _, pids = _app.get_profile_filter()
    pid = pids[0]
    conn = _app.get_connection()
    conn.execute(
        """INSERT INTO macro_overrides (ticker, profile_id, sensitivity_tags, updated_at)
           VALUES (?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(ticker, profile_id) DO UPDATE SET sensitivity_tags = excluded.sensitivity_tags,
                                                          updated_at = excluded.updated_at""",
        (ticker, pid, json.dumps(tags)),
    )
    conn.commit()
    conn.close()
    return jsonify(ok=True, ticker=ticker, sensitivity_tags=tags)


@_route("/api/macro/overrides", methods=["DELETE"])
def macro_overrides_delete():
    """Remove a macro sensitivity override (revert to auto-classification)."""
    data = request.get_json(force=True) or {}
    ticker = (data.get("ticker") or "").strip().upper()
    if not ticker:
        return jsonify(error="Ticker is required."), 400

    _, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    conn.execute(
        f"DELETE FROM macro_overrides WHERE ticker = ? AND profile_id IN ({placeholders})",
        [ticker] + pids,
    )
    conn.commit()
    conn.close()
    return jsonify(ok=True, ticker=ticker)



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
