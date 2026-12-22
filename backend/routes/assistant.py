"""Ask Your Portfolio routes (portfolio_assistant.py).

GET/POST /api/assistant/provider reads, tests, saves or removes the user's own
Anthropic API key; the key is stored only in this installation's settings
table and is never returned. POST /api/assistant/ask answers one question about
the selected portfolio.
"""

from flask import jsonify
from flask import request

import portfolio_assistant as pa

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


def _status(key):
    return {
        "ok": True,
        "key_configured": bool(key),
        "masked_key": pa.masked(key) if key else None,
        "model": pa.MODEL,
        "key_url": pa.KEY_URL,
        "terms_url": pa.TERMS_URL,
    }


@_route("/api/assistant/provider", methods=["GET", "POST"])
def assistant_provider():
    conn = _app.get_connection()
    try:
        saved = pa.load_key(conn)
        if request.method == "GET":
            return jsonify(_status(saved))
        data = request.get_json(silent=True) or {}
        if data.get("clear_key") is True:
            conn.execute("DELETE FROM settings WHERE key = ?", (pa.KEY_SETTING,))
            conn.commit()
            return jsonify(_status(""))
        supplied = str(data.get("anthropic_api_key") or "").strip()
        candidate = supplied or saved
        if not candidate:
            return jsonify({"error": "Enter an Anthropic API key first."}), 400
        try:
            pa.validate_key(candidate)
        except pa.AssistantError as exc:
            return jsonify({"error": str(exc)}), exc.status
        if data.get("test_only") is True:
            return jsonify({"ok": True, "valid": True})
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                     (pa.KEY_SETTING, candidate))
        conn.commit()
        _app.app.logger.info("Anthropic API key saved (fingerprint %s)", pa.key_fingerprint(candidate))
        return jsonify(_status(candidate))
    finally:
        conn.close()


@_route("/api/assistant/ask", methods=["POST"])
def assistant_ask():
    from routes import accrual

    try:
        messages = pa.parse_request(request.get_json(silent=True))
    except pa.AssistantError as exc:
        return jsonify({"error": str(exc)}), exc.status
    conn = _app.get_connection()
    try:
        key = pa.load_key(conn)
        if not key:
            return jsonify({"error": "Add your Anthropic API key in Settings first.", "needs_key": True}), 400
        _is_agg, pids, _names, scope_name = accrual._action_center_profile_info(conn)
        mode = _app._basis_mode()
        context = pa.build_context(
            conn, pids, scope_name, basis_mode=mode,
            cost_of=lambda row: _app._basis_fallback_total(row, mode))
    finally:
        conn.close()
    try:
        return jsonify(pa.ask(key, context, messages))
    except pa.AssistantError as exc:
        return jsonify({"error": str(exc)}), exc.status


def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py)."""
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
