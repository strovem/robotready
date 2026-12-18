"""Strict streaming sidecar adapters. Never log path values or coordinates."""
import csv
import json
import re
import sqlite3
import unicodedata
from pathlib import PureWindowsPath

from pydantic import ValidationError

from .pose import Pose

NAMES = ("coordinates.csv", "coordinates.tsv", "coordinates.json", "coordinates.jsonl")
ALIASES = {
    "filename": "path", "file_name": "path", "filepath": "path", "file_path": "path",
    "dosya": "path", "dosya_adi": "path", "dosya_yolu": "path",
    "latitude": "lat", "enlem": "lat", "longitude": "lon", "lng": "lon", "boylam": "lon",
    "heading_deg": "heading", "yon_derece": "heading", "pitch_deg": "pitch",
    "gps_accuracy_m": "accuracy_m", "captured_at": "captured", "cekim_zamani": "captured",
}


class ManifestError(ValueError):
    def __init__(self, name, record, reason):
        self.issue = dict(manifest=name, record=record, reason=reason)
        super().__init__(f"{name} record {record}: {reason}")


def column(value):
    normalized = unicodedata.normalize("NFD", value.strip().lower().replace("ı", "i"))
    key = re.sub(r"[ -]+", "_", "".join(c for c in normalized if not unicodedata.combining(c)))
    return ALIASES.get(key, key)


def fields(pairs):
    result = {}
    for name, value in pairs:
        key = column(name)
        if key in result or (key != "path" and key not in Pose.model_fields):
            raise ValueError("Ambiguous or unknown column")
        result[key] = value
    if "path" not in result:
        raise ValueError("Missing path")
    return result


def lines(stream):
    while line := stream.readline(65537):
        if len(line) > 65536:
            raise ValueError("Oversized record")
        if line.strip():
            yield line


def read_records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix in (".csv", ".tsv"):
            # One physical line per record bounds memory even for broken quotes.
            iterator = lines(stream)
            header = next(iterator, "")
            delimiters = [d for d in (",", ";", "\t") if d in header]
            if len(delimiters) != 1:
                raise ValueError("Missing or ambiguous delimiter")
            delimiter = delimiters[0]
            names = next(csv.reader([header], delimiter=delimiter, strict=True))
            keys = list(fields((name, None) for name in names))
            for line in iterator:
                values = next(csv.reader([line], delimiter=delimiter, strict=True))
                yield dict(zip(keys, values, strict=True))
        elif path.suffix == ".jsonl":
            for line in lines(stream):
                yield json.loads(line, object_pairs_hook=fields)
        else:
            if path.stat().st_size > 4_000_000:
                raise ValueError("Use JSONL or CSV for large manifests")
            records = json.load(stream, object_pairs_hook=fields)
            if not isinstance(records, list):
                raise ValueError("Expected array")
            yield from records


def parse(record):
    if not isinstance(record, dict):
        raise ValueError("Expected flat object")
    key = record.pop("path")
    if not isinstance(key, str) or len(key) > 4096 or "\x00" in key or PureWindowsPath(key).anchor:
        raise ValueError("Invalid relative path")
    key = key.replace("\\", "/")
    if any(part in ("", ".", "..") for part in key.split("/")):
        raise ValueError("Unsafe path")
    data = {}
    for field, value in record.items():
        if value is None or value == "":
            continue
        if isinstance(value, bool):
            raise ValueError("Boolean is not a coordinate")
        if field in ("lat", "lon", "heading", "pitch", "accuracy_m") and isinstance(value, str):
            if re.fullmatch(r"[+-]?\d+,\d+", value.strip()):
                value = value.replace(",", ".")
        data[field] = value
    return key, Pose.model_validate(data)


def manifest(db, root, max_rows=None):
    remaining = max_rows
    db.execute("CREATE TEMP TABLE coords(path TEXT PRIMARY KEY, data TEXT)")
    for name in NAMES:
        path = root / name
        if path.is_symlink():
            raise ManifestError(name, 0, "linked_manifest")
        if not path.is_file():
            continue
        if max_rows is not None and path.stat().st_size > 8_000_000:
            raise ManifestError(name, 0, "sample_manifest_too_large")
        index = 1
        try:
            for record in read_records(path):
                if remaining is not None:
                    if remaining <= 0:
                        raise ManifestError(name, index, "sample_manifest_too_large")
                    remaining -= 1
                key, pose = parse(record)
                db.execute("INSERT INTO coords VALUES (?,?)", (key, pose.model_dump_json(exclude_none=True)))
                index += 1
        except ManifestError:
            raise
        except sqlite3.IntegrityError:
            raise ManifestError(name, index, "duplicate_path") from None
        except ValidationError:
            raise ManifestError(name, index, "invalid_pose") from None
        except (csv.Error, ValueError, TypeError, RecursionError):
            raise ManifestError(name, index, "invalid_layout_or_path") from None
