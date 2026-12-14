"""Income Benchmark Targets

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


# ── Income Benchmark Targets ──────────────────────────────────────────────────

@_route("/api/income/targets", methods=["GET"])
def income_targets_list():
    """Return current income benchmark targets (custom or defaults)."""
    _, pids = _app.get_profile_filter()
    targets = _app._load_income_targets(pids)
    # Check if custom targets exist
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    count = conn.execute(
        f"SELECT COUNT(*) as cnt FROM income_benchmark_targets WHERE profile_id IN ({placeholders})",
        pids,
    ).fetchone()["cnt"]
    conn.close()
    return jsonify(
        targets=targets,
        is_custom=count > 0,
        defaults=_app.INCOME_BENCHMARK_DEFAULTS,
    )


@_route("/api/income/targets", methods=["PUT"])
def income_targets_save():
    """Save custom income benchmark targets."""
    data = request.get_json(force=True) or {}
    targets = data.get("targets")
    if not targets or not isinstance(targets, dict):
        return jsonify(error="targets dict is required."), 400

    # Validate all values are numbers and sum to ~100
    total = 0
    for bucket, pct in targets.items():
        try:
            pct = float(pct)
        except (TypeError, ValueError):
            return jsonify(error=f"Invalid percentage for {bucket}"), 400
        if pct < 0:
            return jsonify(error=f"Percentage for {bucket} cannot be negative"), 400
        total += pct
    if abs(total - 100) > 0.5:
        return jsonify(error=f"Targets must sum to 100% (currently {total:.1f}%)"), 400

    _, pids = _app.get_profile_filter()
    pid = pids[0]
    conn = _app.get_connection()
    # Clear existing and insert fresh
    conn.execute("DELETE FROM income_benchmark_targets WHERE profile_id = ?", (pid,))
    for bucket, pct in targets.items():
        conn.execute(
            """INSERT INTO income_benchmark_targets (bucket, profile_id, target_pct, updated_at)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)""",
            (bucket, pid, float(pct)),
        )
    conn.commit()
    conn.close()
    return jsonify(ok=True, targets=targets)


@_route("/api/income/targets", methods=["DELETE"])
def income_targets_reset():
    """Reset income benchmark targets to defaults."""
    _, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    conn.execute(
        f"DELETE FROM income_benchmark_targets WHERE profile_id IN ({placeholders})",
        pids,
    )
    conn.commit()
    conn.close()
    return jsonify(ok=True, targets=_app.INCOME_BENCHMARK_DEFAULTS)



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
