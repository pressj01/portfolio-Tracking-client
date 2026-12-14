"""Fundamentals watchlist

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import re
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


# ── Fundamentals watchlist ────────────────────────────────────────────────────
# fundamentals.py does the math. Yahoo always; Tiingo's statements on top when
# Tiingo is enabled. Each stock is fetched at most once a day and cached in
# fundamentals_cache, so reopening the tab is instant.

_fundamentals_lock = threading.Lock()


def _fundamentals_rows(symbols, force=False):
    import fundamentals as fd
    from concurrent.futures import ThreadPoolExecutor

    def one(sym):
        conn = _app.get_connection()
        try:
            rec, note = fd.load_record(conn, sym, force=force)
            conn.commit()
            return sym, rec, note
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, symbols))
    rows, notes = [], []
    for sym, rec, note in results:
        if note:
            notes.append(note)
        if rec:
            rows.append(fd.compute_metrics(rec))
        else:
            rows.append(dict(symbol=sym, missing=True))
    return rows, notes


@_route("/api/fundamentals/watchlist", methods=["GET", "POST"])
def fundamentals_watchlist_symbols_api():
    """The watchlist's symbols only, without building each stock's numbers:
    GET reads it, POST {add: sym} adds one. Used by other screens (the Breadth
    holdings table) to offer "+ Watchlist"; the Fundamentals tab fetches the new
    stock's figures the next time it opens."""
    import fundamentals as fd

    body = request.get_json(silent=True) or {} if request.method == "POST" else {}
    add = str(body.get("add") or "").strip().upper()
    with _fundamentals_lock:
        conn = _app.get_connection()
        try:
            fd.ensure_tables(conn)
            syms = fd.watchlist(conn)
            if add and add not in syms:
                if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", add):
                    return jsonify({"error": f"{add} does not look like a ticker."}), 400
                if len(syms) >= fd.WATCHLIST_MAX:
                    return jsonify({"error": f"The watchlist holds {fd.WATCHLIST_MAX} stocks; remove one first."}), 400
                syms.append(add)
                fd.save_watchlist(conn, syms)
                conn.commit()
            return jsonify({"symbols": syms, "max": fd.WATCHLIST_MAX})
        finally:
            conn.close()


@_route("/api/fundamentals", methods=["GET", "POST"])
def fundamentals_watchlist_api():
    """GET: the watchlist with every metric. POST {add: sym} / {remove: sym} /
    {refresh: true} changes it and returns the same payload."""
    import fundamentals as fd
    import market_data_provider as mdp

    body = request.get_json(silent=True) or {} if request.method == "POST" else {}
    force = body.get("refresh") is True
    with _fundamentals_lock:
        conn = _app.get_connection()
        try:
            fd.ensure_tables(conn)
            syms = fd.watchlist(conn)
            add = str(body.get("add") or "").strip().upper()
            remove = str(body.get("remove") or "").strip().upper()
            if add:
                if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", add):
                    return jsonify({"error": f"{add} does not look like a ticker."}), 400
                if add not in syms and len(syms) >= fd.WATCHLIST_MAX:
                    return jsonify({"error": f"The watchlist holds {fd.WATCHLIST_MAX} stocks; remove one first."}), 400
                if add not in syms:
                    syms.append(add)
            if remove and remove in syms:
                syms.remove(remove)
            if add or remove:
                fd.save_watchlist(conn, syms)
                conn.commit()
        finally:
            conn.close()
        try:
            rows, notes = _fundamentals_rows(syms, force=force)
        except Exception as e:
            _app.app.logger.exception("Fundamentals failed")
            return jsonify({"error": str(e)}), 502
        if add and any(r.get("symbol") == add and r.get("missing") for r in rows):
            conn = _app.get_connection()
            try:
                fd.save_watchlist(conn, [s for s in syms if s != add])
                conn.commit()
            finally:
                conn.close()
            return jsonify({"error": f"No data found for {add}."}), 404
        tiingo = False
        try:
            tiingo = mdp.tiingo_enabled()
        except Exception:
            pass
        return jsonify({"rows": rows, "notes": notes, "max": fd.WATCHLIST_MAX, "tiingo_enabled": tiingo,
                        "generated_at": time.strftime("%Y-%m-%d %H:%M")})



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
