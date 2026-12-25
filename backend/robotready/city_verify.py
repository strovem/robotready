"""Uniform 3-stage city verification pipeline (city-verification-v1).

Applies the exact same deterministic checks to every packaged city or raw OSM extract:
  1. Topology integrity and zero display-road promotion (network-topology-v1)
  2. Conservative association and abstention probes (reference-eval-v1, synthetic_fixture)
  3. Multi-profile route comparison exposing unknowns, bottlenecks, distance, and energy
"""
import argparse
from collections import deque
import json
from math import atan2, cos, degrees, radians
from pathlib import Path
from typing import Any

from robotready.core.compare import compare_profiles_on_route
from robotready.core.profiles import get_default_profiles, get_profile_by_id
from robotready.core.route import evaluate_dataset_segments
from robotready.lake import reference_set as rs
from robotready.lake.pose import Pose
from robotready.lake.spatial import Region, reasons
from robotready.models import PedestrianNetworkDataset, RouteMode, RouteStatus
from robotready.providers.geo import atlas
from robotready.providers.geo.osm_importer import import_osm_json_elements
from robotready.providers.geo.topology import (
    audit_topology,
    filter_pedestrian_elements,
)

SCHEMA = "city-verification-v1"
MAX_OSM_FILE_BYTES = 25_000_000
TURKIYE_ENVELOPE = (25.0, 35.0, 46.0, 43.0)


def _dataset_bbox(dataset: PedestrianNetworkDataset, pad_deg: float = 0.0005) -> list[float]:
    lons = [n.coordinates[0] for n in dataset.nodes]
    lats = [n.coordinates[1] for n in dataset.nodes]
    return [min(lons) - pad_deg, min(lats) - pad_deg, max(lons) + pad_deg, max(lats) + pad_deg]


def _within_turkiye(bbox: list[float]) -> bool:
    w, s, e, n = bbox
    tw, ts, te, tn = TURKIYE_ENVELOPE
    return ts <= s < n <= tn and tw <= w < e <= te


