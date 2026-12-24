"""Deterministic regional OSM pedestrian filter, multi-pack merge, and topology audit.

Preserves strict separation between display-only road centerlines and pedestrian or
unmapped sidewalk candidate segments. Never fabricates bridges across missing nodes,
never copies vehicle road width onto sidewalks, and never performs AI or network calls.
"""
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
import json
from math import atan2, cos, degrees, hypot, radians
from pathlib import Path
from typing import Any

import networkx as nx

from robotready.core.profiles import get_profile_by_id
from robotready.core.route import evaluate_dataset_segments
from robotready.models import PedestrianNetworkDataset
from .area import AreaIndex
from .geometry import EARTH_RADIUS_M, validate_wgs84_lon_lat
from .osm_importer import (
    EXPLICIT_PEDESTRIAN_HIGHWAYS,
    MOTOR_ONLY_HIGHWAYS,
    RESTRICTED_ACCESS,
    import_osm_json_elements,
    is_pedestrian_or_sidewalk_candidate_way,
)

SCHEMA = "network-topology-v1"
METHOD = "regional-osm-topology-audit-v1"
DEDICATED_PEDESTRIAN_HIGHWAYS = EXPLICIT_PEDESTRIAN_HIGHWAYS | {"cycleway"}
SIDEWALK_WIDTH_TAGS = (
    "sidewalk:width",
    "sidewalk:both:width",
    "sidewalk:left:width",
    "sidewalk:right:width",
)
_SIDEWALK_KEYS = ("sidewalk", "sidewalk:both", "sidewalk:left", "sidewalk:right")
COORD_TOLERANCE_DEG = 1e-7
DEFAULT_PARALLEL_DISTANCE_M = 20.0
DEFAULT_PARALLEL_ANGLE_DEG = 25.0


def _empty_dropped() -> dict[str, int]:
    return {
        "area_polygons": 0,
        "motor_only_roads": 0,
        "cycleway_without_foot": 0,
        "sidewalk_separate_roads": 0,
        "restricted_roads": 0,
        "bare_vehicle_roads": 0,
        "other_non_highway": 0,
        "display_lines_promoted": 0,
    }


def _has_separate_sidewalk(tags: Mapping[str, Any]) -> bool:
    return any(str(tags.get(key, "")).strip().lower() == "separate" for key in _SIDEWALK_KEYS)


def _classify_dropped_way(tags: Mapping[str, Any]) -> str:
    highway = str(tags.get("highway", "")).strip().lower()
    if not highway:
        return "other_non_highway"
    if str(tags.get("area", "")).strip().lower() == "yes":
        return "area_polygons"
    if highway in MOTOR_ONLY_HIGHWAYS:
        return "motor_only_roads"
    if highway == "cycleway":
        return "cycleway_without_foot"
    if _has_separate_sidewalk(tags):
        return "sidewalk_separate_roads"
    foot = str(tags.get("foot", "")).strip().lower()
    access = str(tags.get("access", "")).strip().lower()
    if foot in RESTRICTED_ACCESS or access in RESTRICTED_ACCESS:
        return "restricted_roads"
    return "bare_vehicle_roads"


def filter_pedestrian_elements(
    osm_payload: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, int]]:
    """Keep only pedestrian and unmapped sidewalk=* candidate ways plus their nodes."""
    elements = osm_payload.get("elements")
    if not isinstance(elements, list):
        raise ValueError("OSM payload must contain an 'elements' list")

    nodes_by_id: dict[int, Mapping[str, Any]] = {}
    kept_ways: list[Mapping[str, Any]] = []
    referenced_nodes: set[int] = set()
    dropped = _empty_dropped()

    for elem in elements:
        if not isinstance(elem, Mapping):
            continue
        etype = elem.get("type")
        if etype == "node" and "id" in elem and "lon" in elem and "lat" in elem:
            nodes_by_id[int(elem["id"])] = elem
        elif etype == "way" and "id" in elem:
            tags = elem.get("tags") or {}
            if not isinstance(tags, Mapping):
                dropped["other_non_highway"] += 1
                continue
            if is_pedestrian_or_sidewalk_candidate_way(tags):
                kept_ways.append(elem)
                for nid in elem.get("nodes", []):
                    referenced_nodes.add(int(nid))
            else:
                dropped[_classify_dropped_way(tags)] += 1

    kept_nodes = [nodes_by_id[nid] for nid in sorted(referenced_nodes) if nid in nodes_by_id]
    return {"elements": [*kept_nodes, *kept_ways]}, dropped


