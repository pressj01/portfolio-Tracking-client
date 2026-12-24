"""Ask Your Portfolio routes (portfolio_assistant.py).

GET/POST /api/assistant/provider?provider=anthropic|openai|xai reads, tests,
saves or removes the user's own API key for that provider (Claude when none is
named); the key is stored only in this installation's settings table and is
never returned. The status also lists the provider's models and the effort
levels each accepts. POST /api/assistant/ask answers one question about the
selected portfolio on the provider, model and effort level the body names,
searching the web first only when the body has "web_search": true, and saves
the question, the answer and any pages it cited to a conversation
(assistant_history).

GET /api/assistant/conversations lists the selected profile's or aggregate's
saved conversations, newest first; GET/PATCH/DELETE
/api/assistant/conversations/<id> opens, renames or deletes one, and POST
/api/assistant/conversations/delete deletes several ({"ids": [...]}) or all
({"all": true}).
"""

from flask import jsonify
from flask import request

import assistant_history as history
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


def _scope(conn):
    from routes import accrual

    is_agg, pids, _names, scope_name = accrual._action_center_profile_info(conn)
    return accrual._action_center_scope_key(is_agg, pids), pids, scope_name


def _conversation_id(body):
    raw = body.get("conversation_id") if isinstance(body, dict) else None
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise pa.AssistantError("The conversation could not be read. Start a new one.") from None


@_route("/api/assistant/ask", methods=["POST"])
def assistant_ask():
    body = request.get_json(silent=True)
    provider_id = _provider_id(body if isinstance(body, dict) else None)
    try:
        info = pa.provider(provider_id)
        conversation_id = _conversation_id(body)
        model, effort = pa.parse_choice(body, provider_id)
        web_search = pa.parse_web_search(body)
    except pa.AssistantError as exc:
        return jsonify({"error": str(exc)}), exc.status
    conn = _app.get_connection()
    try:
        key = pa.load_key(conn, provider_id)
        if not key:
            return jsonify({"error": f"Add your {info['company']} API key in Settings first.", "needs_key": True}), 400
        scope_key, pids, scope_name = _scope(conn)
        # A saved conversation is continued from what was saved, not from
        # what the page sent; one that is gone (or another portfolio's)
        # starts a new conversation instead.
        saved = history.history(conn, scope_key, conversation_id, provider_id) if conversation_id else None
        if saved is None:
            conversation_id = None
        else:
            body = {**body, "history": saved}
        try:
            messages = pa.parse_request(body)
        except pa.AssistantError as exc:
            return jsonify({"error": str(exc)}), exc.status
        mode = _app._basis_mode()
        context = pa.build_context(
            conn, pids, scope_name, basis_mode=mode,
            cost_of=lambda row: _app._basis_fallback_total(row, mode))
    finally:
        conn.close()
    try:
        result = pa.ask(key, context, messages, model, effort, provider_id, web_search=web_search)
    except pa.AssistantError as exc:
        return jsonify({"error": str(exc)}), exc.status
    conn = _app.get_connection()
    try:
        result["conversation_id"] = history.save_exchange(
            conn, scope_key, provider_id, conversation_id, messages[-1]["content"],
            result["answer"], result.get("model") or model, result.get("effort") or effort,
            result.get("sources"))
        result["saved"] = True
    except Exception:  # the answer still reaches the page, just unsaved
        _app.app.logger.exception("Could not save an Ask Your Portfolio answer")
        result["conversation_id"], result["saved"] = conversation_id, False
    finally:
        conn.close()
    return jsonify(result)


@_route("/api/assistant/conversations", methods=["GET"])
def assistant_conversations():
    conn = _app.get_connection()
    try:
        scope_key, _pids, _name = _scope(conn)
        return jsonify({"conversations": history.list_conversations(conn, scope_key)})
    finally:
        conn.close()


@_route("/api/assistant/conversations/<int:conversation_id>", methods=["GET", "PATCH", "DELETE"])
def assistant_conversation(conversation_id):
    conn = _app.get_connection()
    try:
        scope_key, _pids, _name = _scope(conn)
        if request.method == "DELETE":
            if not history.delete(conn, scope_key, [conversation_id]):
                return jsonify({"error": "That conversation was not found. It may have been deleted."}), 404
            return jsonify({"deleted": 1})
        if request.method == "PATCH":
            data = request.get_json(silent=True) or {}
            try:
                found = history.rename(conn, scope_key, conversation_id, data.get("title"))
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
            if not found:
                return jsonify({"error": "That conversation was not found. It may have been deleted."}), 404
        found = history.get_conversation(conn, scope_key, conversation_id)
        if found is None:
            return jsonify({"error": "That conversation was not found. It may have been deleted."}), 404
        return jsonify(found)
    finally:
        conn.close()


@_route("/api/assistant/conversations/delete", methods=["POST"])
def assistant_delete_conversations():
    data = request.get_json(silent=True) or {}
    if data.get("all") is True:
        ids = None
    else:
        ids = data.get("ids")
        if (not isinstance(ids, list) or not ids or len(ids) > history.MAX_DELETE_IDS
                or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids)):
            return jsonify({"error": "Choose the conversations to delete."}), 400
    conn = _app.get_connection()
    try:
        scope_key, _pids, _name = _scope(conn)
        return jsonify({"deleted": history.delete(conn, scope_key, ids)})
    finally:
        conn.close()


def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py)."""
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
