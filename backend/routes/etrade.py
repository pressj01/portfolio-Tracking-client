"""E*TRADE key and daily sign-in (see etrade.py).

Nothing here returns the key, the secret or a token, except inside the address
of E*TRADE's own sign-in page, which the user has to open.
"""

from flask import jsonify
from flask import request

import etrade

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


def _status(**extra):
    return jsonify({"ok": True, **etrade.provider_config(), **extra})


@_route("/api/etrade/provider", methods=["GET", "POST"])
def etrade_provider():
    """GET: status. POST {consumer_key, consumer_secret, environment} saves; {clear_key: true} removes."""
    if request.method == "POST":
        data = _body()
        if data.get("clear_key") is True:
            etrade.clear_key()
        else:
            try:
                etrade.save_key(data.get("consumer_key"), data.get("consumer_secret"), data.get("environment"))
            except etrade.ETradeError as exc:
                return jsonify({"error": str(exc)}), 400
    return _status()


@_route("/api/etrade/sign-in", methods=["POST"])
def etrade_sign_in():
    """Without a code: start, and return E*TRADE's page. With {code}: finish and try one request."""
    code = _body().get("code")
    try:
        if code is None:
            return _status(authorize_url=etrade.begin_sign_in())
        etrade.finish_sign_in(code)
    except etrade.ETradeError as exc:
        return jsonify({"error": str(exc)}), 400
    try:
        etrade.expirations("IBM")
        return _status()
    except etrade.ETradeError as exc:
        return _status(warning=f"Signed in, but a test request failed: {exc}")


@_route("/api/etrade/sign-out", methods=["POST"])
def etrade_sign_out():
    etrade.sign_out()
    return _status()


def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py)."""
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