def merge_osm_extracts(
    extracts: Sequence[tuple[str, Mapping[str, Any]]],
    *,
    dataset_id: str,
    name: str,
    source_reference: str,
    pedestrian_only: bool = True,
    max_edges: int | None = None,
) -> tuple[PedestrianNetworkDataset, dict[str, Any]]:
    """Losslessly merge multiple OSM element extracts with strict snapshot consistency checks."""
    if not extracts:
        raise ValueError("At least one OSM extract is required")

    merged_nodes: dict[int, dict[str, Any]] = {}
    node_sources: dict[int, set[str]] = defaultdict(set)
    merged_ways: dict[int, dict[str, Any]] = {}
    way_sources: dict[int, set[str]] = defaultdict(set)
    per_extract_nodes: dict[str, set[int]] = {}
    input_nodes_total = 0
    input_ways_total = 0

    for pack_label, payload in extracts:
        elements = payload.get("elements")
        if not isinstance(elements, list):
            raise ValueError(f"Extract '{pack_label}' must contain an 'elements' list")
        pack_node_ids: set[int] = set()
        for elem in elements:
            if not isinstance(elem, Mapping):
                continue
            etype = elem.get("type")
            if etype == "node" and "id" in elem and "lon" in elem and "lat" in elem:
                input_nodes_total += 1
                nid = int(elem["id"])
                lon, lat = validate_wgs84_lon_lat(elem["lon"], elem["lat"])
                tags = dict(elem.get("tags") or {})
                if not isinstance(tags, dict):
                    raise ValueError(f"Invalid tags for node {nid} in '{pack_label}'")
                existing = merged_nodes.get(nid)
                if existing is not None:
                    if (abs(existing["lon"] - lon) > COORD_TOLERANCE_DEG
                            or abs(existing["lat"] - lat) > COORD_TOLERANCE_DEG):
                        raise ValueError(f"Conflicting coordinates for shared OSM node {nid}")
                    existing_tags = existing["tags"]
                    for key, value in tags.items():
                        if key in existing_tags and existing_tags[key] != value:
                            raise ValueError(f"Conflicting tag '{key}' for shared OSM node {nid}")
                        existing_tags[key] = value
                else:
                    merged_nodes[nid] = {
                        "type": "node",
                        "id": nid,
                        "lon": lon,
                        "lat": lat,
                        "tags": tags,
                    }
                node_sources[nid].add(pack_label)
                pack_node_ids.add(nid)
            elif etype == "way" and "id" in elem:
                input_ways_total += 1
                wid = int(elem["id"])
                nodes = [int(n) for n in elem.get("nodes", [])]
                tags = dict(elem.get("tags") or {})
                existing = merged_ways.get(wid)
                if existing is not None:
                    if existing["nodes"] != nodes:
                        raise ValueError(f"Conflicting node sequence for shared OSM way {wid}")
                    if existing["tags"] != tags:
                        raise ValueError(f"Conflicting tags for shared OSM way {wid}")
                else:
                    merged_ways[wid] = {
                        "type": "way",
                        "id": wid,
                        "nodes": nodes,
                        "tags": tags,
                    }
                way_sources[wid].add(pack_label)
        per_extract_nodes[pack_label] = pack_node_ids

    shared_nodes = sum(1 for sources in node_sources.values() if len(sources) >= 2)
    shared_way_ids = [wid for wid, sources in way_sources.items() if len(sources) >= 2]
    all_node_ids = set(merged_nodes)
    cross_boundary_ways = 0
    for wid in shared_way_ids:
        way_nodes = merged_ways[wid]["nodes"]
        per_pack_counts = [
            sum(nid in per_extract_nodes[label] for nid in way_nodes)
            for label in way_sources[wid]
        ]
        union_count = sum(nid in all_node_ids for nid in way_nodes)
        if len(set(per_pack_counts)) > 1 or union_count > max(per_pack_counts):
            cross_boundary_ways += 1

    raw_merged: Mapping[str, Any] = {
        "elements": [
            *(merged_nodes[nid] for nid in sorted(merged_nodes)),
            *(merged_ways[wid] for wid in sorted(merged_ways)),
        ]
    }
    if pedestrian_only:
        filtered_payload, dropped = filter_pedestrian_elements(raw_merged)
    else:
        filtered_payload, dropped = dict(raw_merged), _empty_dropped()

    dataset = import_osm_json_elements(
        filtered_payload,
        split_edges=True,
        pedestrian_only=pedestrian_only,
        dataset_id=dataset_id,
        name=name,
        source_reference=source_reference,
    )
    if max_edges is not None and len(dataset.segments) > max_edges:
        raise ValueError(
            f"Merged extract has {len(dataset.segments)} edges, exceeding max_edges={max_edges}"
        )

    merge_stats = {
        "source_packs": [label for label, _ in extracts],
        "input_nodes_total": input_nodes_total,
        "unique_nodes": len(merged_nodes),
        "shared_nodes": shared_nodes,
        "input_ways_total": input_ways_total,
        "unique_ways": len(merged_ways),
        "shared_ways": len(shared_way_ids),
        "cross_boundary_ways": cross_boundary_ways,
        "segments": len(dataset.segments),
        "dropped_non_pedestrian": dropped,
        "invented_bridges": 0,
        "display_converted_to_pedestrian": False,
    }
    return dataset, merge_stats


