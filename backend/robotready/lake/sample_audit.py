"""Permitted subset resolution and representation, diversity, and error audit (sample-audit-v1).

Reads filenames by default without opening images, keeps the 100-camera trial untouched as an
independent control group, never runs AI inference, and exports strictly aggregate summaries.
"""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from math import log
import os
from pathlib import Path
from statistics import median as _stat_median

from robotready import panorama_trial
from . import coverage, sample_plan
from .filenames import ORDERS, parse
from .inventory import (
    EXTENSIONS,
    Rights,
    digest,
    files,
    inspect_image,
    permissions,
    reconcile_name,
    selected_files,
)
from .pose import Pose

SCHEMA = "sample-audit-v1"
METHOD = "stratified-subset-audit-v1"
DEFAULT_BUDGET = 100
CONTROL_LIMIT = 100


def _shannon_evenness(counts: list[int]) -> float | None:
    positive = [c for c in counts if c > 0]
    if len(positive) < 2:
        return None
    total = sum(positive)
    entropy = -sum((c / total) * log(c / total) for c in positive)
    return round(entropy / log(len(positive)), 4)


def _median(values: list[int]) -> float | None:
    positive = [v for v in values if v > 0]
    if not positive:
        return None
    return float(_stat_median(positive))


def _verify_rights(root: Path, metadata: Path | None, rights: Rights | None) -> Rights:
    try:
        verified = rights if rights is not None else permissions(root, metadata)
    except ValueError as exc:
        raise PermissionError("Verified local processing rights required") from exc
    if (not isinstance(verified, Rights) or verified.local_processing is not True
            or not verified.source_root or not Path(verified.source_root).is_absolute()
            or Path(verified.source_root).resolve() != root.resolve()):
        raise PermissionError("Rights must cover this exact source_root")
    return verified


def _control_group(root: Path, order: str) -> tuple[set[str], set[tuple[float, float]]]:
    if order != "lat-lon":
        return set(), set()
    names = panorama_trial.sample(root, CONTROL_LIMIT)
    coords = set()
    for rel in names:
        pose, _ = parse(Path(rel).stem, "lat-lon")
        if pose is not None:
            coords.add((pose.lon, pose.lat))
    return set(names), coords


def _resolve_files(root: Path, order: str, selected_coords: set[tuple[float, float]],
                   stop=None) -> tuple[dict[tuple[float, float], str], int]:
    """Stream filenames once, selecting the smallest SHA-256(rel) per chosen coordinate."""
    if not selected_coords:
        return {}, 0
    winners: dict[tuple[float, float], tuple[bytes, str]] = {}
    duplicate_coord_files = 0
    for path in files(root):
        if stop and stop.is_set():
            raise InterruptedError
        if path.suffix.lower() not in EXTENSIONS:
            continue
        pose, _ = parse(path.stem, order)
        if pose is None:
            continue
        coord = (pose.lon, pose.lat)
        if coord not in selected_coords:
            continue
        rel = path.relative_to(root).as_posix()
        rank = sha256(os.fsencode(rel)).digest()
        current = winners.get(coord)
        if current is None:
            winners[coord] = (rank, rel)
        else:
            duplicate_coord_files += 1
            if (rank, rel) < current:
                winners[coord] = (rank, rel)
    return {coord: rel for coord, (_, rel) in winners.items()}, duplicate_coord_files


def _empty_inspection() -> dict:
    return {
        "enabled": False,
        "rights_verified": False,
        "pixels_read": False,
        "ai_ran": False,
        "checked": 0,
        "readable": 0,
        "unreadable": 0,
        "duplicate_content_hashes": 0,
        "exif_present": 0,
        "exif_gps_present": 0,
        "location_conflicts": 0,
        "orientation_flagged": 0,
        "formats": {},
        "errors": {},
        "max_width": 0,
        "max_height": 0,
        "source_bytes": 0,
    }