def _build_synthetic_probes(
    dataset: PedestrianNetworkDataset,
    reg: Region,
    reg_pano: Region,
) -> list[dict[str, Any]]:
    """Derive up to 6 deterministic synthetic_fixture probes from a city's own edges."""
    parallel_case = junction_case = opposite_case = None
    single_case = pano_case = no_heading_case = None
    provenance = f"synthetic_city_verify_probe_{dataset.dataset_id}"

    for edge in sorted(reg.edges.values(), key=lambda e: e.id):
        coords = edge.geometry.coordinates
        mid_lon = (coords[0][0] + coords[-1][0]) / 2.0
        mid_lat = (coords[0][1] + coords[-1][1]) / 2.0
        bearing = degrees(
            atan2((coords[-1][0] - coords[0][0]) * cos(radians(mid_lat)), coords[-1][1] - coords[0][1])
        ) % 360.0
        p_aligned = Pose(lon=mid_lon, lat=mid_lat, accuracy_m=2.0, heading=bearing)
        status, seg_id, cands = reg.associate(p_aligned)
        flags = set(reasons(p_aligned, cands, reg.bounds, panorama=False))
        hw = edge.infrastructure_tags.get("highway")

        if single_case is None and status == "candidate" and hw in ("footway", "path", "pedestrian"):
            single_case = {
                "case_id": f"{dataset.dataset_id[:24]}_single",
                "category": "single_street",
                "data_origin": "synthetic_fixture",
                "pose": p_aligned.model_dump(mode="json"),
                "panorama": False,
                "expected_action": "match",
                "expected_segment": seg_id,
                "expected_sidewalk": "uncertain",
                "expected_flags": [],
                "provenance": provenance,
            }
            p_nohdg = Pose(lon=mid_lon, lat=mid_lat, accuracy_m=2.0, heading=None)
            pano_case = {
                "case_id": f"{dataset.dataset_id[:24]}_pano",
                "category": "single_street",
                "data_origin": "synthetic_fixture",
                "pose": p_nohdg.model_dump(mode="json"),
                "panorama": True,
                "yaw": 0,
                "expected_action": "abstain",
                "expected_sidewalk": "uncertain",
                "expected_flags": ["panorama", "missing_heading"],
                "provenance": provenance,
            }
            no_heading_case = {
                "case_id": f"{dataset.dataset_id[:24]}_nohdg",
                "category": "single_street",
                "data_origin": "synthetic_fixture",
                "pose": p_nohdg.model_dump(mode="json"),
                "panorama": False,
                "expected_action": "abstain",
                "expected_sidewalk": "uncertain",
                "expected_flags": ["missing_heading"],
                "provenance": provenance,
            }
        if junction_case is None and status == "ambiguous" and "junction" in flags:
            junction_case = {
                "case_id": f"{dataset.dataset_id[:24]}_junction",
                "category": "intersection",
                "data_origin": "synthetic_fixture",
                "pose": p_aligned.model_dump(mode="json"),
                "panorama": False,
                "expected_action": "abstain",
                "expected_sidewalk": "uncertain",
                "expected_flags": ["junction"],
                "provenance": provenance,
            }
        if parallel_case is None and status == "ambiguous" and "competing_edges" in flags and "junction" not in flags:
            parallel_case = {
                "case_id": f"{dataset.dataset_id[:24]}_parallel",
                "category": "parallel_streets",
                "data_origin": "synthetic_fixture",
                "pose": p_aligned.model_dump(mode="json"),
                "panorama": False,
                "expected_action": "abstain",
                "expected_sidewalk": "uncertain",
                "expected_flags": ["competing_edges"],
                "provenance": provenance,
            }
        sw = edge.infrastructure_tags.get("sidewalk")
        if opposite_case is None and hw not in ("footway", "path", "pedestrian", "steps") and sw in ("left", "right"):
            opp = "right" if sw == "left" else "left"
            p_opp = Pose(lon=mid_lon, lat=mid_lat, accuracy_m=2.0, heading=bearing, side=opp)
            st_o, _, cands_o = reg.associate(p_opp)
            fl_o = set(reasons(p_opp, cands_o, reg.bounds, panorama=False))
            if st_o == "ambiguous" and "side_conflict" in fl_o:
                opposite_case = {
                    "case_id": f"{dataset.dataset_id[:24]}_opposite",
                    "category": "opposite_sidewalk",
                    "data_origin": "synthetic_fixture",
                    "pose": p_opp.model_dump(mode="json"),
                    "panorama": False,
                    "expected_action": "abstain",
                    "expected_sidewalk": "uncertain",
                    "expected_flags": sorted(fl_o & {"side_conflict", "centerline"}),
                    "provenance": provenance,
                }
        if all((parallel_case, junction_case, opposite_case, single_case, pano_case, no_heading_case)):
            break

    # Guarantee at least one conservative panorama abstention probe even if no isolated single street existed.
    if pano_case is None and reg.edges:
        first_edge = min(reg.edges.values(), key=lambda e: e.id)
        coords = first_edge.geometry.coordinates
        mid_lon = (coords[0][0] + coords[-1][0]) / 2.0
        mid_lat = (coords[0][1] + coords[-1][1]) / 2.0
        p_nohdg = Pose(lon=mid_lon, lat=mid_lat, accuracy_m=2.0, heading=None)
        st_p, _, cands_p = reg_pano.associate(p_nohdg)
        fl_p = sorted(reasons(p_nohdg, cands_p, reg_pano.bounds, panorama=True))
        if st_p != "candidate":
            pano_case = {
                "case_id": f"{dataset.dataset_id[:24]}_pano_fallback",
                "category": "single_street",
                "data_origin": "synthetic_fixture",
                "pose": p_nohdg.model_dump(mode="json"),
                "panorama": True,
                "yaw": 0,
                "expected_action": "abstain",
                "expected_sidewalk": "uncertain",
                "expected_flags": fl_p,
                "provenance": provenance,
            }

    return [c for c in (parallel_case, junction_case, opposite_case, single_case, pano_case, no_heading_case) if c]


