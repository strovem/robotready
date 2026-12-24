"""Verify and rebind an existing lake after moving its source or metadata directory to a new disk."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .inventory import digest, permissions
from .store import lock, setup
from .worker import configuration


def relocate(home: Path, new_source: Path, new_metadata: Path | None = None,
             *, verify_files: bool = True) -> dict:
    """Rebind config.source/metadata only when permissions, pipeline, and file digests match."""
    home = Path(home).resolve()
    new_source = Path(new_source).resolve(strict=True)
    new_metadata = Path(new_metadata).resolve(strict=True) if new_metadata is not None else new_source
    if home == new_metadata or home in new_metadata.parents or new_metadata in home.parents:
        raise ValueError("Metadata and output must be separate directories")
    setup(new_source, home)
    index_path = home / "index.sqlite"
    if not index_path.is_file():
        raise ValueError("Existing lake not found")

    with lock(home), closing(sqlite3.connect(index_path)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unsupported lake schema")
        row = db.execute("SELECT document FROM config").fetchone()
        if not row:
            raise ValueError("Lake configuration missing")
        old = json.loads(row[0])

        try:
            new_rights = permissions(new_source, new_metadata)
        except ValueError as exc:
            raise PermissionError("Missing or unbound rights.json at relocated source") from exc

        old_rights = old["rights"]
        new_rights_dict = new_rights.model_dump()
        for key in ("source", "license", "authorization", "local_processing", "previews", "inference"):
            if old_rights.get(key) != new_rights_dict.get(key):
                raise PermissionError("Relocation cannot alter permission scope")
        if old_rights.get("source_root") is not None or new_metadata != new_source:
            if (not new_rights.source_root or not Path(new_rights.source_root).is_absolute()
                    or Path(new_rights.source_root).resolve() != new_source):
                raise PermissionError("Relocated rights.json must bind to new source_root")

        pipe = old["pipeline"]
        expected = configuration(
            new_source,
            pipe["region"],
            pipe["mode"],
            new_metadata,
            device=pipe["device"],
            panorama="panorama" in pipe,
            filename_order=pipe.get("filename_order"),
            overlays=bool(pipe.get("overlays")),
        )
        if expected["pipeline"] != pipe or expected["hash"] != old["hash"]:
            raise ValueError("Pipeline, network or model version changed; create a new lake instead of relocating")

        checked = missing = mismatched = 0
        if verify_files:
            for item in db.execute("SELECT path, sha FROM images WHERE sha IS NOT NULL"):
                rel = item["path"]
                rel_path = Path(rel)
                if rel_path.anchor or ".." in rel_path.parts:
                    mismatched += 1
                    continue
                candidate = new_source / rel_path
                checked += 1
                try:
                    if (not candidate.is_relative_to(new_source) or candidate.is_symlink()
                            or candidate.resolve(strict=True) != candidate or not candidate.is_file()):
                        missing += 1
                        continue
                    if digest(candidate) != item["sha"]:
                        mismatched += 1
                except OSError:
                    missing += 1
            if missing > 0 or mismatched > 0:
                raise ValueError(
                    f"Relocated source verification failed ({missing} missing, {mismatched} mismatched)"
                )

        with db:
            db.execute("UPDATE config SET document=?", (json.dumps(expected),))
            db.execute("UPDATE images SET state='pending',attempts=max(0,attempts-1) WHERE state='running'")
            db.execute(
                "INSERT INTO events(action,detail) VALUES ('relocate',?)",
                (json.dumps({"verified_files": checked, "pipeline_hash": expected["hash"]}),),
            )
        states = dict(db.execute("SELECT state,count(*) FROM images GROUP BY state"))
        unique_results = db.execute("SELECT count(*) FROM results").fetchone()[0]
    return {
        "relocated": True,
        "verified_files": checked,
        "pipeline_hash": expected["hash"],
        "states": states,
        "unique_results": unique_results,
    }
