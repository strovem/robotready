"""Local, append-only human notes, isolated from vision results and routing evidence."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StreetNote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    image: int = Field(gt=0, le=2**63-1)
    yaw: int = Field(ge=0, lt=360)
    version: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: int = Field(ge=0, le=2**63-1)
    decision: Literal["visible", "not_visible", "uncertain", "reset"]
    way: str | None = Field(default=None, pattern=r"^[0-9]{1,20}$")
    side: Literal["N", "NE", "E", "SE", "S", "SW", "W", "NW"] | None = None

    @model_validator(mode="after")
    def validate_side(self):
        if self.side and (not self.way or self.decision != "visible"):
            raise ValueError("Only a visible sidewalk on a selected street can have a map side")
        if self.decision == "reset" and self.way:
            raise ValueError("Reset clears the street selection")
        return self


class Conflict(ValueError):
    pass


def version(image, sha, pose, pipeline_hash, context):
    # Link only to an unchanged camera, pipeline and displayed street snapshot.
    payload = json.dumps([image, sha, pose, pipeline_hash, context], sort_keys=True, allow_nan=False)
    return sha256(payload.encode()).hexdigest()


def _path(home):
    path = home / "assessments" / "street-notes-v1.sqlite"
    for suffix in ("", "-journal", "-wal", "-shm"):
        part = path.with_name(path.name + suffix)
        if part.resolve() != part or part.is_symlink() or (part.exists() and part.stat().st_nlink != 1):
            raise ValueError("Unsafe local review path")
    return path


def latest(db, key):
    rows = db.execute("""SELECT id,yaw,decision,way,side,created FROM notes WHERE version=?
                         ORDER BY id DESC""", (key,))
    found = {}
    for revision, yaw, decision, way, side, created in rows:
        if yaw not in found:
            found[yaw] = dict(revision=revision, decision=decision, way=way, side=side, created=created)
    return found


def read(home, key):
    path = _path(home)
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        return latest(db, key)


def save(home, note, key, context):
    if key != note.version:
        raise Conflict("Stale camera or street data")
    if note.way and (context["incomplete"] or not any(c["way"] == note.way for c in context["candidates"])):
        raise ValueError("Select a displayed street from a complete search")
    with closing(sqlite3.connect(_path(home), timeout=2)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS notes(
            id INTEGER PRIMARY KEY, version TEXT NOT NULL, image INTEGER NOT NULL, yaw INTEGER NOT NULL,
            decision TEXT NOT NULL, way TEXT, side TEXT, created TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))""")
        db.execute("CREATE INDEX IF NOT EXISTS by_camera ON notes(version,id)")
        previous = latest(db, key).get(note.yaw)
        if note.revision != (previous["revision"] if previous else 0):
            raise Conflict("Another tab changed this note")
        db.execute("INSERT INTO notes(version,image,yaw,decision,way,side) VALUES(?,?,?,?,?,?)",
                   (key, note.image, note.yaw, note.decision, note.way, note.side))
        return dict(notes=latest(db, key), origin="human_review", routing_evidence=False)


def progress(home, keys):
    """One query for the private, at-most-100-camera viewport."""
    path = _path(home)
    if not keys or not path.exists():
        return {}
    params = ",".join("?" for _ in keys)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        return dict(db.execute(f"""SELECT version,count(*) FROM notes WHERE decision!='reset'
            AND id IN (SELECT max(id) FROM notes WHERE version IN ({params}) GROUP BY version,yaw)
            GROUP BY version""", tuple(keys)))


def snapshot(home, keys):
    """Read the latest active decisions for one bounded trial in a single snapshot."""
    path = _path(home)
    if not keys or not path.exists():
        return {}
    params = ",".join("?" for _ in keys)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        rows = db.execute(f"""SELECT version,yaw,decision,way,side FROM notes
            WHERE decision!='reset' AND id IN (
                SELECT max(id) FROM notes WHERE version IN ({params}) GROUP BY version,yaw)""", tuple(keys))
        result = {}
        for key, yaw, decision, way, side in rows:
            result.setdefault(key, {})[yaw] = dict(decision=decision, way=way, side=side)
        return result
