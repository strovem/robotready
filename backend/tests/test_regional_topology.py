"""Offline tests for regional OSM pedestrian filtering, lossless merges, and parallel-edge auditing."""
import json
from math import cos, degrees, radians
from pathlib import Path
import subprocess
import sys

import networkx as nx
import pytest

from robotready.core.gaps import diagnose
from robotready.core.pareto import find_alternative_routes
from robotready.core.profiles import get_profile_by_id
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.models import (
    EvidenceStatus,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    RouteMode,
    RouteStatus,
)
from robotready.providers.geo import atlas
from robotready.providers.geo.geometry import EARTH_RADIUS_M
from robotready.providers.geo.osm_importer import import_osm_json_elements
from robotready.providers.geo.topology import (
    audit_topology,
    filter_pedestrian_elements,
    merge_osm_extracts,
)

BACKEND_DIR = str(Path(__file__).resolve().parents[1])


def _xy(x: float, y: float) -> dict[str, float]:
    return {
        "lon": 30.5 + degrees(x / (EARTH_RADIUS_M * cos(radians(39.77)))),
        "lat": 39.77 + degrees(y / EARTH_RADIUS_M),
    }


def _meas(value: float, unit: MeasurementUnit, ev_id: str) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=[ev_id],
        method=MeasurementMethod.CALIBRATED_METRIC,
        status=EvidenceStatus.OBSERVED,
    )


def test_filter_and_pedestrian_only_never_promote_display_roads():
    nodes = [
        dict(type="node", id=1, **_xy(0, 0)),
        dict(type="node", id=2, **_xy(50, 0)),
        dict(type="node", id=3, **_xy(100, 0)),
        dict(type="node", id=4, **_xy(0, 30)),
        dict(type="node", id=5, **_xy(50, 30)),
    ]
    ways = [
        dict(type="way", id=1, nodes=[1, 2], tags={"highway": "residential"}),
        dict(type="way", id=2, nodes=[1, 2], tags={"highway": "primary"}),
        dict(type="way", id=3, nodes=[1, 2], tags={"highway": "secondary"}),
        dict(type="way", id=4, nodes=[1, 2], tags={"highway": "unclassified"}),
        dict(type="way", id=5, nodes=[1, 2], tags={"highway": "service"}),
        dict(type="way", id=6, nodes=[1, 2], tags={"highway": "track"}),
        dict(type="way", id=7, nodes=[1, 2], tags={"highway": "motorway"}),
        dict(type="way", id=8, nodes=[1, 2], tags={"highway": "residential", "sidewalk": "separate"}),
        dict(type="way", id=9, nodes=[1, 2], tags={"highway": "cycleway"}),
        dict(type="way", id=10, nodes=[1, 2], tags={"highway": "pedestrian", "area": "yes"}),
        dict(type="way", id=11, nodes=[1, 2], tags={"highway": "residential", "sidewalk": "both", "foot": "no"}),
        dict(type="way", id=12, nodes=[1, 2], tags={"building": "yes"}),
        dict(type="way", id=101, nodes=[1, 2], tags={"highway": "footway"}),
        dict(type="way", id=102, nodes=[2, 3], tags={"highway": "pedestrian"}),
        dict(type="way", id=103, nodes=[1, 4], tags={"highway": "steps", "surface": "paving_stones"}),
        dict(type="way", id=104, nodes=[4, 5], tags={"highway": "cycleway", "foot": "designated"}),
        dict(type="way", id=105, nodes=[1, 5], tags={"highway": "residential", "sidewalk": "both", "width": "9.0"}),
    ]
    payload = {"elements": nodes + ways}
    filtered, dropped = filter_pedestrian_elements(payload)
    assert dropped == {
        "area_polygons": 1,
        "motor_only_roads": 1,
        "cycleway_without_foot": 1,
        "sidewalk_separate_roads": 1,
        "restricted_roads": 1,
        "bare_vehicle_roads": 6,
        "other_non_highway": 1,
        "display_lines_promoted": 0,
    }
    kept_way_ids = {elem["id"] for elem in filtered["elements"] if elem["type"] == "way"}
    assert kept_way_ids == {101, 102, 103, 104, 105}

    ds = import_osm_json_elements(
        payload,
        split_edges=True,
        pedestrian_only=True,
        dataset_id="osm_filtered_test",
        name="Filtered test",
        source_reference="synthetic",
    )
    assert len(ds.segments) == 5
    by_id = {seg.id: seg for seg in ds.segments}
    road_cand = by_id["OSM_W_105_0"]
    assert road_cand.pedestrian_allowed is None
    assert road_cand.width_m is None  # 9.0 m carriageway width must NOT become sidewalk width

    profile = get_profile_by_id("narrow_robot_v1")
    assert evaluate_dataset_segments(ds, profile)["OSM_W_105_0"].status.value == "unknown"

    report = audit_topology(ds)
    assert report["integrity"]["passed"] is True
    assert report["integrity"]["display_lines_promoted"] == 0
    assert report["topology"]["dedicated_pedestrian_segments"] == 4
    assert report["topology"]["centerline_candidate_segments"] == 1

    # Auditing an unfiltered import catches bare vehicle roads and sidewalk=separate leaks
    unfiltered = import_osm_json_elements(
        payload,
        split_edges=True,
        pedestrian_only=False,
        dataset_id="osm_unfiltered_test",
        name="Unfiltered test",
        source_reference="synthetic",
    )
    bad_report = audit_topology(unfiltered)
    assert bad_report["integrity"]["passed"] is False
    assert bad_report["integrity"]["bare_vehicle_roads_in_graph"] > 0
    assert bad_report["integrity"]["sidewalk_separate_roads_in_graph"] == 1
    assert bad_report["integrity"]["display_lines_promoted"] > 0


