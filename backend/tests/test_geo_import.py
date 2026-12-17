"""Tests for WGS84 geometry utilities and GeoJSON / OSM pedestrian importers (M2)."""

from __future__ import annotations

import httpx
import pytest

from robotready.core.profiles import get_profile_by_id
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.models import AssessmentStatus, DatasetMode, RouteStatus, SourceType
from robotready.providers.geo.geojson_importer import (
    import_geojson_pedestrian_network,
    load_sample_geojson_dataset,
)
from robotready.providers.geo.geometry import (
    validate_crs_is_wgs84,
    wgs84_linestring_length_m,
)
from robotready.providers.geo.osm_importer import (
    OSMProviderUnavailableError,
    fetch_osm_bbox,
    import_osm_json_elements,
    load_imported_osm_dataset,
)


def test_wgs84_geodesic_length_and_crs_validation() -> None:
    # 0.001 deg latitude near equator is ~111.19 m
    dist = wgs84_linestring_length_m([(0.0, 0.0), (0.0, 0.001)])
    assert 110.0 <= dist <= 112.5

    with pytest.raises(ValueError, match="Unsupported CRS"):
        validate_crs_is_wgs84(
            {"type": "FeatureCollection", "crs": {"properties": {"name": "EPSG:3857"}}}
        )

    # Zero-length identical points rejected
    with pytest.raises(ValueError, match="> 0 metres"):
        wgs84_linestring_length_m([(28.977, 41.008), (28.977, 41.008)])


def test_sample_geojson_preserves_unknown_road_centreline() -> None:
    ds = load_sample_geojson_dataset()
    assert ds.dataset_mode == DatasetMode.IMPORTED
    assert ds.is_synthetic is False
    assert len(ds.segments) == 3

    seg_by_id = {s.id: s for s in ds.segments}
    assert seg_by_id["GJ_01"].pedestrian_allowed is True
    assert seg_by_id["GJ_01"].width_m is not None
    assert seg_by_id["GJ_01"].width_m.value == 1.8

    # GJ_03 is a residential road centreline without sidewalk/foot tags
    assert seg_by_id["GJ_03"].pedestrian_allowed is None
    assert seg_by_id["GJ_03"].width_m is None
    assert seg_by_id["GJ_03"].slope_pct is None


def test_geojson_rejects_non_wgs84_crs_and_projected_coords() -> None:
    bad_crs = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "EPSG:3857"}},
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[0, 0], [0.001, 0]]},
                "properties": {},
            }
        ],
    }
    with pytest.raises(ValueError, match="Unsupported CRS"):
        import_geojson_pedestrian_network(bad_crs)

    bad_coords = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[3225000.0, 5012000.0], [3225100.0, 5012000.0]],
                },
                "properties": {},
            }
        ],
    }
    with pytest.raises(ValueError, match="WGS84"):
        import_geojson_pedestrian_network(bad_coords)


def test_osm_importer_handles_closed_rings_unknown_fields_and_road_centrelines() -> None:
    sample_osm = {
        "version": 0.6,
        "elements": [
            {"type": "node", "id": 1, "lon": 28.9775, "lat": 41.0080},
            {"type": "node", "id": 2, "lon": 28.9780, "lat": 41.0080},
            {"type": "node", "id": 3, "lon": 28.9780, "lat": 41.0085},
            {
                "type": "way",
                "id": 100,
                "nodes": [1, 2, 3, 1],  # Closed ring must split cleanly without self-loops
                "tags": {"highway": "pedestrian", "surface": "paving_stones"},
            },
            {
                "type": "way",
                "id": 200,
                "nodes": [1, 2],
                "tags": {"highway": "residential", "surface": "asphalt"},  # No sidewalk tag!
            },
        ],
    }
    ds = import_osm_json_elements(sample_osm)
    assert ds.dataset_mode == DatasetMode.IMPORTED
    assert ds.is_synthetic is False
    assert ds.license_id == "ODbL-1.0"
    assert all(s.source_type == SourceType.OSM for s in ds.segments)

    by_id = {s.id: s for s in ds.segments}
    assert "OSM_W_100_a" in by_id
    assert "OSM_W_100_b" in by_id
    assert by_id["OSM_W_100_a"].pedestrian_allowed is True
    assert by_id["OSM_W_100_a"].width_m is None  # Unknown stays null

    # Road without sidewalk/foot tag keeps pedestrian_allowed=None
    assert by_id["OSM_W_200"].pedestrian_allowed is None
    assert by_id["OSM_W_200"].width_m is None


