"""Dashboard verdicts

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import os
import threading
import time

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Dashboard verdicts: one line per market tab, logged per session ──────────
# macro_verdicts.py reduces each market tab's report to its verdict. Every
# successful response from those tabs (cached ones too) upserts that session's
# row; after the close, the collector above asks any tab with no final row for
# its report, so the log fills in even on days the tab is never opened.

_macro_verdict_sweep_state = {"running": False, "tried": {}}


def _macro_verdict_session():
    """(session date, final) the verdict being read belongs to."""
    from market_calendar import eastern_now, market_has_closed
    from refresh_sessions import current_sessions

    now_et = eastern_now()
    latest = current_sessions(now_et)[1]
    return latest, latest < now_et.date() or market_has_closed(now_et)




def _macro_verdict_sweep():
    """After the close, ask each market tab with no final row for its report.

    Runs in the background (several reports take seconds to a minute) and tries
    each tab at most once an hour, so a tab that cannot build (no FRED key, a
    source down) is not hammered every 10 minutes. Returns the tabs it started.
    """
    import macro_verdicts as mvd

    state = _macro_verdict_sweep_state
    if state["running"]:
        return []
    session, final = _macro_verdict_session()
    if not final:
        return []
    conn = _app.get_connection()
    try:
        missing = mvd.tabs_missing_final(conn, session.isoformat())
    finally:
        conn.close()
    now = time.time()
    due = [t for t in missing if now - state["tried"].get((session, t), 0) > 3600]
    if not due:
        return []
    state["running"] = True
    for t in due:
        state["tried"][(session, t)] = now

    def run():
        try:
            client = _app.app.test_client()
            headers = {_app.api_security.TOKEN_HEADER: os.environ.get(_app.api_security.TOKEN_ENV, "")}
            for t in due:
                try:
                    # The request goes through the after_request hook above, which logs it.
                    client.post(_app._MACRO_VERDICT_ENDPOINTS[t], json={}, headers=headers)
                except Exception:
                    _app.app.logger.warning("Verdict sweep: %s failed", t, exc_info=True)
        finally:
            state["running"] = False

    threading.Thread(target=run, daemon=True, name="macro-verdict-sweep").start()
    return due


@_route("/api/macro/summary", methods=["GET"])
def macro_summary():
    """Latest verdict per market tab, how long it has held, and recent changes."""
    import macro_verdicts as mvd

    days = request.args.get("changes_days", 45)
    try:
        days = max(1, min(400, int(days)))
    except (TypeError, ValueError):
        days = 45
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    conn = _app.get_connection()
    try:
        return jsonify({"tabs": mvd.summary(conn), "changes": mvd.changes(conn, since)})
    finally:
        conn.close()


@_route("/api/macro/summary/history", methods=["GET"])
def macro_summary_history():
    """One tab's verdict runs, oldest first."""
    import macro_verdicts as mvd

    tab = (request.args.get("tab") or "").strip()
    if tab not in mvd.TAB_LABELS:
        return jsonify({"error": "Unknown tab"}), 400
    conn = _app.get_connection()
    try:
        return jsonify({"tab": tab, "label": mvd.TAB_LABELS[tab], "runs": mvd.runs(mvd._rows(conn, tab))})
    finally:
        conn.close()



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