def test_merge_extracts_stitches_boundary_without_bridging_and_rejects_conflicts():
    n1 = dict(type="node", id=1, **_xy(0, 0))
    n2 = dict(type="node", id=2, **_xy(20, 0))
    n3 = dict(type="node", id=3, **_xy(40, 0))
    n4 = dict(type="node", id=4, **_xy(60, 0))
    n10 = dict(type="node", id=10, **_xy(0, 80))
    n11 = dict(type="node", id=11, **_xy(20, 80))
    n12 = dict(type="node", id=12, **_xy(60, 80))
    n13 = dict(type="node", id=13, **_xy(80, 80))

    cross_way = dict(type="way", id=100, nodes=[1, 2, 3, 4], tags={"highway": "footway"})
    gapped_way = dict(type="way", id=200, nodes=[10, 11, 999, 12, 13], tags={"highway": "footway"})
    pack_a = {"elements": [n1, n2, n10, n11, cross_way, gapped_way]}
    pack_b = {"elements": [n3, n4, n12, n13, cross_way, gapped_way]}

    ds, stats = merge_osm_extracts(
        [("pack_a", pack_a), ("pack_b", pack_b)],
        dataset_id="osm_merge_test",
        name="Merge test",
        source_reference="synthetic",
    )
    seg_ids = {seg.id for seg in ds.segments}
    # Cross-boundary pair (2, 3) is stitched cleanly without renumbering
    assert {"OSM_W_100_0", "OSM_W_100_1", "OSM_W_100_2"} <= seg_ids
    # Missing node 999 is never bridged across (11, 12)
    assert {"OSM_W_200_0", "OSM_W_200_3"} <= seg_ids
    assert "OSM_W_200_1" not in seg_ids and "OSM_W_200_2" not in seg_ids
    assert stats["cross_boundary_ways"] == 2
    assert stats["invented_bridges"] == 0
    assert stats["display_converted_to_pedestrian"] is False

    # Conflicting shared node coordinates rejected
    n2_moved = dict(type="node", id=2, **_xy(20.5, 0))
    with pytest.raises(ValueError, match="Conflicting coordinates"):
        merge_osm_extracts(
            [("a", {"elements": [n1, n2, cross_way]}), ("b", {"elements": [n2_moved, n3, cross_way]})],
            dataset_id="bad_coord", name="Bad", source_reference="synthetic",
        )

    # Conflicting shared node tags rejected
    n2_t1 = dict(type="node", id=2, **_xy(20, 0), tags={"kerb": "lowered"})
    n2_t2 = dict(type="node", id=2, **_xy(20, 0), tags={"kerb": "raised"})
    with pytest.raises(ValueError, match="Conflicting tag"):
        merge_osm_extracts(
            [("a", {"elements": [n1, n2_t1, cross_way]}), ("b", {"elements": [n2_t2, n3, cross_way]})],
            dataset_id="bad_tag", name="Bad", source_reference="synthetic",
        )

    # Conflicting shared way node list and tags rejected
    cross_way_alt = dict(type="way", id=100, nodes=[1, 3, 2, 4], tags={"highway": "footway"})
    with pytest.raises(ValueError, match="Conflicting node sequence"):
        merge_osm_extracts(
            [("a", {"elements": [n1, n2, cross_way]}), ("b", {"elements": [n3, n4, cross_way_alt]})],
            dataset_id="bad_way_nodes", name="Bad", source_reference="synthetic",
        )
    cross_way_tags = dict(type="way", id=100, nodes=[1, 2, 3, 4], tags={"highway": "pedestrian"})
    with pytest.raises(ValueError, match="Conflicting tags"):
        merge_osm_extracts(
            [("a", {"elements": [n1, n2, cross_way]}), ("b", {"elements": [n3, n4, cross_way_tags]})],
            dataset_id="bad_way_tags", name="Bad", source_reference="synthetic",
        )

    # max_edges guard enforced
    with pytest.raises(ValueError, match="max_edges"):
        merge_osm_extracts(
            [("a", pack_a), ("b", pack_b)],
            dataset_id="too_big", name="Big", source_reference="synthetic", max_edges=3,
        )


