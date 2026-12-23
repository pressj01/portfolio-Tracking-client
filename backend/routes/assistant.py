"""Ask Your Portfolio routes (portfolio_assistant.py).

GET/POST /api/assistant/provider?provider=anthropic|openai|xai reads, tests,
saves or removes the user's own API key for that provider (Claude when none is
named); the key is stored only in this installation's settings table and is
never returned. The status also lists the provider's models and the effort
levels each accepts. POST /api/assistant/ask answers one question about the
selected portfolio on the provider, model and effort level the body names.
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


def _status(provider_id, key):
    info = pa.provider(provider_id)
    return {
        "ok": True,
        "provider": provider_id,
        "name": info["name"],
        "company": info["company"],
        "key_configured": bool(key),
        "masked_key": pa.masked(key) if key else None,
        "models": [{"id": m, "label": spec["label"], "efforts": spec["efforts"],
                    "default_effort": spec["default_effort"]} for m, spec in info["models"].items()],
        "default_model": info["default_model"],
        "key_url": info["key_url"],
        "terms_url": info["terms_url"],
    }


def _provider_id(data=None):
    return (data or {}).get("provider") or request.args.get("provider") or "anthropic"


@_route("/api/assistant/provider", methods=["GET", "POST"])
def assistant_provider():
    data = (request.get_json(silent=True) or {}) if request.method == "POST" else {}
    provider_id = _provider_id(data)
    try:
        info = pa.provider(provider_id)
    except pa.AssistantError as exc:
        return jsonify({"error": str(exc)}), exc.status
    conn = _app.get_connection()
    try:
        saved = pa.load_key(conn, provider_id)
        if request.method == "GET":
            return jsonify(_status(provider_id, saved))
        if data.get("clear_key") is True:
            conn.execute("DELETE FROM settings WHERE key = ?", (info["key_setting"],))
            conn.commit()
            return jsonify(_status(provider_id, ""))
        # anthropic_api_key is the field name the Claude card sent before
        # the other providers were added.
        supplied = str(data.get("api_key") or data.get("anthropic_api_key") or "").strip()
        candidate = supplied or saved
        if not candidate:
            return jsonify({"error": f"Enter an {info['company']} API key first."}), 400
        try:
            pa.validate_key(candidate, provider_id)
        except pa.AssistantError as exc:
            return jsonify({"error": str(exc)}), exc.status
        if data.get("test_only") is True:
            return jsonify({"ok": True, "valid": True})
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                     (info["key_setting"], candidate))
        conn.commit()
        _app.app.logger.info("%s API key saved (fingerprint %s)", info["company"], pa.key_fingerprint(candidate))
        return jsonify(_status(provider_id, candidate))
    finally:
        conn.close()


@_route("/api/assistant/ask", methods=["POST"])
def assistant_ask():
    from routes import accrual

    body = request.get_json(silent=True)
    provider_id = _provider_id(body if isinstance(body, dict) else None)
    try:
        info = pa.provider(provider_id)
        messages = pa.parse_request(body)
        model, effort = pa.parse_choice(body, provider_id)
    except pa.AssistantError as exc:
        return jsonify({"error": str(exc)}), exc.status
    conn = _app.get_connection()
    try:
        key = pa.load_key(conn, provider_id)
        if not key:
            return jsonify({"error": f"Add your {info['company']} API key in Settings first.", "needs_key": True}), 400
        _is_agg, pids, _names, scope_name = accrual._action_center_profile_info(conn)
        mode = _app._basis_mode()
        context = pa.build_context(
            conn, pids, scope_name, basis_mode=mode,
            cost_of=lambda row: _app._basis_fallback_total(row, mode))
    finally:
        conn.close()
    try:
        return jsonify(pa.ask(key, context, messages, model, effort, provider_id))
    except pa.AssistantError as exc:
        return jsonify({"error": str(exc)}), exc.status


def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py)."""
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
