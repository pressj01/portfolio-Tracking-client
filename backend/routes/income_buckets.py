"""Income Bucket Overrides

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


# ── Income Bucket Overrides ────────────────────────────────────────────────────

@_route("/api/income/overrides", methods=["GET"])
def income_overrides_list():
    """Return all income bucket overrides for the current profile."""
    _, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"SELECT ticker, bucket FROM income_overrides WHERE profile_id IN ({placeholders})",
        pids,
    ).fetchall()
    conn.close()
    valid_buckets = list(_app.INCOME_BENCHMARK_TARGETS.keys()) + ["Excluded"]
    return jsonify(
        overrides={r["ticker"]: r["bucket"] for r in rows},
        bucket_options=valid_buckets,
    )


@_route("/api/income/overrides", methods=["PUT"])
def income_overrides_save():
    """Save an income bucket override for a ticker."""
    data = request.get_json(force=True) or {}
    ticker = (data.get("ticker") or "").strip().upper()
    bucket = (data.get("bucket") or "").strip()

    if not ticker:
        return jsonify(error="Ticker is required."), 400
    valid = set(_app.INCOME_BENCHMARK_TARGETS.keys()) | {"Excluded"}
    if bucket not in valid:
        return jsonify(error=f"Invalid bucket. Valid: {sorted(valid)}"), 400

    _, pids = _app.get_profile_filter()
    pid = pids[0]
    conn = _app.get_connection()
    conn.execute(
        """INSERT INTO income_overrides (ticker, profile_id, bucket, updated_at)
           VALUES (?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(ticker, profile_id) DO UPDATE SET bucket = excluded.bucket,
                                                          updated_at = excluded.updated_at""",
        (ticker, pid, bucket),
    )
    conn.commit()
    conn.close()
    return jsonify(ok=True, ticker=ticker, bucket=bucket)


@_route("/api/income/overrides", methods=["DELETE"])
def income_overrides_delete():
    """Remove an income bucket override (revert to auto-classification)."""
    data = request.get_json(force=True) or {}
    ticker = (data.get("ticker") or "").strip().upper()
    if not ticker:
        return jsonify(error="Ticker is required."), 400

    _, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    conn.execute(
        f"DELETE FROM income_overrides WHERE ticker = ? AND profile_id IN ({placeholders})",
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