def _pick_exploratory_pair(dataset: PedestrianNetworkDataset) -> tuple[str, str] | None:
    """Pick a deterministic O-D pair on the largest unblocked undirected component (same BFS heuristic as city.py)."""
    profile = get_profile_by_id("narrow_robot_v1")
    scores = evaluate_dataset_segments(dataset, profile)
    adj: dict[str, set[str]] = {n.id: set() for n in dataset.nodes}
    for seg in dataset.segments:
        if scores[seg.id].status.value == "blocked":
            continue
        adj[seg.from_node].add(seg.to_node)
        if not seg.directed:
            adj[seg.to_node].add(seg.from_node)

    seen: set[str] = set()
    largest: set[str] = set()
    for start in sorted(adj):
        if start in seen:
            continue
        comp: set[str] = {start}
        queue = deque([start])
        while queue:
            cur = queue.popleft()
            for nxt in adj[cur]:
                if nxt not in comp:
                    comp.add(nxt)
                    queue.append(nxt)
        seen.update(comp)
        if len(comp) > len(largest):
            largest = comp

    if len(largest) < 2:
        return None
    a = min(largest)
    dist: dict[str, int] = {a: 0}
    queue = deque([a])
    while queue:
        cur = queue.popleft()
        for nxt in sorted(adj[cur]):
            if nxt in largest and nxt not in dist:
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    b = max(((d, nid) for nid, d in dist.items()), key=lambda pair: (pair[0], pair[1]))[1]
    return (a, b) if a != b else None