def _tangent_window(lon: float, lat: float, radius_m: float):
    """General WGS84 local tangent-plane search window and segment distance helper."""
    lon, lat = validate_wgs84_lon_lat(lon, lat)
    if not (-89.9 <= lat <= 89.9) or not (1.0 <= radius_m <= 100.0):
        raise ValueError("Expected valid WGS84 latitude within [-89.9, 89.9] and radius 1-100 m")
    scale = cos(radians(lat))
    dy = degrees(radius_m / EARTH_RADIUS_M) * 1.01
    dx = dy / scale

    def xy(point: Sequence[float]) -> tuple[float, float]:
        return (
            radians(point[0] - lon) * EARTH_RADIUS_M * scale,
            radians(point[1] - lat) * EARTH_RADIUS_M,
        )

    def distance(a: Sequence[float], b: Sequence[float]) -> float:
        x, y = xy(a)
        bx, by = xy(b)
        u, v = bx - x, by - y
        length2 = u * u + v * v
        t = min(1.0, max(0.0, -(x * u + y * v) / length2)) if length2 else 0.0
        return hypot(x + t * u, y + t * v)

    return dx, dy, distance


def _segment_bearing_mod_180(coords: Sequence[Sequence[float]], lat: float) -> float:
    a, b = coords[0], coords[-1]
    return degrees(atan2((b[0] - a[0]) * cos(radians(lat)), b[1] - a[1])) % 180.0


def _segment_way_id(segment_id: str) -> str:
    if segment_id.startswith("OSM_W_"):
        parts = segment_id.split("_")
        if len(parts) >= 3:
            return parts[2]
    return segment_id


def _is_dedicated_pedestrian(tags: Mapping[str, Any]) -> bool:
    return str(tags.get("highway", "")).strip().lower() in DEDICATED_PEDESTRIAN_HIGHWAYS