def test_parallel_edges_detected_and_preserved_in_routing_pareto_and_gaps():
    nodes = [
        dict(type="node", id=1, **_xy(0, 0)),
        dict(type="node", id=2, **_xy(50, 0)),
        dict(type="node", id=3, **_xy(100, 0)),
        # Spatially parallel opposing footway 12 m north
        dict(type="node", id=4, **_xy(0, 12)),
        dict(type="node", id=5, **_xy(50, 12)),
        # Vehicle centerline with sidewalk=both 10 m south
        dict(type="node", id=6, **_xy(0, -10)),
        dict(type="node", id=7, **_xy(50, -10)),
    ]
    ways = [
        # Pair 1: two distinct footways between exact same nodes (1, 2)
        dict(type="way", id=1, nodes=[1, 2], tags={"highway": "footway", "surface": "asphalt"}),
        dict(type="way", id=2, nodes=[1, 2], tags={"highway": "footway", "surface": "paving_stones"}),
        # Pair 2: blocked steps parallel to eligible footway between (2, 3)
        dict(type="way", id=3, nodes=[2, 3], tags={"highway": "steps", "surface": "paving_stones"}),
        dict(type="way", id=4, nodes=[2, 3], tags={"highway": "footway", "surface": "asphalt"}),
        # Spatially parallel footway 12 m north
        dict(type="way", id=5, nodes=[4, 5], tags={"highway": "footway"}),
        # Parallel residential centerline candidate 10 m south
        dict(type="way", id=6, nodes=[6, 7], tags={"highway": "residential", "sidewalk": "both"}),
    ]
    ds = import_osm_json_elements(
        {"elements": nodes + ways},
        split_edges=True,
        pedestrian_only=True,
        dataset_id="osm_parallel_test",
        name="Parallel test",
        source_reference="synthetic",
    )
    report = audit_topology(ds)
    assert report["integrity"]["passed"] is True
    par = report["parallel_edges"]
    assert par["topological_multi_edge_node_pairs"] == 2
    assert par["topological_multi_edge_segments"] == 4
    assert par["max_parallel_between_pair"] == 2
    assert par["parallel_footway_pairs"] >= 1
    assert par["centerline_near_footway_pairs"] >= 1

    # Add synthetic verified measurements to eligible edges so strict routing & Pareto run
    ev_id = ds.evidence[0].id
    measured = []
    for seg in ds.segments:
        if seg.id in ("OSM_W_1_0", "OSM_W_4_0"):
            measured.append(seg.model_copy(update={
                "width_m": _meas(1.6, MeasurementUnit.METERS, ev_id),
                "slope_pct": _meas(1.0, MeasurementUnit.PERCENT, ev_id),
                "step_m": _meas(0.0, MeasurementUnit.METERS, ev_id),
                "hard_blocked_obstruction": False,
                "surface_rating_0_100": _meas(90.0, MeasurementUnit.RATING_0_100, ev_id),
                "obstacle_rating_0_100": _meas(90.0, MeasurementUnit.RATING_0_100, ev_id),
                "crossing_rating_0_100": _meas(85.0, MeasurementUnit.RATING_0_100, ev_id),
                "network_rating_0_100": _meas(85.0, MeasurementUnit.RATING_0_100, ev_id),
            }))
        elif seg.id == "OSM_W_2_0":
            measured.append(seg.model_copy(update={
                "width_m": _meas(1.2, MeasurementUnit.METERS, ev_id),
                "slope_pct": _meas(3.0, MeasurementUnit.PERCENT, ev_id),
                "step_m": _meas(0.01, MeasurementUnit.METERS, ev_id),
                "hard_blocked_obstruction": False,
                "surface_rating_0_100": _meas(65.0, MeasurementUnit.RATING_0_100, ev_id),
                "obstacle_rating_0_100": _meas(70.0, MeasurementUnit.RATING_0_100, ev_id),
                "crossing_rating_0_100": _meas(70.0, MeasurementUnit.RATING_0_100, ev_id),
                "network_rating_0_100": _meas(70.0, MeasurementUnit.RATING_0_100, ev_id),
            }))
        else:
            measured.append(seg)
    verified_ds = ds.model_copy(update={"segments": measured})
    profile = get_profile_by_id("narrow_robot_v1")

    # plan_route avoids blocked parallel steps edge (OSM_W_3_0) and uses OSM_W_4_0
    route = plan_route(verified_ds, "OSM_N_1", "OSM_N_3", profile, mode=RouteMode.STRICT)
    assert route.status == RouteStatus.FOUND
    assert route.segment_ids == ["OSM_W_1_0", "OSM_W_4_0"]

    # Pareto preserves BOTH distinct parallel choices between OSM_N_1 and OSM_N_2
    alt = find_alternative_routes(verified_ds, "OSM_N_1", "OSM_N_2", profile, max_candidates=3, mode=RouteMode.STRICT)
    assert alt.status == RouteStatus.FOUND
    assert {tuple(c.segment_ids) for c in alt.candidates} == {("OSM_W_1_0",), ("OSM_W_2_0",)}

    # gaps.diagnose picks the verified parallel edge instead of an unverified sibling
    gap_report = diagnose(verified_ds, profile, "OSM_N_1", "OSM_N_3")
    assert gap_report.diagnosis == "strict_connected"
    assert gap_report.gaps == []


