from contextlib import closing
from pathlib import Path
import sqlite3

from flask import Flask
import pytest

import app
from backup_preview import last_verified, summary
from routes import import_backup as routes


def execute(path, sql):
    with closing(sqlite3.connect(path)) as db:
        db.executescript(sql)


@pytest.fixture
def client(tmp_path, monkeypatch):
    live = str(tmp_path / "live.db")
    execute(live, """
        PRAGMA journal_mode=WAL;
        CREATE TABLE profiles(id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE all_account_info(profile_id INTEGER, ticker TEXT);
        CREATE TABLE transactions(profile_id INTEGER, ticker TEXT);
        INSERT INTO profiles VALUES(1, 'Original'), (2, 'Empty');
        INSERT INTO all_account_info VALUES(1, 'AAA');
        INSERT INTO transactions VALUES(1, 'AAA'), (1, 'BBB');
    """)
    monkeypatch.setattr(app, "DB_PATH", live)
    monkeypatch.setattr(app, "_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr(app, "get_connection", lambda: sqlite3.connect(live))
    monkeypatch.setattr(routes, "_app", app)
    server = Flask(__name__)
    monkeypatch.setattr(app, "app", server)
    routes.register_routes(app)
    path = app._create_import_backup(1)
    assert path and last_verified(path)
    execute(live, """
        DELETE FROM profiles WHERE id=2;
        UPDATE profiles SET name='Renamed';
        INSERT INTO profiles VALUES(3, 'New');
        INSERT INTO all_account_info VALUES(3, 'BBB');
    """)
    return server.test_client(), Path(path)


def preview(http, path):
    return http.post("/api/import/restore/preview", json={"filename": path.name})


def restore(http, path, review):
    return http.post("/api/import/restore", json={"filename": path.name, "review_id": review})


def test_preview_restore_and_undo(client):
    http, path = client
    assert restore(http, path, None).status_code == 409
    before = summary(app.DB_PATH)
    info = preview(http, path).get_json()
    assert info["current"] == before
    assert before["holdings"] == 2
    assert info["backup"]["profiles"] == [
        dict(id=1, name="Original", holdings=1, transactions=2),
        dict(id=2, name="Empty", holdings=0, transactions=0),
    ]
    assert info["backup"]["portfolios"] == 2
    assert summary(app.DB_PATH) == before
    result = restore(http, path, info["review_id"])
    assert result.status_code == 200, result.data
    assert summary(app.DB_PATH) == info["backup"]
    recovery = path.parent / result.json["recovery"]
    row = next(b for b in http.get("/api/import/backups").json["backups"]
               if b["filename"] == recovery.name)
    assert row["recovery"] and row["last_verified"]
    assert summary(recovery) == before
    assert restore(http, recovery, preview(http, recovery).json["review_id"]).status_code == 200
    assert summary(app.DB_PATH) == before


@pytest.mark.parametrize("change", ["current", "backup", "damage", "snapshot"])
def test_restore_stops_safely(client, change, monkeypatch):
    http, path = client
    review = preview(http, path).json["review_id"]
    if change == "current":
        execute(app.DB_PATH, "INSERT INTO profiles VALUES(4, 'Newer')")
    elif change == "backup":
        execute(path, "UPDATE transactions SET ticker='XXX'")
    elif change == "damage":
        path.write_bytes(b"bad")
        assert not last_verified(str(path))
        assert preview(http, path).status_code == 422
    else:
        def fail_snapshot(*args):
            raise OSError("no space")
        monkeypatch.setattr(routes, "verify_backup", fail_snapshot)
    before = summary(app.DB_PATH)
    assert restore(http, path, review).status_code == {
        "current": 409, "backup": 409, "damage": 422, "snapshot": 500
    }[change]
    assert summary(app.DB_PATH) == before


def test_legacy_and_invalid_files(client):
    http, path = client
    legacy = path.with_name("portfolio_pre_import_20250412_100000.db")
    path.rename(legacy)
    assert preview(http, legacy).status_code == 200
    execute(legacy, "DROP TABLE transactions")
    assert preview(http, legacy).status_code == 422
    for name in ("../" + legacy.name, "other.db", 6):
        assert http.post("/api/import/restore/preview", json={"filename": name}).status_code == 400


def test_full_schema_verifies(tmp_path, monkeypatch):
    from database import ensure_tables_exist
    path = str(tmp_path / "fresh.db")
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        ensure_tables_exist(db)
        db.commit()
    monkeypatch.setattr(app, "DB_PATH", path)
    monkeypatch.setattr(app, "_BACKUP_DIR", str(tmp_path / "backups"))
    backup = app._create_import_backup()
    assert backup and last_verified(backup)
    assert summary(backup, verify=True) == summary(path)


def test_write_during_recovery_prevents_restore(client, monkeypatch):
    http, path = client
    review = preview(http, path).json["review_id"]
    verify = routes.verify_backup

    def concurrent_write(candidate):
        result = verify(candidate)
        execute(app.DB_PATH, "UPDATE transactions SET ticker='AAA'")
        return result

    monkeypatch.setattr(routes, "verify_backup", concurrent_write)
    assert restore(http, path, review).status_code == 409
    assert summary(app.DB_PATH)["profiles"][0]["name"] == "Renamed"
    assert not list(path.parent.glob("*before_restore*.db"))


def test_recovery_retention_is_independent(client, monkeypatch):
    http, path = client
    monkeypatch.setattr(routes, "_MAX_BACKUPS_PER_PROFILE", 1)
    snapshots = []
    for _ in range(2):
        review = preview(http, path).json["review_id"]
        snapshots.append(path.parent / restore(http, path, review).json["recovery"])
    assert path.exists()
    assert not snapshots[0].exists()
    assert not Path(str(snapshots[0]) + ".verified").exists()
    assert last_verified(str(snapshots[1]))
    assert http.delete("/api/backups/" + snapshots[1].name).status_code == 200
    assert not Path(str(snapshots[1]) + ".verified").exists()


def test_locked_file_fallback_uses_verified_copy(client, monkeypatch):
    http, path = client
    review = preview(http, path).json["review_id"]
    replace = routes.os.replace

    def locked_live(source, dest):
        if dest == app.DB_PATH:
            raise PermissionError()
        return replace(source, dest)

    monkeypatch.setattr(routes.os, "replace", locked_live)
    assert restore(http, path, review).status_code == 200
    assert summary(app.DB_PATH) == summary(path)



def test_failed_automatic_verification_does_not_publish_or_prune(client, monkeypatch):
    _, path = client
    before = summary(path)

    def reject(candidate):
        raise sqlite3.DatabaseError()

    monkeypatch.setattr(app, "verify_backup", reject)
    assert app._create_import_backup(1) is None
    assert list(path.parent.glob("*.db")) == [path]
    assert summary(path) == before
    assert last_verified(str(path))