def audit_topology(
    dataset: PedestrianNetworkDataset,
    *,
    profile_id: str = "narrow_robot_v1",
    parallel_distance_m: float = DEFAULT_PARALLEL_DISTANCE_M,
    parallel_angle_deg: float = DEFAULT_PARALLEL_ANGLE_DEG,
    merge_stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit network integrity, connectivity, parallel edges, and display/pedestrian separation."""
    profile = get_profile_by_id(profile_id)
    scores = evaluate_dataset_segments(dataset, profile)
    node_ids = {node.id for node in dataset.nodes}

    duplicate_segment_ids = len(dataset.segments) - len({seg.id for seg in dataset.segments})
    self_loops = 0
    non_positive_lengths = 0
    missing_endpoint_nodes = 0
    bare_vehicle_roads_in_graph = 0
    sidewalk_separate_roads_in_graph = 0
    centerline_with_road_width_in_graph = 0
    centerline_marked_compatible = 0

    undirected = nx.MultiGraph()
    directed_exploratory = nx.MultiDiGraph()
    for node_id in node_ids:
        undirected.add_node(node_id)
        directed_exploratory.add_node(node_id)

    unique_neighbors: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    pair_counts: Counter[tuple[str, str]] = Counter()
    highway_counts: Counter[str] = Counter()
    ped_allowed_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    dedicated_pedestrian_segments = 0
    centerline_candidate_segments = 0
    directed_segments = 0

    for seg in dataset.segments:
        tags = seg.infrastructure_tags
        highway = str(tags.get("highway", "")).strip().lower() or "unspecified"
        highway_counts[highway] += 1
        dedicated = _is_dedicated_pedestrian(tags)
        if dedicated:
            dedicated_pedestrian_segments += 1
        else:
            centerline_candidate_segments += 1

        if seg.from_node == seg.to_node:
            self_loops += 1
        if seg.length_m <= 0:
            non_positive_lengths += 1
        if seg.from_node not in node_ids or seg.to_node not in node_ids:
            missing_endpoint_nodes += 1
        else:
            undirected.add_edge(seg.from_node, seg.to_node, key=seg.id)
            unique_neighbors[seg.from_node].add(seg.to_node)
            unique_neighbors[seg.to_node].add(seg.from_node)
            pair = (seg.from_node, seg.to_node) if seg.from_node < seg.to_node else (seg.to_node, seg.from_node)
            pair_counts[pair] += 1

        is_separate = (
            highway not in EXPLICIT_PEDESTRIAN_HIGHWAYS
            and _has_separate_sidewalk(tags)
        )
        if is_separate:
            sidewalk_separate_roads_in_graph += 1
        elif not is_pedestrian_or_sidewalk_candidate_way(tags):
            bare_vehicle_roads_in_graph += 1

        if not dedicated and seg.width_m is not None and not any(k in tags for k in SIDEWALK_WIDTH_TAGS):
            centerline_with_road_width_in_graph += 1

        score = scores[seg.id]
        status_counts[score.status.value] += 1
        if not dedicated and (seg.pedestrian_allowed is True or score.status.value == "compatible"):
            centerline_marked_compatible += 1

        if seg.pedestrian_allowed is True:
            ped_allowed_counts["true"] += 1
        elif seg.pedestrian_allowed is False:
            ped_allowed_counts["false"] += 1
        else:
            ped_allowed_counts["null"] += 1

        if seg.directed:
            directed_segments += 1
        if score.status.value != "blocked" and seg.from_node in node_ids and seg.to_node in node_ids:
            directed_exploratory.add_edge(seg.from_node, seg.to_node, key=seg.id)
            if not seg.directed:
                directed_exploratory.add_edge(seg.to_node, seg.from_node, key=seg.id)

    isolated_nodes = sum(1 for neighbors in unique_neighbors.values() if len(neighbors) == 0)
    dead_end_nodes = sum(1 for neighbors in unique_neighbors.values() if len(neighbors) == 1)
    junction_nodes = sum(1 for neighbors in unique_neighbors.values() if len(neighbors) >= 3)

    components = sorted((len(comp) for comp in nx.connected_components(undirected)), reverse=True)
    sccs = sorted((len(comp) for comp in nx.strongly_connected_components(directed_exploratory)), reverse=True)

    multi_pairs = [count for count in pair_counts.values() if count > 1]
    display_lines_promoted = bare_vehicle_roads_in_graph + sidewalk_separate_roads_in_graph
    integrity_passed = all(
        value == 0
        for value in (
            duplicate_segment_ids,
            self_loops,
            non_positive_lengths,
            missing_endpoint_nodes,
            bare_vehicle_roads_in_graph,
            sidewalk_separate_roads_in_graph,
            centerline_with_road_width_in_graph,
            centerline_marked_compatible,
        )
    )

    parallel_footway_pairs = 0
    centerline_near_footway_pairs = 0
    if dataset.segments:
        index = AreaIndex(dataset)
        try:
            for seg in dataset.segments:
                coords = seg.geometry.coordinates
                xs = [pt[0] for pt in coords]
                ys = [pt[1] for pt in coords]
                mid_lon = (coords[0][0] + coords[-1][0]) / 2.0
                mid_lat = (coords[0][1] + coords[-1][1]) / 2.0
                dx, dy, dist_from_mid = _tangent_window(mid_lon, mid_lat, parallel_distance_m)
                b1 = _segment_bearing_mod_180(coords, mid_lat)
                way1 = _segment_way_id(seg.id)
                ded1 = _is_dedicated_pedestrian(seg.infrastructure_tags)
                hits = index.select(
                    min(xs) - dx,
                    min(ys) - dy,
                    max(xs) + dx,
                    max(ys) + dy,
                    250,
                )
                for other in hits:
                    if other.id <= seg.id:
                        continue
                    if {seg.from_node, seg.to_node} & {other.from_node, other.to_node}:
                        continue
                    if _segment_way_id(other.id) == way1:
                        continue
                    ocoords = other.geometry.coordinates
                    omid_lon = (ocoords[0][0] + ocoords[-1][0]) / 2.0
                    omid_lat = (ocoords[0][1] + ocoords[-1][1]) / 2.0
                    b2 = _segment_bearing_mod_180(ocoords, mid_lat)
                    delta = abs((b1 - b2 + 90.0) % 180.0 - 90.0)
                    if delta > parallel_angle_deg:
                        continue
                    d1 = min(dist_from_mid(a, b) for a, b in zip(ocoords, ocoords[1:]))
                    _, _, dist_from_other = _tangent_window(omid_lon, omid_lat, parallel_distance_m)
                    d2 = min(dist_from_other(a, b) for a, b in zip(coords, coords[1:]))
                    if min(d1, d2) > parallel_distance_m:
                        continue
                    ded2 = _is_dedicated_pedestrian(other.infrastructure_tags)
                    if ded1 and ded2:
                        parallel_footway_pairs += 1
                    elif ded1 != ded2:
                        centerline_near_footway_pairs += 1
        finally:
            index.db.close()

    report: dict[str, Any] = {
        "schema": SCHEMA,
        "method": METHOD,
        "dataset_id": dataset.dataset_id,
        "is_synthetic": dataset.is_synthetic,
        "license_id": dataset.license_id,
        "attribution": dataset.attribution,
        "display_converted_to_pedestrian": False,
        "routing_verified": False,
        "integrity": {
            "duplicate_segment_ids": duplicate_segment_ids,
            "self_loops": self_loops,
            "non_positive_lengths": non_positive_lengths,
            "missing_endpoint_nodes": missing_endpoint_nodes,
            "isolated_nodes": isolated_nodes,
            "bare_vehicle_roads_in_graph": bare_vehicle_roads_in_graph,
            "sidewalk_separate_roads_in_graph": sidewalk_separate_roads_in_graph,
            "centerline_with_road_width_in_graph": centerline_with_road_width_in_graph,
            "centerline_marked_compatible": centerline_marked_compatible,
            "display_lines_promoted": display_lines_promoted,
            "passed": integrity_passed,
        },
        "topology": {
            "nodes": len(dataset.nodes),
            "segments": len(dataset.segments),
            "total_length_m": round(sum(seg.length_m for seg in dataset.segments), 2),
            "directed_segments": directed_segments,
            "undirected_segments": len(dataset.segments) - directed_segments,
            "connected_components": len(components),
            "largest_component_nodes": components[0] if components else 0,
            "top_component_sizes": components[:5],
            "strongly_connected_components_exploratory": len(sccs),
            "largest_exploratory_scc_nodes": sccs[0] if sccs else 0,
            "dead_end_nodes": dead_end_nodes,
            "junction_nodes": junction_nodes,
            "highway_counts": dict(sorted(highway_counts.items())),
            "dedicated_pedestrian_segments": dedicated_pedestrian_segments,
            "centerline_candidate_segments": centerline_candidate_segments,
        },
        "parallel_edges": {
            "topological_multi_edge_node_pairs": len(multi_pairs),
            "topological_multi_edge_segments": sum(multi_pairs),
            "max_parallel_between_pair": max(multi_pairs, default=1),
            "spatial_distance_m": parallel_distance_m,
            "spatial_angle_deg": parallel_angle_deg,
            "parallel_footway_pairs": parallel_footway_pairs,
            "centerline_near_footway_pairs": centerline_near_footway_pairs,
        },
        "readiness": {
            "profile_id": profile_id,
            "status_counts": {
                "compatible": status_counts.get("compatible", 0),
                "blocked": status_counts.get("blocked", 0),
                "unknown": status_counts.get("unknown", 0),
            },
            "pedestrian_allowed_counts": {
                "true": ped_allowed_counts.get("true", 0),
                "false": ped_allowed_counts.get("false", 0),
                "null": ped_allowed_counts.get("null", 0),
            },
            "missing_metrics": {
                key: sum(getattr(seg, key) is None for seg in dataset.segments)
                for key in ("width_m", "slope_pct", "step_m", "hard_blocked_obstruction")
            },
            "strict_compatible_edges": status_counts.get("compatible", 0),
        },
    }
    if merge_stats is not None:
        report["merge"] = merge_stats
    return report


def write_audit_report(path: Path, report: dict[str, Any]) -> None:
    """Safely write a network-topology-v1 JSON report."""
    if path.is_symlink() or path.is_dir():
        raise ValueError("Unsafe report output path")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Unsafe report output path")
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