def test_eskisehir_packs_and_regional_union_topology():
    keys = ["osm_city_eskisehir", "osm_city_eskisehir_kuzey", "osm_city_eskisehir_sazova"]
    for key in keys:
        ds = atlas.load_city(key)
        rep = audit_topology(ds)
        assert rep["integrity"]["passed"] is True
        assert rep["integrity"]["display_lines_promoted"] == 0
        assert rep["readiness"]["strict_compatible_edges"] == 0
        assert rep["routing_verified"] is False

    extracts = [(key, json.loads((atlas.ROOT / f"{key}.json").read_text(encoding="utf-8"))) for key in keys]
    merged, stats = merge_osm_extracts(
        extracts,
        dataset_id="osm_city_eskisehir_regional",
        name="Eskişehir Bölgesel Yaya Ağı",
        source_reference="https://download.geofabrik.de/europe/turkey/turkey-261216.osm.pbf",
    )
    assert merged.is_synthetic is False
    assert merged.license_id == "ODbL-1.0"
    assert stats["unique_nodes"] == 4366
    assert stats["shared_nodes"] == 140
    assert stats["segments"] == 4413
    assert stats["cross_boundary_ways"] == 7
    assert stats["invented_bridges"] == 0

    union_report = audit_topology(merged, merge_stats=stats)
    assert union_report["integrity"]["passed"] is True
    assert union_report["integrity"]["display_lines_promoted"] == 0
    assert union_report["readiness"]["strict_compatible_edges"] == 0

    # Verify Sazova remains disconnected from Center/Kuzey (no invented bridges)
    center_nodes = {n.id for n in atlas.load_city("osm_city_eskisehir").nodes}
    kuzey_nodes = {n.id for n in atlas.load_city("osm_city_eskisehir_kuzey").nodes}
    sazova_nodes = {n.id for n in atlas.load_city("osm_city_eskisehir_sazova").nodes}
    ug = nx.Graph()
    for seg in merged.segments:
        ug.add_edge(seg.from_node, seg.to_node)
    sazova_node = next(iter(sazova_nodes))
    sazova_comp = nx.node_connected_component(ug, sazova_node)
    assert not (sazova_comp & (center_nodes | kuzey_nodes))

    profile = get_profile_by_id("narrow_robot_v1")
    center_only = center_nodes - kuzey_nodes
    kuzey_only = kuzey_nodes - center_nodes
    start_node = end_node = None
    for comp in nx.connected_components(ug):
        c_part = comp & center_only
        k_part = comp & kuzey_only
        if c_part and k_part:
            assert len(c_part) == 17 and len(k_part) == 24
            start_node = sorted(c_part)[0]
            end_node = sorted(k_part)[0]
            break
    assert start_node is not None and end_node is not None

    # The sole Center<->Kuzey topological component crosses blocked steps/restricted footways.
    strict_res = plan_route(merged, start_node, end_node, profile, mode=RouteMode.STRICT)
    assert strict_res.status == RouteStatus.NO_PATH
    exp_res = plan_route(merged, start_node, end_node, profile, mode=RouteMode.EXPLORATION_UNVERIFIED)
    assert exp_res.status == RouteStatus.NO_PATH
    assert diagnose(merged, profile, start_node, end_node).diagnosis == "blocked"

    # Inside the largest unblocked component, strict remains no_path while exploration connects.
    scores = evaluate_dataset_segments(merged, profile)
    unblocked_g = nx.Graph()
    for seg in merged.segments:
        if scores[seg.id].status.value != "blocked":
            unblocked_g.add_edge(seg.from_node, seg.to_node)
    largest_unblocked = sorted(max(nx.connected_components(unblocked_g), key=len))
    a_node, b_node = largest_unblocked[0], largest_unblocked[-1]
    assert plan_route(merged, a_node, b_node, profile, mode=RouteMode.STRICT).status == RouteStatus.NO_PATH
    assert plan_route(merged, a_node, b_node, profile, mode=RouteMode.EXPLORATION_UNVERIFIED).status == RouteStatus.FOUND