def _inspect_files(root: Path, rel_paths: list[str], order: str, stop=None) -> dict:
    """Safely inspect headers and content hashes for authorized files; never run AI or save outputs."""
    formats = Counter()
    errors = Counter()
    seen_hashes: set[str] = set()
    checked = readable = unreadable = duplicate_hashes = 0
    exif_present = exif_gps_present = location_conflicts = orientation_flagged = 0
    max_width = max_height = source_bytes = 0

    for rel in rel_paths:
        if stop and stop.is_set():
            raise InterruptedError
        checked += 1
        try:
            (path,) = list(selected_files(root, [rel]))
            source_bytes += path.stat().st_size
            sha = digest(path)
            if sha in seen_hashes:
                duplicate_hashes += 1
            else:
                seen_hashes.add(sha)
            meta, exif_pose = inspect_image(path, trial=True)
            if meta.get("format"):
                formats[meta["format"]] += 1
            exif_present += int(bool(meta.get("exif")))
            exif_gps_present += int(exif_pose.lon is not None)
            max_width = max(max_width, meta.get("width", 0))
            max_height = max(max_height, meta.get("height", 0))
            orientation_flagged += int(meta.get("orientation") in (5, 6, 7, 8))
            temp_counts = Counter()
            reconcile_name(path.stem, order, Pose(), exif_pose, meta, temp_counts)
            if meta.get("location_conflict"):
                location_conflicts += 1
            readable += 1
        except Exception as exc:
            unreadable += 1
            errors[type(exc).__name__] += 1

    return {
        "enabled": True,
        "rights_verified": True,
        "pixels_read": True,
        "ai_ran": False,
        "checked": checked,
        "readable": readable,
        "unreadable": unreadable,
        "duplicate_content_hashes": duplicate_hashes,
        "exif_present": exif_present,
        "exif_gps_present": exif_gps_present,
        "location_conflicts": location_conflicts,
        "orientation_flagged": orientation_flagged,
        "formats": dict(sorted(formats.items())),
        "errors": dict(sorted(errors.items())),
        "max_width": max_width,
        "max_height": max_height,
        "source_bytes": source_bytes,
    }


def export_audit(report: dict) -> dict:
    """Explicit allowlist for coordinate-free export. Never include paths, coordinates, bounds, or hashes."""
    return {
        "schema": report["schema"],
        "method": report["method"],
        "sample_method": report["sample_method"],
        "allocation_rule": report["allocation_rule"],
        "seed": report["seed"],
        "budget": report["budget"],
        "order": report["order"],
        "cell_deg": report["cell_deg"],
        "equal_area_cells": False,
        "source": sample_plan.OSM_ATTRIBUTION,
        "source_sha256": report["source_sha256"],
        "radius_m": report["radius_m"],
        "archive": {
            "images": report["archive"]["images"],
            "accepted": report["archive"]["accepted"],
            "rejected": report["archive"]["rejected"],
            "unique_locations": report["archive"]["unique_locations"],
            "repeated_locations": report["archive"]["repeated_locations"],
            "pilot_inside": report["archive"]["pilot_inside"],
            "pilot_outside": report["archive"]["pilot_outside"],
            "pilot_overlap": report["archive"]["pilot_overlap"],
            "candidate_cells": report["archive"]["candidate_cells"],
        },
        "control_group": {
            "limit": report["control_group"]["limit"],
            "files": report["control_group"]["files"],
            "unique_locations": report["control_group"]["unique_locations"],
            "cells": report["control_group"]["cells"],
            "excluded_from_sample": report["control_group"]["excluded_from_sample"],
            "overlap_locations": report["control_group"]["overlap_locations"],
            "overlap_files": report["control_group"]["overlap_files"],
            "modified": False,
        },
        "sample": {
            "eligible_locations": report["sample"]["eligible_locations"],
            "selected_locations": report["sample"]["selected_locations"],
            "resolved_files": report["sample"]["resolved_files"],
            "duplicate_coord_files": report["sample"]["duplicate_coord_files"],
            "candidate_cells": report["sample"]["candidate_cells"],
            "selected_cells": report["sample"]["selected_cells"],
            "cell_coverage_ratio": report["sample"]["cell_coverage_ratio"],
            "max_per_cell": report["sample"]["max_per_cell"],
            "median_per_cell": report["sample"]["median_per_cell"],
            "cell_evenness": report["sample"]["cell_evenness"],
            "stratum_evenness": report["sample"]["stratum_evenness"],
            "empty_strata": list(report["sample"]["empty_strata"]),
            "missing_map_locations": report["sample"]["missing_map_locations"],
            "missing_map_selected": report["sample"]["missing_map_selected"],
        },
        "representation": {
            stratum: {
                "archive_candidates": row["archive_candidates"],
                "archive_share": row["archive_share"],
                "control_locations": row["control_locations"],
                "sample_selected": row["sample_selected"],
                "sample_share": row["sample_share"],
                "oversampling_factor": row["oversampling_factor"],
                "archive_cells": row["archive_cells"],
                "sample_cells": row["sample_cells"],
            }
            for stratum, row in report["representation"].items()
        },
        "file_inspection": {
            "enabled": report["file_inspection"]["enabled"],
            "rights_verified": report["file_inspection"]["rights_verified"],
            "pixels_read": report["file_inspection"]["pixels_read"],
            "ai_ran": False,
            "checked": report["file_inspection"]["checked"],
            "readable": report["file_inspection"]["readable"],
            "unreadable": report["file_inspection"]["unreadable"],
            "duplicate_content_hashes": report["file_inspection"]["duplicate_content_hashes"],
            "exif_present": report["file_inspection"]["exif_present"],
            "exif_gps_present": report["file_inspection"]["exif_gps_present"],
            "location_conflicts": report["file_inspection"]["location_conflicts"],
            "orientation_flagged": report["file_inspection"]["orientation_flagged"],
            "formats": dict(report["file_inspection"]["formats"]),
            "errors": dict(report["file_inspection"]["errors"]),
            "max_width": report["file_inspection"]["max_width"],
            "max_height": report["file_inspection"]["max_height"],
            "source_bytes": report["file_inspection"]["source_bytes"],
        },
        "assigned": False,
        "routing_evidence": False,
        "queued_for_ai": False,
        "direct_city_projection_valid": False,
        "ground_truth": False,
        "control_group_modified": False,
    }


