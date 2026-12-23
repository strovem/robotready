"""Reuse only verified content from a prior five-camera surface trial."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .inventory import permissions
from .worker import save
from robotready.providers.vision.segformer_onnx import MODEL_ID, MODEL_REVISION


def _copy_views(home, target, sha, observation, step):
    angles = list(range(0, 360, step))
    views = json.loads(observation)["views"]
    if [v["yaw"] for v in views] != angles:
        return False
    for view in views:
        model, = view["models"]
        if (model["model_id"] != MODEL_ID or model["model_revision"] != MODEL_REVISION
                or model["is_mock"] is not False):
            return False
    files = [("optimized", sha), ("thumbnails", sha)]
    for angle in angles:
        files.extend(("thumbnails", f"{sha}-{angle}{suffix}") for suffix in ("", "-real"))
    for directory, stem in files:
        path = home / directory / sha[:2] / (stem + ".jpg")
        if path.resolve() != path or not path.is_file() or not 0 < path.stat().st_size <= 4_000_000:
            return False
    for directory, stem in files:
        save(target, directory, stem, (home / directory / sha[:2] / (stem + ".jpg")).read_bytes())
    return True


def seed(db, home, prior, config):
    """Import no coordinates, spatial matches, reviews or robot assessments."""
    old = prior / "results"
    path = old / "index.sqlite"
    metadata = prior / "metadata"
    if path.resolve() != path or metadata.resolve() != metadata or not path.is_file():
        return 0
    reused = 0
    try:
        if permissions(Path(config["source"]), metadata).model_dump() != config["rights"]:
            return 0
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as previous:
            previous.execute("PRAGMA trusted_schema=OFF")
            record = previous.execute("SELECT document FROM config").fetchone()
            if not record or json.loads(record[0]) != dict(config, metadata=str(metadata)):
                return 0
            for key, sha in db.execute("""SELECT path,sha FROM images WHERE state='pending'
                    AND NOT EXISTS (SELECT 1 FROM results WHERE sha=images.sha)""").fetchall():
                value = previous.execute("""SELECT observation,created FROM images JOIN results USING(sha)
                    WHERE path=? AND sha=? AND state='done'""", (key, sha)).fetchone()
                if value and _copy_views(old, home, sha, value[0], config["pipeline"]["panorama"]["step"]):
                    reused += db.execute("INSERT OR IGNORE INTO results VALUES (?,?,?)", (sha, *value)).rowcount
    except (OSError, sqlite3.Error, KeyError, ValueError, TypeError):
        # A missing or incompatible optional cache is a miss, never evidence.
        pass
    return reused
