"""Streaming discovery. The source tree is never an output directory."""
import hashlib
import json
import os
import sqlite3
import warnings
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator

from robotready.providers.geo.geometry import haversine_distance_m
from .filenames import parse as parse_filename
from .manifests import manifest
from .pose import Pose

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


class PanoramaShapeError(ValueError):
    pass


class PanoramaSizeError(ValueError):
    pass


class PanoramaReductionError(ValueError):
    pass


@contextmanager
def open_source(path, *, panorama=False, inspecting=False):
    """Yield a bounded image and its original size before any pixel access."""
    if not panorama:
        with Image.open(path, formats=FORMATS) as im:
            yield im, im.size
        return

    # Handle the known 16K header warning only during this open. Keep Pillow's
    # global pixel limit and hard DecompressionBombError intact.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=Image.DecompressionBombWarning,
                                message=r"Image size \(134217728 pixels\) exceeds limit")
        image = Image.open(path, formats=FORMATS)
    with image as im:
        original = im.size
        if im.width != 2 * im.height:
            raise PanoramaShapeError("Expected full 2:1 panorama")
        if im.format == "JPEG":
            if im.width > 16384:
                raise PanoramaSizeError("JPEG exceeds 16384 x 8192")
            # Preserve the worker's original thumbnail path for ordinary images.
            if inspecting or im.width * im.height > 32_000_000:
                im.draft("RGB", (1600, 800))
                if im.width * im.height > 8_000_000:
                    raise PanoramaReductionError("Expected a reduced JPEG decode")
        elif im.width * im.height > 32_000_000:
            raise PanoramaSizeError("Oversized non-JPEG panorama")
        yield im, original


def inspect_image(path, *, trial=False):
    with open_source(path, panorama=trial, inspecting=True) as (im, (width, height)):
        if im.width * im.height > 32_000_000 or getattr(im, "n_frames", 1) != 1:
            raise ValueError("Oversized or multi-frame")
        exif = im.getexif()
        gps = exif.get_ifd(34853)
        meta = dict(format=im.format, width=width, height=height, exif=bool(exif),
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


def reconcile(exif, meta):
    data = meta["manifest_pose"]
    meta["source"] = "manifest"
    if "lon" not in data:
        meta["source"] = "exif_with_manifest"
        return Pose(**(exif.model_dump() | data))
    supplied = Pose(**data)
    if exif.lon is not None:
        gap = haversine_distance_m((exif.lon, exif.lat), (supplied.lon, supplied.lat))
        meta["location_gap_m"] = round(gap, 2)
        # Review threshold, not a statistical accuracy claim.
        if gap > max(10, (exif.accuracy_m or 0) + (supplied.accuracy_m or 0)):
            meta.update(location_conflict=True, source="conflict")
            return Pose()
    return supplied


def reconcile_name(stem, order, pose, exif, meta, counts):
    named, reason = parse_filename(stem, order)
    meta["filename_status"] = reason
    if named is None:
        counts["filename_rejected"] += 1
        if not meta.get("location_conflict"):
            meta["source"] = "filename_rejected"
        return Pose()
    counts["filename_positions"] += 1
    meta["filename_pose"] = named.model_dump(mode="json")
    if meta.get("location_conflict"):
        return Pose()
    for known in (exif, pose):
        if known.lon is None:
            continue
        gap = haversine_distance_m((known.lon, known.lat), (named.lon, named.lat))
        if gap > max(10, known.accuracy_m or 0):
            meta.update(location_conflict=True, source="conflict", filename_gap_m=round(gap, 2))
            return Pose()
    if pose.lon is None:
        meta["source"] = "filename"
        return pose.model_copy(update={"lon": named.lon, "lat": named.lat})
    return pose


def selected_files(root, names):
    """Revalidate each selected relative path before access, without a second walk."""
    for name in names:
        path = root / name
        if (Path(name).anchor or ".." in Path(name).parts or not path.is_relative_to(root)
                or path.resolve(strict=True) != path or not path.is_file()):
            raise ValueError("Invalid sample path")
        yield path


def inventory(root, consume=None, limit=None, metadata=None, *, manifest_limit=None,
              filename_order=None, trial_names=None):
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
            manifest(db, metadata or root, manifest_limit)
        paths = files(root) if trial_names is None else selected_files(root, trial_names)
        for path in paths:
            ext = path.suffix.lower()
            counts["files"] += 1
            counts["bytes"] += path.stat().st_size
            if ext in {".csv", ".tsv", ".json", ".jsonl"}:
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
                    meta, pose = inspect_image(path, trial=trial_names is not None)
                    counts[meta["format"]] += 1
                    counts["exif"] += int(meta["exif"])
                    counts["max_width"] = max(meta["width"], counts["max_width"])
                    counts["max_height"] = max(meta["height"], counts["max_height"])
                    exif_pose = pose
                    meta["exif_pose"] = pose.model_dump(mode="json")
                    row = db.execute("SELECT data FROM coords WHERE path=?", (key,)).fetchone()
                    if row:
                        counts["matched_rows"] += 1
                        meta["manifest_pose"] = json.loads(row[0])
                        pose = reconcile(pose, meta)
                    else:
                        meta["source"] = "exif"
                    if filename_order:
                        pose = reconcile_name(path.stem, filename_order, pose, exif_pose, meta, counts)
                    if meta.get("location_conflict"):
                        counts["location_conflicts"] += 1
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