def write_private_manifest(dest: Path, root: Path, records: list[dict], report: dict):
    """Write a local-only manifest mapping relative paths outside source_root."""
    root_resolved = root.resolve(strict=True)
    if dest.is_symlink():
        raise ValueError("Refusing symlink manifest destination")
    dest_resolved = dest.resolve()
    if (dest_resolved == root_resolved or root_resolved in dest_resolved.parents
            or dest_resolved in root_resolved.parents):
        raise ValueError("Manifest destination must stay outside source_root")
    dest_resolved.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "sample-private-manifest-v1",
        "private_local_only": True,
        "do_not_commit": True,
        "method": report["method"],
        "seed": report["seed"],
        "budget": report["budget"],
        "exclude_control": report["control_group"]["excluded_from_sample"],
        "items": [
            {
                "rel_path": row["rel_path"],
                "stratum": row["stratum"],
                "control_overlap": row["control_overlap"],
            }
            for row in records
        ],
    }
    dest_resolved.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def audit(root: Path, order: str, streets: Path, *, budget: int = DEFAULT_BUDGET,
          seed: str = sample_plan.DEFAULT_SEED, exclude_control: bool = False,
          inspect_headers: bool = False, metadata: Path | None = None,
          rights: Rights | None = None, stop=None) -> tuple[dict, list[dict]]:
    if order not in ORDERS:
        raise ValueError("Explicit axis order required")
    sample_plan.validate_options(budget, seed)
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Source directory required")
    if inspect_headers:
        _verify_rights(root, metadata, rights)

    control_names, control_coords = _control_group(root, order)
    db, info = coverage.build(files(root), order, stop, streets=streets)
    with closing(db):
        archive_strata = {s: 0 for s in sample_plan.STRATA}
        archive_stratum_cells = {s: 0 for s in sample_plan.STRATA}
        for pilot, street, _cx, _cy, cnt in db.execute("""
            SELECT pilot, street,
                   CAST(lon*100 AS INTEGER) - (lon*100 < CAST(lon*100 AS INTEGER)),
                   CAST(lat*100 AS INTEGER) - (lat*100 < CAST(lat*100 AS INTEGER)),
                   COUNT(*)
            FROM points GROUP BY 1, 2, 3, 4
        """):
            stratum = f"{'inside' if pilot else 'outside'}:{street}"
            archive_strata[stratum] += cnt
            archive_stratum_cells[stratum] += 1
        archive_unique_cells = db.execute("""
            SELECT COUNT(*) FROM (
                SELECT 1 FROM points
                GROUP BY CAST(lon*100 AS INTEGER) - (lon*100 < CAST(lon*100 AS INTEGER)),
                         CAST(lat*100 AS INTEGER) - (lat*100 < CAST(lat*100 AS INTEGER))
            )
        """).fetchone()[0]

        control_ids: list[int] = []
        control_strata = {s: 0 for s in sample_plan.STRATA}
        control_cell_set: set[tuple[int, int]] = set()
        for lon, lat in control_coords:
            row = db.execute(
                "SELECT id, pilot, street FROM points WHERE lon=? AND lat=?",
                (lon, lat),
            ).fetchone()
            if row is not None:
                pid, pilot, street = row
                control_ids.append(pid)
                control_strata[f"{'inside' if pilot else 'outside'}:{street}"] += 1
                control_cell_set.add((sample_plan.cell_index(lon), sample_plan.cell_index(lat)))

        db.execute("PRAGMA query_only=OFF")
        try:
            plan = sample_plan.select(
                db, budget, seed, stop, exclude_ids=control_ids if exclude_control else None
            )
        finally:
            db.execute("PRAGMA query_only=ON")
        selected_rows = db.execute(
            "SELECT lon, lat, pilot, street FROM points WHERE sampled=1"
        ).fetchall()

    selected_coords: set[tuple[float, float]] = set()
    cell_counts: Counter[tuple[int, int]] = Counter()
    row_strata: dict[tuple[float, float], str] = {}
    for lon, lat, pilot, street in selected_rows:
        coord = (lon, lat)
        selected_coords.add(coord)
        row_strata[coord] = f"{'inside' if pilot else 'outside'}:{street}"
        cell_counts[(sample_plan.cell_index(lon), sample_plan.cell_index(lat))] += 1

    coord_to_rel, duplicate_coord_files = _resolve_files(root, order, selected_coords, stop)
    overlap_control_locations = len(selected_coords & control_coords)
    overlap_control_files = sum(rel in control_names for rel in coord_to_rel.values())

    private_records = sorted(
        (
            {
                "rel_path": coord_to_rel[coord],
                "stratum": row_strata[coord],
                "control_overlap": coord in control_coords or coord_to_rel[coord] in control_names,
                "lon": coord[0],
                "lat": coord[1],
            }
            for coord in selected_coords
            if coord in coord_to_rel
        ),
        key=lambda item: (item["rel_path"], item["lat"], item["lon"]),
    )

    if inspect_headers:
        file_inspection = _inspect_files(
            root, [item["rel_path"] for item in private_records], order, stop
        )
    else:
        file_inspection = _empty_inspection()

    total_archive = info["unique"]
    total_selected = plan["selected"]
    representation = {}
    for stratum in sample_plan.STRATA:
        a_cnt = archive_strata[stratum]
        s_cnt = plan["strata"][stratum]["selected"]
        a_share = round(a_cnt / total_archive, 4) if total_archive else None
        s_share = round(s_cnt / total_selected, 4) if total_selected else None
        oversampling = (
            round(s_share / a_share, 4)
            if (a_share is not None and a_share > 0 and s_share is not None and s_share > 0)
            else None
        )
        representation[stratum] = {
            "archive_candidates": a_cnt,
            "archive_share": a_share,
            "control_locations": control_strata[stratum],
            "sample_selected": s_cnt,
            "sample_share": s_share,
            "oversampling_factor": oversampling,
            "archive_cells": archive_stratum_cells[stratum],
            "sample_cells": plan["strata"][stratum]["selected_cells"],
        }

    counts = info["counts"]
    pilots = info["pilots"]
    streets_info = info["streets"]
    cell_coverage_ratio = (
        round(plan["selected_cells"] / archive_unique_cells, 4)
        if archive_unique_cells else None
    )
    report = {
        "schema": SCHEMA,
        "method": METHOD,
        "sample_method": plan["method"],
        "allocation_rule": plan["allocation_rule"],
        "seed": seed,
        "budget": budget,
        "order": order,
        "cell_deg": plan["cell_deg"],
        "equal_area_cells": False,
        "source_sha256": streets_info.get("source_sha256"),
        "radius_m": streets_info.get("radius_m"),
        "archive": {
            "images": counts.get("images", 0),
            "accepted": counts.get("accepted", 0),
            "rejected": counts.get("images", 0) - counts.get("accepted", 0),
            "unique_locations": total_archive,
            "repeated_locations": info["repeated"],
            "pilot_inside": pilots["inside"],
            "pilot_outside": pilots["outside"],
            "pilot_overlap": pilots["overlap"],
            "candidate_cells": archive_unique_cells,
        },
        "control_group": {
            "limit": CONTROL_LIMIT,
            "files": len(control_names),
            "unique_locations": len(control_coords),
            "cells": len(control_cell_set),
            "excluded_from_sample": exclude_control,
            "overlap_locations": overlap_control_locations,
            "overlap_files": overlap_control_files,
        },
        "sample": {
            "eligible_locations": plan["locations"],
            "selected_locations": total_selected,
            "resolved_files": len(coord_to_rel),
            "duplicate_coord_files": duplicate_coord_files,
            "candidate_cells": plan["candidate_cells"],
            "selected_cells": plan["selected_cells"],
            "cell_coverage_ratio": cell_coverage_ratio,
            "max_per_cell": max(cell_counts.values()) if cell_counts else 0,
            "median_per_cell": _median(list(cell_counts.values())),
            "cell_evenness": _shannon_evenness(list(cell_counts.values())),
            "stratum_evenness": _shannon_evenness([plan["strata"][s]["selected"] for s in sample_plan.STRATA]),
            "empty_strata": plan["empty_strata"],
            "missing_map_locations": plan["missing_map_locations"],
            "missing_map_selected": plan["missing_map_selected"],
        },
        "representation": representation,
        "file_inspection": file_inspection,
    }
    return export_audit(report), private_records
