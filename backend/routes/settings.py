"""Settings API

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import json
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Settings API ──────────────────────────────────────────────────────────────

_MENU_ORDER_SETTING_KEY = "menu_order"
_PROTECTED_MENU_IDS = frozenset({"dashboard", "admin", "menu-control", "settings", "help"})
_KNOWN_MENU_PRESETS = frozenset({"income-tracker", "cef-analyst", "options-overlay"})


def _empty_menu_preferences():
    return {"order": {}, "hidden": [], "preset": None}


def _menu_order_validation_error(order):
    """Return a user-facing validation error for a menu-order document."""
    if not isinstance(order, dict):
        return "order must be an object whose values are item ID arrays"
    if len(order) > 100:
        return "order contains too many menu sections"

    total_items = 0
    for scope_id, item_ids in order.items():
        if not isinstance(scope_id, str) or not scope_id or len(scope_id) > 100:
            return "menu section IDs must be non-empty strings of at most 100 characters"
        if not isinstance(item_ids, list):
            return f"order for {scope_id} must be an array"
        if len(item_ids) > 100:
            return f"order for {scope_id} contains too many items"
        if any(not isinstance(item_id, str) or not item_id or len(item_id) > 100 for item_id in item_ids):
            return f"item IDs for {scope_id} must be non-empty strings of at most 100 characters"
        if len(set(item_ids)) != len(item_ids):
            return f"order for {scope_id} contains duplicate item IDs"
        total_items += len(item_ids)

    if total_items > 1000:
        return "order contains too many items"
    return None


def _hidden_validation_error(hidden):
    if not isinstance(hidden, list):
        return "hidden must be an array of item IDs"
    if len(hidden) > 200:
        return "hidden contains too many items"
    if any(not isinstance(item_id, str) or not item_id or len(item_id) > 100 for item_id in hidden):
        return "hidden IDs must be non-empty strings of at most 100 characters"
    if len(set(hidden)) != len(hidden):
        return "hidden contains duplicate item IDs"
    return None


def _normalize_hidden_ids(hidden):
    if not isinstance(hidden, list):
        return []
    seen = set()
    normalized = []
    for item_id in hidden:
        if not isinstance(item_id, str) or not item_id or item_id in _PROTECTED_MENU_IDS or item_id in seen:
            continue
        seen.add(item_id)
        normalized.append(item_id)
    return normalized


def _normalize_preset(value):
    if value in (None, "", "none"):
        return None
    if not isinstance(value, str) or value not in _KNOWN_MENU_PRESETS:
        return None
    return value


def _parse_stored_menu_preferences(raw):
    prefs = _empty_menu_preferences()
    try:
        data = json.loads(raw) if raw else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        return prefs
    if not isinstance(data, dict):
        return prefs

    if isinstance(data.get("order"), dict):
        order = data.get("order") or {}
        hidden = data.get("hidden", [])
        preset = data.get("preset")
    else:
        order = data
        hidden = []
        preset = None

    if _menu_order_validation_error(order):
        order = {}
    if _hidden_validation_error(hidden):
        hidden = []
    else:
        hidden = _normalize_hidden_ids(hidden)
    prefs["order"] = order
    prefs["hidden"] = hidden
    prefs["preset"] = _normalize_preset(preset)
    return prefs


def _load_menu_preferences(conn=None):
    owns_connection = conn is None
    if owns_connection:
        conn = _app.get_connection()
    try:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (_MENU_ORDER_SETTING_KEY,)
        ).fetchone()
        raw = row["value"] if row and row["value"] else None
        return _parse_stored_menu_preferences(raw)
    finally:
        if owns_connection:
            conn.close()


@_route("/api/menu-order", methods=["GET", "PUT", "DELETE"])
def menu_order():
    """Load or save the global navigation order, hidden pages, and role preset."""
    if request.method == "GET":
        return jsonify(_load_menu_preferences())

    if request.method == "DELETE":
        conn = _app.get_connection()
        conn.execute("DELETE FROM settings WHERE key = ?", (_MENU_ORDER_SETTING_KEY,))
        conn.commit()
        conn.close()
        empty = _empty_menu_preferences()
        empty["ok"] = True
        return jsonify(empty)

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not any(key in data for key in ("order", "hidden", "preset")):
        return jsonify({"error": "A menu order, hidden list, or preset is required."}), 400

    prefs = _load_menu_preferences()
    if "order" in data:
        error = _menu_order_validation_error(data["order"])
        if error:
            return jsonify({"error": error}), 400
        prefs["order"] = data["order"]
    if "hidden" in data:
        error = _hidden_validation_error(data["hidden"])
        if error:
            return jsonify({"error": error}), 400
        prefs["hidden"] = _normalize_hidden_ids(data["hidden"])
    if "preset" in data:
        if data["preset"] not in (None, "", "none") and data["preset"] not in _KNOWN_MENU_PRESETS:
            return jsonify({"error": "preset must be income-tracker, cef-analyst, options-overlay, or empty."}), 400
        prefs["preset"] = _normalize_preset(data["preset"])

    serialized = json.dumps(prefs, separators=(",", ":"), sort_keys=True)
    conn = _app.get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (_MENU_ORDER_SETTING_KEY, serialized),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, **prefs})

@_route("/api/single-stock-etfs", methods=["GET"])
def get_single_stock_etfs():
    """Return built-in and user-added single-stock ETFs."""
    conn = _app.get_connection()
    row = conn.execute("SELECT value FROM settings WHERE key = 'single_stock_etfs'").fetchone()
    conn.close()
    user_added = []
    if row and row["value"]:
        user_added = [t.strip().upper() for t in row["value"].split(",") if t.strip()]
    return jsonify({
        "builtin": sorted(_app._DEFAULT_SINGLE_STOCK_ETFS),
        "user_added": sorted(set(user_added)),
    })


@_route("/api/single-stock-etfs", methods=["POST"])
def save_single_stock_etfs():
    """Save user-added single-stock ETF tickers."""
    data = request.get_json() or {}
    tickers = data.get("tickers", [])
    # Normalize and deduplicate, exclude any already in defaults
    cleaned = sorted({t.strip().upper() for t in tickers if t.strip()} - _app._DEFAULT_SINGLE_STOCK_ETFS)
    value = ",".join(cleaned)
    conn = _app.get_connection()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                 ("single_stock_etfs", value))
    conn.commit()
    conn.close()
    _app._invalidate_single_stock_etf_caches()
    return jsonify({"ok": True, "user_added": cleaned})


@_route("/api/settings", methods=["GET"])
def get_settings():
    conn = _app.get_connection()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    out = {}
    for r in rows:
        k = r["key"]
        v = r["value"]
        # Mask sensitive keys
        if "key" in k.lower() or "secret" in k.lower():
            out[k] = v[:4] + "..." + v[-4:] if v and len(v) > 8 else "***"
        else:
            out[k] = v
    return jsonify(out)


@_route("/api/settings", methods=["POST"])
def save_settings():
    data = request.get_json() or {}
    conn = _app.get_connection()
    for k, v in data.items():
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, str(v)))
    conn.commit()
    conn.close()
    if "nav_benchmark_overrides" in data:
        _app._NAV_BENCHMARK_OVERRIDE_CACHE.update({"ts": 0, "data": {}})
        _app._PORTFOLIO_COVERAGE_CACHE.clear()
    if _app.PRICE_REUSE_ENABLED_KEY in data or _app.PRICE_REUSE_TTL_KEY in data:
        # Written through the generic settings endpoint rather than its own
        # route; the gateway still has to be told, or the change does nothing
        # until the next restart.
        _app._load_price_reuse_policy()
    return jsonify({"ok": True})


def _fx_age_seconds(timestamp):
    if not timestamp:
        return None
    try:
        parsed = datetime.datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.timezone.utc)
        return max(0, int((datetime.datetime.now(datetime.timezone.utc) - parsed).total_seconds()))
    except (TypeError, ValueError):
        return None


def _with_fx_override(payload, stored):
    live_rate = _app._valid_fx_rate(payload.get("rate"))
    manual_rate = _app._valid_fx_rate(stored.get("usd_cad_manual_rate"))
    result = dict(payload)
    result.update({
        "live_rate": live_rate,
        "manual_rate": manual_rate,
        "live_updated_at": payload.get("updated_at"),
        "manual_updated_at": stored.get("usd_cad_manual_updated_at"),
        "mode": "manual" if manual_rate else "live",
        "cache_ttl_seconds": _app._FX_RATE_TTL_SEC,
    })
    if manual_rate:
        result.update({
            "rate": manual_rate,
            "source": "Manual override",
            "updated_at": stored.get("usd_cad_manual_updated_at") or payload.get("updated_at"),
            "stale": False,
        })
    result["cache_age_seconds"] = _fx_age_seconds(result.get("updated_at"))
    return result


@_route("/api/exchange-rates/usd-cad", methods=["GET", "POST"])
def get_usd_cad_exchange_rate():
    if request.method == "POST":
        data = request.get_json() or {}
        manual_value = data.get("manual_rate")
        conn = _app.get_connection()
        if manual_value in (None, ""):
            conn.execute("DELETE FROM settings WHERE key IN ('usd_cad_manual_rate', 'usd_cad_manual_updated_at')")
        else:
            manual_rate = _app._valid_fx_rate(manual_value)
            if manual_rate is None:
                conn.close()
                return jsonify({"error": "Manual USD/CAD rate must be between 0.5 and 2.5."}), 400
            now = datetime.datetime.now(datetime.timezone.utc).isoformat()
            conn.executemany(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                [("usd_cad_manual_rate", str(manual_rate)), ("usd_cad_manual_updated_at", now)],
            )
        conn.commit()
        conn.close()
        _app._FX_RATE_CACHE.clear()

    force_refresh = request.args.get("refresh", "").lower() in {"1", "true", "yes"}
    cached = None if force_refresh else _app._cache_get(_app._FX_RATE_CACHE, "USD_CAD", ttl=_app._FX_RATE_TTL_SEC)
    if cached is not None:
        cached_payload = dict(cached)
        cached_payload["cached"] = True
        cached_payload["cache_age_seconds"] = _fx_age_seconds(cached_payload.get("updated_at"))
        return jsonify(cached_payload)

    stored = _app._fx_settings()
    stored_rate = _app._valid_fx_rate(stored.get("usd_cad_rate"))
    stored_updated_at = stored.get("usd_cad_rate_updated_at")
    stored_age = _fx_age_seconds(stored_updated_at)

    if not force_refresh and stored_rate and stored_age is not None and stored_age <= _app._FX_RATE_TTL_SEC:
        payload = _with_fx_override({
            "base": "USD", "quote": "CAD", "rate": stored_rate,
            "as_of": stored.get("usd_cad_rate_as_of"),
            "updated_at": stored_updated_at,
            "source": stored.get("usd_cad_rate_source") or "Yahoo Finance",
            "stale": False, "cached": True,
        }, stored)
        _app._cache_set(_app._FX_RATE_CACHE, "USD_CAD", payload)
        return jsonify(payload)

    try:
        raw = _app._chunked_yf_download(
            "CAD=X",
            period="5d",
            interval="1d",
            auto_adjust=False,
            progress=False,
        )
        if raw is None or raw.empty or "Close" not in raw.columns.get_level_values(0):
            raise ValueError("USD/CAD market data was empty")

        close = raw["Close"]
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0]
        close = pd.to_numeric(close, errors="coerce").dropna()
        if close.empty:
            raise ValueError("USD/CAD close price was unavailable")

        rate = float(close.iloc[-1])
        if not 0.5 < rate < 2.5:
            raise ValueError("USD/CAD rate was outside the expected range")
        last_index = close.index[-1]
        as_of = last_index.date().isoformat() if hasattr(last_index, "date") else str(last_index)[:10]
        updated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        live_payload = {
            "base": "USD",
            "quote": "CAD",
            "rate": rate,
            "as_of": as_of,
            "updated_at": updated_at,
            "source": "Yahoo Finance",
            "stale": False,
            "cached": False,
        }

        conn = _app.get_connection()
        conn.executemany(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            [
                ("usd_cad_rate", str(rate)),
                ("usd_cad_rate_as_of", as_of),
                ("usd_cad_rate_updated_at", updated_at),
                ("usd_cad_rate_source", "Yahoo Finance"),
            ],
        )
        conn.commit()
        conn.close()
        stored.update({"usd_cad_rate": str(rate), "usd_cad_rate_as_of": as_of,
                       "usd_cad_rate_updated_at": updated_at, "usd_cad_rate_source": "Yahoo Finance"})
        payload = _with_fx_override(live_payload, stored)
        _app._cache_set(_app._FX_RATE_CACHE, "USD_CAD", payload)
        return jsonify(payload)
    except Exception as exc:
        manual_rate = _app._valid_fx_rate(stored.get("usd_cad_manual_rate"))
        if stored_rate or manual_rate:
            payload = _with_fx_override({
                "base": "USD",
                "quote": "CAD",
                "rate": stored_rate or manual_rate,
                "as_of": stored.get("usd_cad_rate_as_of"),
                "updated_at": stored_updated_at,
                "source": stored.get("usd_cad_rate_source") or "Cached rate",
                "stale": True,
                "cached": True,
                "refresh_error": str(exc),
            }, stored)
            _app._cache_set(_app._FX_RATE_CACHE, "USD_CAD", payload)
            return jsonify(payload)
        return jsonify({
            "error": "USD/CAD exchange rate is unavailable.",
            "detail": str(exc),
        }), 503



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