def test_network_audit_cli_inspect_merge_and_strict_exit(tmp_path):
    res_ins = subprocess.run(
        [sys.executable, "-m", "robotready.network_audit", "inspect",
         "--pack", "osm_city_eskisehir", "--strict-integrity"],
        cwd=BACKEND_DIR, capture_output=True, text=True, check=False,
    )
    assert res_ins.returncode == 0, res_ins.stderr
    assert "GEÇTİ" in res_ins.stdout

    report_out = tmp_path / "regional_report.json"
    res_mrg = subprocess.run(
        [sys.executable, "-m", "robotready.network_audit", "merge",
         "--packs", "osm_city_eskisehir", "osm_city_eskisehir_kuzey", "osm_city_eskisehir_sazova",
         "--strict-integrity", "--output-report", str(report_out)],
        cwd=BACKEND_DIR, capture_output=True, text=True, check=False,
    )
    assert res_mrg.returncode == 0, res_mrg.stderr
    data = json.loads(report_out.read_text(encoding="utf-8"))
    assert data["schema"] == "network-topology-v1"
    assert data["merge"]["cross_boundary_ways"] == 7
    assert data["merge"]["invented_bridges"] == 0

    raw_file = tmp_path / "raw_with_vehicle_road.json"
    raw_file.write_text(json.dumps({
        "elements": [
            dict(type="node", id=1, **_xy(0, 0)),
            dict(type="node", id=2, **_xy(40, 0)),
            dict(type="way", id=1, nodes=[1, 2], tags={"highway": "residential"}),
            dict(type="way", id=2, nodes=[1, 2], tags={"highway": "footway"}),
        ]
    }), encoding="utf-8")
    res_fail = subprocess.run(
        [sys.executable, "-m", "robotready.network_audit", "audit-file",
         "--file", str(raw_file), "--strict-integrity"],
        cwd=BACKEND_DIR, capture_output=True, text=True, check=False,
    )
    assert res_fail.returncode == 2
    assert "KALDI" in res_fail.stdout

    res_ok = subprocess.run(
        [sys.executable, "-m", "robotready.network_audit", "audit-file",
         "--file", str(raw_file), "--pedestrian-only", "--strict-integrity"],
        cwd=BACKEND_DIR, capture_output=True, text=True, check=False,
    )
    assert res_ok.returncode == 0, res_ok.stderr
    assert "GEÇTİ" in res_ok.stdout
