"""Streaming discovery. The source tree is never an output directory."""
import csv
import hashlib
import json
import os
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff", ".avif"}
FORMATS = ["JPEG", "PNG", "WEBP", "TIFF", "AVIF"]


class Rights(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    authorization: str = Field(min_length=1)
    source_root: str | None = None
    local_processing: Literal[True]
    previews: bool = False
    inference: bool = False

    @model_validator(mode="after")
    def documented(self):
        for value in (self.source, self.license, self.authorization):
            if value.lower() in {"unknown", "none", "n/a", "pending", "unverified"}:
                raise ValueError("Document permissions first")
        return self


class Pose(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    lon: float | None = Field(None, ge=-180, le=180)
    lat: float | None = Field(None, ge=-90, le=90)
    accuracy_m: float | None = Field(None, ge=0)
    heading: float | None = Field(None, ge=0, lt=360)
    pitch: float | None = Field(None, ge=-90, le=90)
    side: Literal["left", "right"] | None = None
    captured: datetime | None = None

    @model_validator(mode="after")
    def validate_pair(self):
        if (self.lon is None) != (self.lat is None):
            raise ValueError("Both coordinates required")
        if self.captured and self.captured.tzinfo is None:
            raise ValueError("Use ISO timestamps with offset")
        return self


def files(root):
    with os.scandir(root) as entries:
        for item in entries:
            path = Path(item.path)
            if item.is_symlink() or getattr(path, "is_junction", lambda: False)():
                continue
            if item.is_dir(follow_symlinks=False):
                yield from files(path)
            elif item.is_file(follow_symlinks=False):
                yield path


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def permissions(root, metadata=None):
    doc = (metadata or root) / "rights.json"
    if not doc.is_file() or doc.is_symlink() or doc.stat().st_size > 65536:
        raise ValueError("Missing bounded rights.json")
    rights = Rights.model_validate_json(doc.read_bytes())
    if metadata and metadata != root and not rights.source_root:
        raise ValueError("Detached permissions must identify source_root")
    if rights.source_root:
        bound = Path(rights.source_root)
        if not bound.is_absolute() or bound.resolve() != root.resolve():
            raise ValueError("Permissions do not apply to this source")
    return rights


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix == ".csv":
            yield from csv.DictReader(stream)
        elif path.suffix == ".jsonl":
            while line := stream.readline(65537):
                if len(line) > 65536:
                    raise ValueError("Manifest row exceeds 64 KiB")
                yield json.loads(line)
        else:
            if path.stat().st_size > 4_000_000:
                raise ValueError("Use JSONL or CSV for large manifests")
            yield from json.load(stream)


def manifest(db, root):
    db.execute("DROP TABLE IF EXISTS temp.coords")
    db.execute("CREATE TEMP TABLE coords(path TEXT PRIMARY KEY, data TEXT)")
    for name in ("coordinates.csv", "coordinates.json", "coordinates.jsonl"):
        path = root / name
        if not path.is_file() or path.is_symlink():
            continue
        for record in rows(path):
            key = record.pop("path")
            if not isinstance(key, str) or len(key) > 4096:
                raise ValueError("Invalid relative path")
            data = {k: v for k, v in record.items() if v not in ("", None)}
            pose = Pose.model_validate(data)
            db.execute("INSERT INTO coords VALUES (?,?)", (key, pose.model_dump_json(exclude_none=True)))


def inspect_image(path):
    with Image.open(path, formats=FORMATS) as im:
        if im.width * im.height > 32_000_000 or getattr(im, "n_frames", 1) != 1:
            raise ValueError("Oversized or multi-frame")
        exif = im.getexif()
        gps = exif.get_ifd(34853)
        meta = dict(format=im.format, width=im.width, height=im.height, exif=bool(exif),
                    orientation=exif.get(274), local_time=exif.get(306))
        # No maker notes, camera serial, free text or embedded thumbnails.
        im.load()
    data = {}
    if gps and any(k in gps for k in (1, 2, 3, 4)):
        for i, axis, refs in [(2, "lat", "NS"), (4, "lon", "EW")]:
            d, m, s = map(float, gps[i])
            if d < 0 or not 0 <= m < 60 or not 0 <= s < 60 or gps[i-1] not in tuple(refs):
                raise ValueError("Invalid DMS")
            data[axis] = (d + m/60 + s/3600) * (1 if gps[i-1] == refs[0] else -1)
        if gps.get(16) == "T" and 17 in gps:
            data["heading"] = float(gps[17])
        if 31 in gps:
            data["accuracy_m"] = float(gps[31])
    return meta, Pose(**data)


def inventory(root, consume=None, limit=None, metadata=None):
    """No access to image contents unless an operator has documented rights."""
    counts = Counter()
    try:
        rights = permissions(root, metadata)
    except ValueError:
        rights = None
    if consume and not rights:
        raise PermissionError("Document local processing rights before indexing")
    db = sqlite3.connect("")  # Private temporary disk DB, automatically deleted.
    try:
        db.execute("PRAGMA temp_store=FILE")
        db.execute("CREATE TABLE seen(hash TEXT PRIMARY KEY)")
        if rights:
            manifest(db, metadata or root)
        for path in files(root):
            ext = path.suffix.lower()
            counts["files"] += 1
            counts["bytes"] += path.stat().st_size
            if ext in {".csv", ".json", ".jsonl"}:
                counts[ext] += 1
            if ext not in EXTENSIONS:
                continue
            counts["images"] += 1
            counts[ext] += 1
            if rights:
                key = path.relative_to(root).as_posix()
                sha, meta, pose, error = None, {}, Pose(), None
                try:
                    sha = digest(path)
                    if not db.execute("INSERT OR IGNORE INTO seen VALUES (?)", (sha,)).rowcount:
                        counts["duplicates"] += 1
                    meta, pose = inspect_image(path)
                    counts[meta["format"]] += 1
                    counts["exif"] += int(meta["exif"])
                    counts["max_width"] = max(meta["width"], counts["max_width"])
                    counts["max_height"] = max(meta["height"], counts["max_height"])
                    meta["exif_pose"] = pose.model_dump(mode="json")
                    row = db.execute("SELECT data FROM coords WHERE path=?", (key,)).fetchone()
                    if row:
                        data = json.loads(row[0])
                        if "lon" in data:
                            pose = Pose()
                        pose = Pose(**(pose.model_dump() | data))
                    meta["source"] = "manifest" if row else "exif"
                    counts["located"] += int(pose.lon is not None)
                except Exception as exc:
                    error = type(exc).__name__
                    counts["unreadable"] += 1
                if consume:
                    consume(key, sha, meta, pose, error)
            if limit and counts["images"] >= limit:
                counts["limit_reached"] = 1
                break
        if rights:
            counts["manifest_rows"] = db.execute("SELECT count(*) FROM coords").fetchone()[0]
        return dict(rights=rights.model_dump() if rights else None, counts=dict(counts))
    finally:
        db.close()
