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
import sqlite3
import tempfile
import threading
from contextlib import closing
from datetime import datetime

from db_backup import install_staged_restore, stage_restore
from backup_preview import (
    InvalidBackup, fingerprint, last_verified, publish_verified, review_id, summary, verify_backup,
)

_restore_lock = threading.Lock()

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


_RECOVERY_RE = _re.compile(r"portfolio_backup_before_restore_(\d{8}_\d{6})_\d{6}\.db")


def is_recovery(filename):
    return bool(_RECOVERY_RE.fullmatch(filename))


def remove_verification(path):
    try:
        os.remove(path + ".verified")
    except OSError:
        pass


def _parse_backup_filename(filename):
    """Return (profile_id_or_None, timestamp_str) for a recognised backup filename, else None."""
    m = _TAGGED_BACKUP_RE.fullmatch(filename)
    if m:
        return int(m.group(1)), m.group(2)
    m = _UNTAGGED_BACKUP_RE.fullmatch(filename) or _RECOVERY_RE.fullmatch(filename)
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
        parsed = _parse_backup_filename(fname)
        if not parsed or os.path.islink(bp):
            continue
        profile_id, ts_part = parsed
        try:
            size_mb = round(os.path.getsize(bp) / (1024 * 1024), 1)
        except OSError:
            continue
        try:
            dt = datetime.strptime(ts_part, "%Y%m%d_%H%M%S")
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
            "recovery": is_recovery(fname),
            "last_verified": last_verified(bp),
        })
    return jsonify({"backups": result})


def _requested_backup(data):
    name = data.get("filename") if isinstance(data, dict) else None
    if not isinstance(name, str) or not _parse_backup_filename(name):
        return None, (jsonify(error="Invalid backup filename"), 400)
    path = os.path.join(_app._BACKUP_DIR, name)
    if not os.path.isfile(path) or os.path.islink(path):
        return None, (jsonify(error="Backup file not found"), 404)
    return path, None


_INVALID = "Backup verification failed. The file is damaged or incompatible with this app."
_STALE = "The backup or current profile counts changed. Preview again before restoring."


@_route("/api/import/restore/preview", methods=["POST"])
def preview_import_backup():
    path, error = _requested_backup(request.get_json(force=True))
    if error:
        return error
    try:
        backup, date, stamp = verify_backup(path)
    except (InvalidBackup, OSError, sqlite3.Error):
        return jsonify(error=_INVALID), 422
    try:
        current = summary(_app.DB_PATH)
    except (InvalidBackup, OSError, sqlite3.Error):
        return jsonify(error="Could not read the current database."), 409
    return jsonify(current=current, backup=backup, last_verified=date,
                   review_id=review_id(os.path.basename(path), stamp, current, backup))


def _prune_recovery():
    paths = sorted(_glob.glob(os.path.join(_app._BACKUP_DIR, "portfolio_backup_before_restore_*.db")),
                   reverse=True)
    for old in [p for p in paths if is_recovery(os.path.basename(p))][_MAX_BACKUPS_PER_PROFILE:]:
        try:
            os.remove(old)
            _app.remove_sidecars(old)
            remove_verification(old)
        except OSError:
            pass


@_route("/api/import/restore", methods=["POST"])
def restore_import_backup():
    data = request.get_json(force=True)
    path, error = _requested_backup(data)
    if error:
        return error
    if not data.get("review_id"):
        return jsonify(error="Preview the backup before restoring."), 409
    if not _restore_lock.acquire(blocking=False):
        return jsonify(error="A restore is already in progress."), 409
    try:
        return _restore_reviewed(path, data)
    except OSError:
        return jsonify(error="Could not access restore files. Check disk space and permissions."), 500
    finally:
        _restore_lock.release()


def _restore_reviewed(path, data):
    # Pin a private copy. A concurrent import or deletion cannot substitute
    # another file between the integrity check and SQLite's restore.
    # Ignore cleanup errors: on Windows, a scanner can briefly lock a temporary file
    # after the restore has succeeded. Raising then would report a completed restore
    # as a failure and skip the migration reset and cache clearing below.
    with tempfile.TemporaryDirectory(dir=_app._BACKUP_DIR, ignore_cleanup_errors=True) as folder:
        staged = os.path.join(folder, "selected.db")
        try:
            stamp = fingerprint(path)
            stage_restore(path, staged)
            backup = summary(staged, verify=True)
            if fingerprint(path) != stamp:
                return jsonify(error=_STALE), 409
        except (InvalidBackup, OSError, sqlite3.Error):
            return jsonify(error=_INVALID), 422

        recovery = datetime.now().strftime("portfolio_backup_before_restore_%Y%m%d_%H%M%S_%f.db")
        target = os.path.join(_app._BACKUP_DIR, recovery)
        candidate = os.path.join(folder, "recovery.db")
        try:
            with closing(sqlite3.connect(_app.DB_PATH)) as observer:
                version = observer.execute("PRAGMA data_version").fetchone()
                current = summary(_app.DB_PATH)
                if review_id(data["filename"], stamp, current, backup) != data["review_id"]:
                    return jsonify(error=_STALE), 409
                _app.sqlite_backup(_app.DB_PATH, candidate)
                saved, _, _ = verify_backup(candidate)
                if saved != current or observer.execute("PRAGMA data_version").fetchone() != version:
                    return jsonify(error=_STALE), 409
                publish_verified(candidate, target)
        except (InvalidBackup, OSError, sqlite3.Error):
            return jsonify(error="Could not create and verify the recovery snapshot. Restore cancelled."), 500
        try:
            install_staged_restore(staged, _app.DB_PATH)
        except (OSError, sqlite3.Error):
            return jsonify(error=f"Restore failed. Recovery snapshot saved as {recovery}."), 500

    _app.app._db_initialized = False
    _app._clear_dividend_event_caches()
    _app._clear_market_data_memory_caches()
    _prune_recovery()
    return jsonify(message="Database restored.", recovery=recovery)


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
    remove_verification(backup_path)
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