def verify_city_dataset(
    dataset: PedestrianNetworkDataset,
    *,
    bbox: list[float] | None = None,
    dropped_non_pedestrian: dict[str, int] | None = None,
    wh_per_km: float = 40.0,
) -> dict[str, Any]:
    """Run all 3 uniform verification stages on one city dataset."""
    # Stage 1: Topology integrity & zero display-road promotion
    topo_report = audit_topology(dataset, profile_id="narrow_robot_v1")
    stage1_passed = bool(
        topo_report["integrity"]["passed"]
        and topo_report["integrity"]["display_lines_promoted"] == 0
    )
    stage1: dict[str, Any] = {
        "passed": stage1_passed,
        "schema": topo_report["schema"],
        "nodes": topo_report["topology"]["nodes"],
        "segments": topo_report["topology"]["segments"],
        "total_length_m": topo_report["topology"]["total_length_m"],
        "dedicated_pedestrian_segments": topo_report["topology"]["dedicated_pedestrian_segments"],
        "centerline_candidate_segments": topo_report["topology"]["centerline_candidate_segments"],
        "connected_components": topo_report["topology"]["connected_components"],
        "parallel_footway_pairs": topo_report["parallel_edges"]["parallel_footway_pairs"],
        "centerline_near_footway_pairs": topo_report["parallel_edges"]["centerline_near_footway_pairs"],
        "display_lines_promoted": topo_report["integrity"]["display_lines_promoted"],
        "strict_compatible_edges": topo_report["readiness"]["strict_compatible_edges"],
        "blocked_edges": topo_report["readiness"]["status_counts"]["blocked"],
        "unknown_edges": topo_report["readiness"]["status_counts"]["unknown"],
    }
    if dropped_non_pedestrian is not None:
        stage1["dropped_non_pedestrian"] = dropped_non_pedestrian

    # Stage 2: Conservative association & abstention probes (synthetic_fixture only)
    active_bbox = bbox if bbox is not None else _dataset_bbox(dataset)
    if _within_turkiye(active_bbox):
        reg = Region.from_dataset(dataset, active_bbox, panorama=False)
        reg_pano = Region.from_dataset(dataset, active_bbox, panorama=True)
        try:
            probes = _build_synthetic_probes(dataset, reg, reg_pano)
            if not probes:
                stage2 = {"passed": False, "skipped": False, "reason": "no_probes_derived"}
            else:
                ref = rs.ReferenceSet(
                    data_origin="synthetic_fixture",
                    region=dataset.dataset_id,
                    cases=probes,
                )
                ev = rs.evaluate(ref, dataset.dataset_id, regions={False: reg, True: reg_pano})
                m = ev["metrics"]
                stage2_passed = (
                    m["false_auto_assignments"] == 0
                    and m["wrong_segment_matches"] == 0
                    and m["heading_missing_auto_assigned"] == 0
                    and m["panorama_auto_assigned"] == 0
                )
                stage2 = {
                    "passed": stage2_passed,
                    "skipped": False,
                    "synthetic_only": True,
                    "schema": ev["schema"],
                    "cases": m["total_cases"],
                    "expected_abstain": m["expected_abstain"],
                    "correct_abstentions": m["correct_abstentions"],
                    "expected_match": m["expected_match"],
                    "correct_matches": m["correct_matches"],
                    "false_auto_assignments": m["false_auto_assignments"],
                    "wrong_segment_matches": m["wrong_segment_matches"],
                    "heading_missing_auto_assigned": m["heading_missing_auto_assigned"],
                    "panorama_auto_assigned": m["panorama_auto_assigned"],
                    "flag_checks_passed": m["flag_checks_passed"],
                    "flag_checks_total": m["flag_checks_total"],
                }
        finally:
            reg.index.db.close()
            reg_pano.index.db.close()
    else:
        stage2 = {"passed": True, "skipped": True, "reason": "outside_turkiye_tangent_envelope"}

    # Stage 3: Multi-profile route comparison (strict + exploration_unverified)
    pair = _pick_exploratory_pair(dataset)
    profiles = get_default_profiles()
    if pair is None:
        stage3 = {"passed": False, "reason": "no_unblocked_pair"}
    else:
        start_node, end_node = pair
        strict_cmp = compare_profiles_on_route(
            dataset, start_node, end_node, profiles,
            mode=RouteMode.STRICT, wh_per_km=wh_per_km, max_candidates=3,
        )
        exp_cmp = compare_profiles_on_route(
            dataset, start_node, end_node, profiles,
            mode=RouteMode.EXPLORATION_UNVERIFIED, wh_per_km=wh_per_km, max_candidates=3,
        )
        strict_found = len(strict_cmp.comparison.profiles_with_route)
        raw_osm_safe = (stage1["strict_compatible_edges"] > 0) or (strict_found == 0)
        exp_rows = [
            {
                "profile_id": row.profile_id,
                "status": row.status.value,
                "length_m": row.top_length_m,
                "unknown_count": row.top_unknown_count,
                "unverified_m": row.top_unverified_m,
                "bottleneck_count": len(row.top_bottleneck_ids),
                "estimated_wh": row.top_estimated_wh,
            }
            for row in exp_cmp.profiles
        ]
        exp_surfaces_evidence = all(
            (r["status"] != RouteStatus.FOUND.value)
            or (
                r["length_m"] is not None
                and r["estimated_wh"] is not None
                and (stage1["strict_compatible_edges"] > 0 or r["unknown_count"] > 0)
            )
            for r in exp_rows
        )
        stage3 = {
            "passed": bool(raw_osm_safe and exp_surfaces_evidence),
            "schema": strict_cmp.schema_version,
            "start_node": start_node,
            "end_node": end_node,
            "wh_per_km": wh_per_km,
            "strict_found_profiles": strict_found,
            "strict_gap_diagnoses": {row.profile_id: row.gap_diagnosis for row in strict_cmp.profiles},
            "exploration_profiles": exp_rows,
            "routing_verified": False,
        }

    all_passed = bool(stage1["passed"] and stage2["passed"] and stage3["passed"])
    return {
        "schema": SCHEMA,
        "dataset_id": dataset.dataset_id,
        "is_synthetic": dataset.is_synthetic,
        "license_id": dataset.license_id,
        "attribution": dataset.attribution,
        "routing_verified": False,
        "ground_truth_for_city": False,
        "all_passed": all_passed,
        "stages": {
            "topology": stage1,
            "association": stage2,
            "route_comparison": stage3,
        },
    }


