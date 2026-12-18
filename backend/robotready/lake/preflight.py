"""Shareable bounded sample diagnostics without image identifiers or exact positions."""
from collections import Counter

from robotready.providers.geo import atlas
from .inventory import inventory, permissions
from .manifests import ManifestError
from .spatial import Region, reasons


def preflight(root, metadata, region, limit, panorama=False, filename_order=None):
    if not 1 <= limit <= 100:
        raise ValueError("Preflight accepts 1–100 images")
    report = dict(version=1, limit=limit, decision="blocked", issues=[])
    try:
        permissions(root, metadata)
    except (ValueError, OSError):
        report["issues"].append("rights_missing_or_invalid")
        return report
    pack = atlas.catalog().get(region)
    if not pack:
        report["issues"].append("unknown_region")
        return report
    west, south, east, north = pack["bbox"]
    area = Region(region, panorama=panorama)
    stats = Counter()
    flags = Counter()

    def contains(x, y):
        return west <= x <= east and south <= y <= north

    def check(_key, _sha, meta, pose, error):
        if error:
            return
        if meta["width"] == 2*meta["height"] and meta["orientation"] not in (5, 6, 7, 8):
            stats["ratio_2_to_1"] += 1
        elif panorama:
            stats["invalid_panorama"] += 1
        if pose.lon is None:
            if not meta.get("location_conflict"):
                stats["no_position"] += 1
            return
        if not contains(pose.lon, pose.lat):
            stats["outside_pack"] += 1
            if contains(pose.lat, pose.lon):
                stats["possible_axis_swap"] += 1
            return
        stats["inside_pack"] += 1
        stats["missing_heading"] += int(pose.heading is None)
        stats["missing_accuracy"] += int(pose.accuracy_m is None)
        stats["missing_date"] += int(pose.captured is None)
        status, _, candidates = area.associate(pose)
        flags.update(reasons(pose, candidates, area.bounds, panorama))
        stats[status] += 1

    try:
        counts = inventory(root, check, limit, metadata, manifest_limit=10000, filename_order=filename_order)["counts"]
    except ManifestError as exc:
        report["issues"].append(exc.issue)
        return report
    except OSError:
        report["issues"].append("input_unavailable")
        return report
    finally:
        area.index.db.close()
    # Only allow aggregate counters. Do not echo operator-supplied text or file names.
    report["counts"] = counts
    report["geography"] = dict(stats)
    report["review_reasons"] = dict(flags)
    if not counts.get("images"):
        report["issues"].append("no_images")
    if not stats["inside_pack"]:
        report["issues"].append("no_positions_in_pack")
    if counts.get("manifest_rows") and not counts.get("matched_rows"):
        report["issues"].append("no_manifest_paths_matched_sample")
    if stats["invalid_panorama"]:
        report["issues"].append("invalid_panorama")
    blocked = bool(report["issues"])
    if not panorama and stats["ratio_2_to_1"]:
        report["issues"].append("check_projection")
    for key in ("unreadable", "filename_rejected", "location_conflicts", "no_position", "outside_pack",
                "possible_axis_swap", "ambiguous", "unmatched"):
        if counts.get(key) or stats[key]:
            report["issues"].append(key)
    if not blocked:
        report["decision"] = "review" if report["issues"] else "sample_ready"
    return report
