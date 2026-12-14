"""Import Backup / Restore

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import os

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Import Backup / Restore ───────────────────────────────────────────────────

import glob as _glob
import re as _re
_MAX_BACKUPS_PER_PROFILE = 5  # Keep at most this many backups per profile (None = untagged group)
_BACKUP_PREFIX = "portfolio_backup_"
_LEGACY_BACKUP_PREFIX = "portfolio_pre_import_"
# Tagged form: portfolio_backup_p<profile_id>_<timestamp>.db
_TAGGED_BACKUP_RE = _re.compile(r"^portfolio_backup_p(\d+)_(\d{8}_\d{6})\.db$")
# Untagged form: portfolio_backup_<timestamp>.db (also legacy portfolio_pre_import_<timestamp>.db)
_UNTAGGED_BACKUP_RE = _re.compile(r"^(?:portfolio_backup_|portfolio_pre_import_)(\d{8}_\d{6})\.db$")


def _parse_backup_filename(filename):
    """Return (profile_id_or_None, timestamp_str) for a recognised backup filename, else None."""
    m = _TAGGED_BACKUP_RE.match(filename)
    if m:
        return int(m.group(1)), m.group(2)
    m = _UNTAGGED_BACKUP_RE.match(filename)
    if m:
        return None, m.group(1)
    return None


def _database_backup_timestamp_part(filename):
    parsed = _parse_backup_filename(filename)
    return parsed[1] if parsed else None


def _profile_label_lookup():
    """Return {profile_id: name} for labelling backup rows."""
    try:
        conn = _app.get_connection()
        try:
            rows = conn.execute("SELECT id, name FROM profiles").fetchall()
        finally:
            conn.close()
    except Exception:
        return {}
    out = {}
    for r in rows:
        pid = r["id"] if isinstance(r, dict) else r[0]
        name = r["name"] if isinstance(r, dict) else r[1]
        out[pid] = name
    return out


@_route("/api/import/backups", methods=["GET"])
def list_import_backups():
    """List available database backups."""
    if not os.path.isdir(_app._BACKUP_DIR):
        return jsonify({"backups": []})
    backups = _app._database_backup_paths(reverse=True)
    profile_names = _profile_label_lookup()
    result = []
    for bp in backups:
        fname = os.path.basename(bp)
        size_mb = round(os.path.getsize(bp) / (1024 * 1024), 1)
        parsed = _parse_backup_filename(fname)
        if parsed:
            profile_id, ts_part = parsed
        else:
            profile_id, ts_part = None, fname
        try:
            from datetime import datetime as _dt
            dt = _dt.strptime(ts_part, "%Y%m%d_%H%M%S")
            label = dt.strftime("%Y-%m-%d %I:%M:%S %p")
        except ValueError:
            label = ts_part
        if profile_id is not None:
            profile_label = profile_names.get(profile_id) or f"Profile {profile_id}"
        else:
            profile_label = "All profiles"
        result.append({
            "filename": fname,
            "label": label,
            "size_mb": size_mb,
            "profile_id": profile_id,
            "profile_label": profile_label,
        })
    return jsonify({"backups": result})


@_route("/api/import/restore", methods=["POST"])
def restore_import_backup():
    """Restore the database from a backup without replaying leftover WAL.

    Expects JSON: {"filename": "portfolio_backup_20260414_120000.db"}
    Legacy portfolio_pre_import_* backup filenames are also accepted.
    """
    data = request.get_json(force=True)
    fname = data.get("filename", "")
    if not fname or ".." in fname or "/" in fname or "\\" in fname:
        return jsonify({"error": "Invalid filename"}), 400
    if _database_backup_timestamp_part(fname) is None:
        return jsonify({"error": "Invalid backup filename"}), 400
    backup_path = os.path.join(_app._BACKUP_DIR, fname)
    if not os.path.isfile(backup_path):
        return jsonify({"error": "Backup file not found"}), 404

    try:
        _app.sqlite_restore(backup_path, _app.DB_PATH)
    except Exception as e:
        return jsonify({"error": f"Restore failed: {e}"}), 500

    # A restored backup may predate the current schema. Force the normal
    # before-request migration to run on the next API call.
    _app.app._db_initialized = False
    _app._clear_dividend_event_caches()
    _app._clear_market_data_memory_caches()
    return jsonify({"message": f"Database restored from {fname}. Refresh your browser to see the changes."})


@_route("/api/backups", methods=["GET"])
def list_all_backups():
    """List ALL database backups including pre-operation snapshots."""
    if not os.path.isdir(_app._BACKUP_DIR):
        return jsonify({"backups": [], "directory": _app._BACKUP_DIR})
    files = sorted(
        _glob.glob(os.path.join(_app._BACKUP_DIR, "*.db")),
        key=lambda p: os.path.getmtime(p),
        reverse=True,
    )
    result = []
    for bp in files:
        fname = os.path.basename(bp)
        try:
            size_mb = round(os.path.getsize(bp) / (1024 * 1024), 1)
        except OSError:
            size_mb = 0
        from datetime import datetime as _dt
        try:
            mtime = os.path.getmtime(bp)
            label = _dt.fromtimestamp(mtime).strftime("%Y-%m-%d %I:%M:%S %p")
        except Exception:
            label = fname
        kind = "auto"
        if "before_" in fname:
            kind = "pre-operation"
        result.append({
            "filename": fname,
            "label": label,
            "size_mb": size_mb,
            "kind": kind,
        })
    return jsonify({"backups": result, "directory": _app._BACKUP_DIR})


@_route("/api/backups/<filename>", methods=["DELETE"])
def delete_backup(filename):
    """Delete a specific database backup file."""
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        return jsonify({"error": "Invalid filename"}), 400
    if not filename.endswith(".db"):
        return jsonify({"error": "Invalid backup filename"}), 400
    backup_path = os.path.join(_app._BACKUP_DIR, filename)
    if not os.path.isfile(backup_path):
        return jsonify({"error": "Backup file not found"}), 404
    try:
        os.remove(backup_path)
    except OSError as e:
        return jsonify({"error": f"Delete failed: {e}"}), 500
    _app.remove_sidecars(backup_path)
    return jsonify({"message": f"Deleted {filename}."})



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
