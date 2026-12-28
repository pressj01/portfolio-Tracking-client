"""Read-only portfolio backup inspection. Verification dates stay outside the DB."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from db_backup import remove_sidecars


class InvalidBackup(ValueError):
    pass


def summary(path, verify=False):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        if verify and db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise InvalidBackup()
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"profiles", "all_account_info", "transactions"} <= tables:
            raise InvalidBackup()
        if verify and "schema_migrations" in tables:
            from schema_migrations import MIGRATIONS
            versions = {r[0] for r in db.execute("SELECT version FROM schema_migrations")}
            if versions - {m.version for m in MIGRATIONS}:
                raise InvalidBackup()
        profiles = {
            pid: {"id": pid, "name": name, "holdings": 0, "transactions": 0}
            for pid, name in db.execute("SELECT id, name FROM profiles ORDER BY id")
        }
        if not profiles:
            raise InvalidBackup()
        totals = {"portfolios": len(profiles)}
        for table, key in (("all_account_info", "holdings"), ("transactions", "transactions")):
            totals[key] = 0
            for pid, count in db.execute(f"SELECT profile_id, COUNT(*) FROM {table} GROUP BY profile_id"):
                row = profiles.setdefault(pid, {"id": pid, "name": f"Unassigned profile {pid}",
                                                "holdings": 0, "transactions": 0})
                row[key] = count
                totals[key] += count
        return {**totals, "profiles": list(profiles.values())}


def fingerprint(path):
    # Include any outstanding WAL writes. Ignore the transient shared-memory index.
    result = []
    for file in (Path(path), Path(str(path) + "-wal")):
        try:
            stat = file.stat()
        except FileNotFoundError:
            continue
        if stat.st_size:
            result.append([stat.st_size, stat.st_mtime_ns, stat.st_ino])
    return result


def last_verified(path):
    try:
        stamp, date = json.loads(Path(path + ".verified").read_text(encoding="utf8"))
        if stamp == fingerprint(path) and isinstance(date, str):
            return date
    except (OSError, ValueError, TypeError):
        pass
    return None


def verify_backup(path):
    stamp = fingerprint(path)
    counts = summary(path, verify=True)
    if fingerprint(path) != stamp:
        raise InvalidBackup()
    date = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        Path(path + ".verified").write_text(json.dumps([stamp, date]), encoding="utf8")
    except OSError:
        pass  # A read-only backup can still be verified.
    return counts, date, stamp


def publish_verified(candidate, target):
    """Publish a checked copy atomically, then carry over its optional date."""
    os.replace(candidate, target)
    remove_sidecars(target)
    try:
        os.replace(candidate + ".verified", target + ".verified")
    except OSError:
        pass  # A stale verification date is ignored by fingerprint.


def review_id(filename, stamp, current, backup):
    payload = json.dumps([filename, stamp, current, backup], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()