def _load_osm_file(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("OSM dosyası bulunamadı veya güvenli değil.")
    if path.stat().st_size > MAX_OSM_FILE_BYTES:
        raise ValueError("OSM dosyası boyut sınırını aşıyor (25 MB).")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise ValueError("Geçersiz OSM JSON yapısı ('elements' listesi eksik).")
    return payload


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    if path.is_symlink() or path.is_dir():
        raise ValueError("Güvensiz çıktı yolu.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Güvensiz çıktı yolu.")
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def format_city_verification(report: dict[str, Any]) -> str:
    """Return a concise Turkish summary for single or multi-city verification."""
    items = report["cities"] if "cities" in report else [report]
    lines = [f"Şehir doğrulama özeti · {SCHEMA} · toplam {len(items)} veri seti"]
    for item in items:
        s1 = item["stages"]["topology"]
        s2 = item["stages"]["association"]
        s3 = item["stages"]["route_comparison"]
        verdict = "GEÇTİ" if item["all_passed"] else "KALDI"
        assoc_txt = (
            "atlandı"
            if s2.get("skipped")
            else f"{s2.get('correct_abstentions', 0)}/{s2.get('expected_abstain', 0)} çekinme, "
                 f"{s2.get('false_auto_assignments', 0)} hatalı atama"
        )
        exp_txt = " · ".join(
            f"{r['profile_id']}={r['status']}"
            + (f" ({r['length_m']:.1f} m, bil.={r['unknown_count']}, {r['estimated_wh']} Wh)"
               if r["length_m"] is not None else "")
            for r in s3.get("exploration_profiles", [])
        )
        lines.append(
            f"- {item['dataset_id']}: {verdict} | "
            f"Topoloji: {s1['nodes']} düğüm, {s1['segments']} kesim, paralel={s1['parallel_footway_pairs']}, dönüşüm={s1['display_lines_promoted']} | "
            f"Eşleştirme (sentetik): {assoc_txt} | "
            f"Katı bulunan={s3.get('strict_found_profiles', 0)} · Keşif: {exp_txt}"
        )
    lines.append("Bu doğrulama yazılım ve politika tutarlılığı içindir; saha geçiş onayı sağlamaz.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--pack", help="Packaged atlas city key")
    target.add_argument("--all-packs", action="store_true", help="Verify all packaged atlas city extracts")
    target.add_argument("--osm-file", type=Path, help="Raw OSM elements JSON file")
    parser.add_argument("--dataset-id", default=None, help="Optional dataset ID for --osm-file")
    parser.add_argument("--wh-per-km", type=float, default=40.0, help="Nominal consumption assumption (Wh/km)")
    parser.add_argument("--output", type=Path, default=None, help="Optional path to write city-verification-v1 JSON")
    parser.add_argument("--strict", action="store_true", help="Exit 2 if any verification gate fails")
    args = parser.parse_args(argv)

    try:
        if not (0.0 < args.wh_per_km <= 1e6):
            raise ValueError("--wh-per-km pozitif ve sonlu olmalıdır.")
        catalog = atlas.catalog()
        if args.pack:
            if args.pack not in catalog:
                raise ValueError(f"Bilinmeyen atlas paketi: {args.pack}")
            report = verify_city_dataset(
                atlas.load_city(args.pack),
                bbox=catalog[args.pack]["bbox"],
                wh_per_km=args.wh_per_km,
            )
            all_passed = report["all_passed"]
        elif args.all_packs:
            cities = [
                verify_city_dataset(
                    atlas.load_city(key),
                    bbox=catalog[key]["bbox"],
                    wh_per_km=args.wh_per_km,
                )
                for key in sorted(catalog)
            ]
            all_passed = all(c["all_passed"] for c in cities)
            report = {
                "schema": SCHEMA,
                "routing_verified": False,
                "ground_truth_for_city": False,
                "all_passed": all_passed,
                "cities": cities,
            }
        else:
            raw = _load_osm_file(args.osm_file)
            filtered, dropped = filter_pedestrian_elements(raw)
            ds_id = args.dataset_id or f"osm_city_verify_{args.osm_file.stem}"
            ds = import_osm_json_elements(
                filtered,
                split_edges=True,
                pedestrian_only=True,
                dataset_id=ds_id,
                name=f"City verification extract ({ds_id})",
                source_reference=f"local-osm-file:{args.osm_file.name}",
            )
            report = verify_city_dataset(ds, dropped_non_pedestrian=dropped, wh_per_km=args.wh_per_km)
            all_passed = report["all_passed"]

        if args.output is not None:
            _write_json(args.output, report)
        print(format_city_verification(report), flush=True)
        if args.strict and not all_passed:
            return 2
        return 0
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
