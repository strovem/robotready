"""Unit tests for custom robot profile creation and policy-compliant OSM bbox import."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

import robotready.core.custom_profiles as custom_profiles
import robotready.providers.geo.osm_importer as osm_importer
from robotready.core.custom_profiles import (
    RESERVED_DATASET_IDS,
    RESERVED_DEFAULT_PROFILE_IDS,
    CustomProfileCreateRequest,
    OSMBboxImportRequest,
    OSMProviderUnavailableError,
    import_osm_bbox_to_dataset,
)
from robotready.core.profiles import get_profile_by_id
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.models import AssessmentStatus, DatasetMode, ProfileSourceType, RouteStatus, SourceType


def test_custom_profile_create_request_extended_fields_and_to_robot_profile() -> None:
    req = CustomProfileCreateRequest(
        id="  campus_courier_v2 ",
        name="  Campus Courier V2  ",
        description="  Extended chassis scenario  ",
        width_m=0.60,
        length_m=0.95,
        turning_radius_m=0.70,
        ground_clearance_m=0.05,
        battery_wh=240.0,
        payload_category="small_parcel",
        clearance_margin_m=0.12,
        max_abs_slope_pct=7.5,
        max_step_m=0.03,
        require_network=True,
        minimum_network_rating=65.0,
        require_surface_rating=True,
        minimum_surface_rating=55.0,
        incompatible_surfaces=[" Gravel ", "COBBLESTONE"],
        provenance="  Custom spec v2  ",
    )
    profile = req.to_robot_profile()
    assert profile.id == "campus_courier_v2"
    assert profile.name == "Campus Courier V2"
    assert profile.description == "Extended chassis scenario"
    assert profile.length_m == 0.95
    assert profile.turning_radius_m == 0.70
    assert profile.ground_clearance_m == 0.05
    assert profile.battery_wh == 240.0
    assert profile.payload_category == "small_parcel"
    assert profile.require_surface_rating is True
    assert profile.minimum_surface_rating == 55.0
    assert profile.incompatible_surfaces == ["gravel", "cobblestone"]
    assert profile.source_type == ProfileSourceType.HYPOTHETICAL
    assert profile.required_clear_width_m == pytest.approx(0.84)


def test_custom_profile_rejects_reserved_ids_and_invalid_constraints() -> None:
    for reserved_id in RESERVED_DEFAULT_PROFILE_IDS:
        with pytest.raises(ValidationError, match="reserved"):
            CustomProfileCreateRequest(
                id=reserved_id,
                name="Duplicate",
                width_m=0.5,
                clearance_margin_m=0.1,
                max_abs_slope_pct=6.0,
                max_step_m=0.02,
            )

    with pytest.raises(ValidationError, match="empty"):
        CustomProfileCreateRequest(
            id="   ",
            name="Blank ID",
            width_m=0.5,
            clearance_margin_m=0.1,
            max_abs_slope_pct=6.0,
            max_step_m=0.02,
        )

    with pytest.raises(ValidationError, match="minimum_network_rating"):
        CustomProfileCreateRequest(
            id="no_net_rating",
            name="Missing rating",
            width_m=0.5,
            clearance_margin_m=0.1,
            max_abs_slope_pct=6.0,
            max_step_m=0.02,
            require_network=True,
        )


def test_osm_bbox_import_request_validation_and_guardrails() -> None:
    valid = OSMBboxImportRequest(
        dataset_id=" osm_moda_micro ",
        name=" Moda Micro ",
        min_lon=29.021,
        min_lat=40.985,
        max_lon=29.024,
        max_lat=40.988,
    )
    assert valid.dataset_id == "osm_moda_micro"
    assert valid.split_edges is True

    for reserved_ds in RESERVED_DATASET_IDS:
        with pytest.raises(ValidationError, match="reserved"):
            OSMBboxImportRequest(
                dataset_id=reserved_ds,
                name="Reserved",
                min_lon=29.021,
                min_lat=40.985,
                max_lon=29.022,
                max_lat=40.986,
            )

    with pytest.raises(ValidationError, match="policy limit"):
        OSMBboxImportRequest(
            dataset_id="too_big",
            name="Too Big",
            min_lon=29.00,
            min_lat=40.98,
            max_lon=29.02,
            max_lat=40.99,
        )


def test_import_osm_bbox_sidewalk_candidate_never_fabricates_carriageway_width(monkeypatch) -> None:
    sample_payload = {
        "version": 0.6,
        "elements": [
            {"type": "node", "id": 10, "lon": 29.0210, "lat": 40.9850},
            {"type": "node", "id": 11, "lon": 29.0215, "lat": 40.9850},
            {"type": "node", "id": 12, "lon": 29.0220, "lat": 40.9855},
            {
                "type": "way",
                "id": 500,
                "nodes": [10, 11, 12],
                "tags": {
                    "highway": "residential",
                    "sidewalk": "both",
                    "width": "7.0",
                    "surface": "asphalt",
                },
            },
            {
                "type": "way",
                "id": 501,
                "nodes": [11, 12],
                "tags": {
                    "highway": "footway",
                    "width": "1.6",
                },
            },
        ],
    }

    monkeypatch.setattr(custom_profiles, "fetch_osm_bbox", lambda *a, **kw: sample_payload)
    req = OSMBboxImportRequest(
        dataset_id="osm_moda_micro_v1",
        name="Moda Sidewalk Candidate Test",
        min_lon=29.0205,
        min_lat=40.9845,
        max_lon=29.0225,
        max_lat=40.9860,
    )
    ds = import_osm_bbox_to_dataset(req)
    assert ds.dataset_mode == DatasetMode.IMPORTED
    assert ds.is_synthetic is False
    assert ds.license_id == "ODbL-1.0"
    # split_edges=True produces 2 segments for way 500 and 1 segment for way 501
    assert len(ds.segments) == 3

    seg_by_id = {s.id: s for s in ds.segments}
    road_seg = seg_by_id["OSM_W_500_0"]
    assert road_seg.pedestrian_allowed is None
    assert road_seg.width_m is None  # Road width=7.0 MUST NOT become sidewalk width!
    assert road_seg.infrastructure_tags["sidewalk"] == "both"
    assert "sidewalk tag" in (road_seg.notes or "")

    footway_seg = seg_by_id["OSM_W_501_0"]
    assert footway_seg.pedestrian_allowed is True
    assert footway_seg.width_m is not None
    assert footway_seg.width_m.value == pytest.approx(1.6)

    profile = get_profile_by_id("narrow_robot_v1")
    scores = evaluate_dataset_segments(ds, profile)
    assert scores["OSM_W_500_0"].status == AssessmentStatus.UNKNOWN
    route = plan_route(ds, "OSM_N_10", "OSM_N_12", profile)
    assert route.status == RouteStatus.NO_PATH


def test_import_osm_bbox_propagates_osm_unavailable_error(monkeypatch) -> None:
    def _raise_unavailable(*args, **kwargs):
        raise OSMProviderUnavailableError("upstream timeout")

    monkeypatch.setattr(osm_importer, "fetch_osm_bbox", _raise_unavailable)
    req = OSMBboxImportRequest(
        dataset_id="osm_fail_test",
        name="Fail Test",
        min_lon=29.0205,
        min_lat=40.9845,
        max_lon=29.0225,
        max_lat=40.9860,
    )
    with pytest.raises(OSMProviderUnavailableError, match="upstream timeout"):
        import_osm_bbox_to_dataset(req)
