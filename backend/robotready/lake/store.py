"""One external working directory per source, permissions and model configuration."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
BEGIN;
CREATE TABLE config(document TEXT NOT NULL);
CREATE TABLE images(
 id INTEGER PRIMARY KEY, path TEXT UNIQUE, sha TEXT, metadata TEXT NOT NULL, pose TEXT NOT NULL,
 state TEXT CHECK(state IN ('pending','running','failed','done')), attempts INTEGER DEFAULT 0,
 error TEXT, changed TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX queue ON images(state,id);
CREATE INDEX content ON images(sha);
CREATE TABLE results(sha TEXT PRIMARY KEY, observation TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE matches(
 image INTEGER PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE, segment TEXT, status TEXT,
 candidates TEXT, reviewed TEXT);
CREATE INDEX segment_images ON matches(segment,image);
CREATE VIRTUAL TABLE locations USING rtree(id,west,east,south,north);
CREATE TABLE events(id INTEGER PRIMARY KEY, action TEXT, detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
PRAGMA user_version=1;
COMMIT;
"""


def setup(root, home):
    if not root.is_dir() or root == home or home in root.parents or root in home.parents:
        raise ValueError("Use disjoint source and lake directories")
    if any((p / ".git").exists() for p in (home, *home.parents)):
        raise ValueError("Lake must be outside Git")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ["optimized", "thumbnails", "tiles", "assessments", "logs"]:
        path = home / name
        path.mkdir(exist_ok=True)
        if path.resolve() != path:
            raise ValueError("Do not redirect output directories")
    for name in ["index.sqlite", "writer.lock", "index.sqlite-wal", "index.sqlite-shm", "index.sqlite-journal"]:
        file = home / name
        if file.is_symlink() or (file.exists() and file.stat().st_nlink != 1):
            raise ValueError("Unsafe output link")


@contextmanager
def lock(home):
    # OS releases this lock after a crash. Readers use a separate read-only URI.
    with (home / "writer.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


@contextmanager
def writer(home, config):
    with lock(home):
        db = sqlite3.connect(home / "index.sqlite")
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not version:
                db.executescript(SCHEMA)
            elif version != 1:
                raise ValueError("Unsupported lake schema")
            old = db.execute("SELECT document FROM config").fetchone()
            if old and json.loads(old[0]) != config:
                raise ValueError("Source, rights, region or pipeline changed. Select a new lake.")
            db.execute("PRAGMA journal_mode=WAL")
            with db:
                if not old:
                    db.execute("INSERT INTO config VALUES (?)", (json.dumps(config),))
                db.execute("UPDATE images SET state='pending',attempts=max(0,attempts-1) WHERE state='running'")
            yield db
        finally:
            db.close()


def index(db, key, sha, meta, pose, error):
    metadata, coords = json.dumps(meta, sort_keys=True), pose.model_dump_json()
    # A newer reader can add provenance without changing the effective camera pose.
    # Preserve completed inference and any manual review in that case.
    if not error and db.execute("""UPDATE images SET metadata=?,changed=CURRENT_TIMESTAMP
        WHERE path=? AND sha=? AND pose=? AND state='done' AND metadata!=?""",
        (metadata, key, sha, coords, metadata)).rowcount:
        return
    row = db.execute("""INSERT INTO images(path,sha,metadata,pose,state,error) VALUES (?,?,?,?,?,?)
        ON CONFLICT(path) DO UPDATE SET sha=excluded.sha,metadata=excluded.metadata,
        pose=excluded.pose,state=excluded.state,error=excluded.error,attempts=0,changed=CURRENT_TIMESTAMP
        WHERE sha IS NOT excluded.sha OR metadata!=excluded.metadata OR pose!=excluded.pose
        OR (error IS NOT NULL AND attempts=0 AND excluded.error IS NULL) RETURNING id""",
        (key, sha, metadata, coords, "failed" if error else "pending", error)).fetchone()
    if row:
        db.execute("DELETE FROM matches WHERE image=?", (row[0],))
        db.execute("DELETE FROM locations WHERE id=?", (row[0],))
        if pose.lon is not None and not error:
            db.execute("INSERT INTO locations VALUES (?,?,?,?,?)",
                       (row[0], pose.lon, pose.lon, pose.lat, pose.lat))


def backup(db, dest):
    with dest.open("xb"):
        pass
    copy = sqlite3.connect(dest)
    try:
        db.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Backup failed integrity check")
    finally:
        copy.close()