def test_osm_bbox_guardrail_and_network_failure_raises_unavailable(monkeypatch) -> None:
    with pytest.raises(ValueError, match="exceeds policy limit"):
        fetch_osm_bbox(28.90, 41.00, 28.95, 41.05)

    def _fail_get(*args, **kwargs):
        raise httpx.ConnectError("Network disabled in test")

    monkeypatch.setattr(httpx, "get", _fail_get)
    with pytest.raises(OSMProviderUnavailableError, match="Unable to fetch OSM data"):
        fetch_osm_bbox(28.9775, 41.0078, 28.9785, 41.0086)


def test_imported_sultanahmet_osm_dataset_preserves_unknowns_in_strict_core() -> None:
    osm_ds = load_imported_osm_dataset()
    assert osm_ds is not None
    assert osm_ds.dataset_id == "osm_sultanahmet_pedestrian_v1"
    assert osm_ds.is_synthetic is False
    assert osm_ds.license_id == "ODbL-1.0"
    assert len(osm_ds.segments) >= 10

    narrow = get_profile_by_id("narrow_robot_v1")
    assessments = evaluate_dataset_segments(osm_ds, narrow)
    # OSM tags without width/slope/step must remain UNKNOWN (never assumed passable)
    assert all(
        res.status in (AssessmentStatus.UNKNOWN, AssessmentStatus.BLOCKED)
        for res in assessments.values()
    )

    n0, n1 = osm_ds.segments[0].from_node, osm_ds.segments[0].to_node
    route_res = plan_route(osm_ds, n0, n1, narrow)
    assert route_res.status == RouteStatus.NO_PATH


def test_explicit_zero_and_direction_provenance():
    props = {"slope_pct": 0, "step_m": 0, "incline": "5%", "kerb_height_m": .05}
    data = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": props,
            "geometry": {"type": "LineString", "coordinates": [[0, 0], [.001, 0]]}}]}
    segment = import_geojson_pedestrian_network(data).segments[0]
    assert segment.slope_pct.value == segment.step_m.value == 0
    props["directed_verified"] = "false"
    with pytest.raises(ValueError, match="JSON boolean"):
        import_geojson_pedestrian_network(data)


def test_city_edges_keep_junctions_and_no_invented_connections():
    nodes = [dict(type="node", id=i, lon=i*.0001, lat=0, tags={"kerb":"lowered"} if i == 2 else {})
             for i in range(1, 5)]
    ways = [
        dict(type="way", id=10, nodes=[1,2,3], tags={"highway":"footway","oneway:foot":"-1"}),
        dict(type="way", id=11, nodes=[2,4], tags={"highway":"path","oneway":"yes"}),
        dict(type="way", id=12, nodes=[1,999,4], tags={"highway":"steps"})]
    ds = import_osm_json_elements(dict(elements=nodes+ways), split_edges=True)
    assert len(ds.segments) == 3
    first, second, branch = ds.segments
    assert first.directed and first.from_node == "OSM_N_3"
    assert first.to_node == second.from_node == branch.from_node
    assert "kerb=lowered" in first.notes and first.step_m is None
    assert branch.direction_uncertain and not branch.directed
    assert first.infrastructure_tags["highway"] == "footway"
