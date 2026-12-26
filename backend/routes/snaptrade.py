"""SnapTrade Personal key, on/off switch, read-only account view and Schwab sync.

See snaptrade_personal.py and snaptrade_sync.py. Owner's copy only: customer
builds leave this module out (docs/snaptrade-personal.md). Nothing here returns
the Consumer Key, and there is no order or trade route. The sync writes only to
this app's database, only what the user chose, after a fresh read from SnapTrade.
"""

from flask import jsonify
from flask import request

import snaptrade_personal
import snaptrade_sync

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@_route("/api/snaptrade/provider", methods=["GET", "POST"])
def snaptrade_provider():
    """GET: status. POST {client_id, consumer_key} saves; {enabled: bool} switches; {clear_key: true} removes."""
    if request.method == "POST":
        data = _body()
        try:
            if data.get("clear_key") is True:
                snaptrade_personal.clear_key()
            else:
                if data.get("client_id") or data.get("consumer_key"):
                    snaptrade_personal.save_key(data.get("client_id"), data.get("consumer_key"))
                if isinstance(data.get("enabled"), bool):
                    snaptrade_personal.set_enabled(data["enabled"])
        except snaptrade_personal.SnapTradeError as exc:
            return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, **snaptrade_personal.provider_config()})


@_route("/api/snaptrade/accounts", methods=["GET"])
def snaptrade_accounts():
    """Accounts, balances and positions fetched now. Read-only."""
    try:
        return jsonify({"ok": True, **snaptrade_personal.snapshot()})
    except snaptrade_personal.SnapTradeError as exc:
        return jsonify({"error": str(exc)}), 400


def _fresh_plan():
    """A plan from a snapshot fetched now. Writes nothing."""
    snapshot = snaptrade_personal.snapshot()
    conn = _app.get_connection()
    try:
        return snaptrade_sync.build_plan(conn, snapshot)
    finally:
        conn.close()


@_route("/api/snaptrade/sync", methods=["GET"])
def snaptrade_sync_preview():
    """Differences between Schwab (through SnapTrade) and Owner's Schwab portfolios. Writes nothing."""
    try:
        return jsonify({"ok": True, **_fresh_plan()})
    except (snaptrade_personal.SnapTradeError, snaptrade_sync.SyncError) as exc:
        return jsonify({"error": str(exc)}), 400


@_route("/api/snaptrade/sync/apply", methods=["POST"])
def snaptrade_sync_apply():
    """Apply the chosen differences. Reads SnapTrade again; the body only chooses."""
    if (request.content_length or 0) > 256 * 1024:
        return jsonify({"error": "That request is too large."}), 413
    try:
        chosen = snaptrade_sync.parse_selection(_body())
        result = snaptrade_sync.apply(_app, _fresh_plan, chosen)
    except (snaptrade_personal.SnapTradeError, snaptrade_sync.SyncError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:  # never echo internals; the transaction was rolled back
        _app.app.logger.exception("Schwab sync apply failed")
        return jsonify({"error": "The Schwab sync could not be applied. Nothing was changed."}), 500
    return jsonify({"ok": True, **result})


def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py)."""
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
