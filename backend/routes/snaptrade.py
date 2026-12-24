"""SnapTrade Personal key, on/off switch and read-only account view (see snaptrade_personal.py).

Owner's copy only: customer builds leave this module out (docs/snaptrade-personal.md).
Nothing here returns the Consumer Key, and there is no order or trade route.
"""

from flask import jsonify
from flask import request

import snaptrade_personal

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


def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py)."""
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
