"""Unit tests for custom robot profiles and live OSM micro-bbox validation."""

from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError

import robotready.core.custom_profiles as custom_profiles
import robotready.providers.geo.osm_importer as osm_importer
from robotready.core.custom_profiles import (
    RESERVED_DATASET_IDS,
    RESERVED_DEFAULT_PROFILE_IDS,
    CustomProfileCreateRequest,
    OSMBboxImportRequest,
    import_osm_bbox_to_dataset,
)
from robotready.core.route import plan_route
from robotready.models import (
    DatasetMode,
    ProfileSourceType,
    RobotProfile,
    RouteStatus,
    SourceType,
)
from robotready.providers.geo.osm_importer import (
    MAX_BBOX_SPAN_DEG,
    OSMProviderUnavailableError,
)
from robotready.providers.geo.synthetic import load_synthetic_dataset


def test_custom_profile_create_request_defaults_stripping_and_to_robot_profile() -> None:
    req = CustomProfileCreateRequest(
        id="  campus_rover_v1  ",
        name="  Campus Courier Rover  ",
        width_m=0.62,
        clearance_margin_m=0.12,
        max_abs_slope_pct=6.5,
        max_step_m=0.025,
    )

    assert req.id == "campus_rover_v1"
    assert req.name == "Campus Courier Rover"
    assert req.description is None
    assert req.require_network is False
    assert req.minimum_network_rating is None
    assert req.minimum_surface_rating == 40.0
    assert req.incompatible_surfaces == []
    assert req.source_type == ProfileSourceType.HYPOTHETICAL
    assert "hypothetical" in req.provenance.lower()
    assert req.profile_version == "0.1.0-custom"

    profile = req.to_robot_profile()
    assert isinstance(profile, RobotProfile)
    assert profile.id == "campus_rover_v1"
    assert profile.name == "Campus Courier Rover"
    assert profile.required_clear_width_m == 0.86
    assert profile.source_type == ProfileSourceType.HYPOTHETICAL
    assert profile.profile_version == "0.1.0-custom"

    req_with_network = CustomProfileCreateRequest(
        id="documented_cargo_v2",
        name="Documented Cargo Unit",
        description="  Vendor datasheet profile  ",
        width_m=0.75,
        clearance_margin_m=0.15,
        max_abs_slope_pct=5.0,
        max_step_m=0.02,
        require_network=True,
        minimum_network_rating=55.0,
        minimum_surface_rating=60.0,
        incompatible_surfaces=["  Stairs ", "GRAVEL"],
        source_type=ProfileSourceType.DOCUMENTED,
        provenance="  Manufacturer datasheet rev 2  ",
        profile_version=" 2.0.0 ",
    )
    doc_profile = req_with_network.to_robot_profile()
    assert doc_profile.description == "Vendor datasheet profile"
    assert doc_profile.require_network is True
    assert doc_profile.minimum_network_rating == 55.0
    assert doc_profile.minimum_surface_rating == 60.0
    assert doc_profile.incompatible_surfaces == ["stairs", "gravel"]
    assert doc_profile.source_type == ProfileSourceType.DOCUMENTED
    assert doc_profile.provenance == "Manufacturer datasheet rev 2"
    assert doc_profile.profile_version == "2.0.0"

    # Blank optional description normalizes to None cleanly
    blank_desc = CustomProfileCreateRequest(
        id="blank_desc_bot",
        name="Blank Desc Bot",
        description="   ",
        width_m=0.50,
        clearance_margin_m=0.10,
        max_abs_slope_pct=7.0,
        max_step_m=0.03,
    )
    assert blank_desc.description is None
    assert blank_desc.to_robot_profile().description is None


def test_custom_profile_rejects_reserved_ids_blank_strings_and_invalid_constraints() -> None:
    assert RESERVED_DEFAULT_PROFILE_IDS == frozenset(
        {"narrow_robot_v1", "wider_robot_v1"}
    )

    base_kwargs = {
        "id": "custom_bot_1",
        "name": "Custom Bot",
        "width_m": 0.60,
        "clearance_margin_m": 0.10,
        "max_abs_slope_pct": 6.0,
        "max_step_m": 0.02,
    }

    for reserved_id in ("narrow_robot_v1", "wider_robot_v1", "  narrow_robot_v1  "):
        with pytest.raises(ValidationError, match="reserved"):
            CustomProfileCreateRequest(**{**base_kwargs, "id": reserved_id})

    for field_name in ("id", "name", "provenance", "profile_version"):
        with pytest.raises(ValidationError):
            CustomProfileCreateRequest(**{**base_kwargs, field_name: "   "})
        with pytest.raises(ValidationError):
            CustomProfileCreateRequest(**{**base_kwargs, field_name: ""})

    with pytest.raises(ValidationError):
        CustomProfileCreateRequest(
            **{**base_kwargs, "incompatible_surfaces": ["stairs", "   "]}
        )

    with pytest.raises(ValidationError):
        CustomProfileCreateRequest(**{**base_kwargs, "unexpected_field": 123})

    with pytest.raises(ValidationError, match="minimum_network_rating"):
        CustomProfileCreateRequest(
            **{**base_kwargs, "require_network": True, "minimum_network_rating": None}
        )

    for invalid_patch in (
        {"width_m": 0.0},
        {"width_m": -0.5},
        {"width_m": float("nan")},
        {"clearance_margin_m": -0.01},
        {"max_abs_slope_pct": -1.0},
        {"max_step_m": float("inf")},
        {"minimum_network_rating": -1.0, "require_network": True},
        {"minimum_network_rating": 101.0, "require_network": True},
        {"minimum_surface_rating": 105.0},
    ):
        with pytest.raises(ValidationError):
            CustomProfileCreateRequest(**{**base_kwargs, **invalid_patch})


def test_osm_bbox_import_request_validation_and_policy_guardrails() -> None:
    assert RESERVED_DATASET_IDS == frozenset(
        {
            "synthetic_urban_grid_v0_1",
            "geojson_sample_micro_v1",
            "osm_sultanahmet_pedestrian_v1",
        }
    )

    valid = OSMBboxImportRequest(
        dataset_id="  osm_custom_kadikoy_v1 ",
        name="  Kadikoy Micro-Area  ",
        min_lon=29.0210,
        min_lat=40.9890,
        max_lon=29.0230,
        max_lat=40.9910,
    )
    assert valid.dataset_id == "osm_custom_kadikoy_v1"
    assert valid.name == "Kadikoy Micro-Area"

    # Exact policy limit boundary (0.005 deg) is permitted
    boundary = OSMBboxImportRequest(
        dataset_id="osm_exact_limit",
        name="Exact 0.005 Limit",
        min_lon=0.0,
        min_lat=0.0,
        max_lon=MAX_BBOX_SPAN_DEG,
        max_lat=MAX_BBOX_SPAN_DEG,
    )
    assert boundary.max_lon - boundary.min_lon == MAX_BBOX_SPAN_DEG

    for reserved_ds in (
        "synthetic_urban_grid_v0_1",
        "geojson_sample_micro_v1",
        "osm_sultanahmet_pedestrian_v1",
        " osm_sultanahmet_pedestrian_v1 ",
    ):
        with pytest.raises(ValidationError, match="reserved"):
            OSMBboxImportRequest(
                dataset_id=reserved_ds,
                name="Duplicate Builtin",
                min_lon=28.9775,
                min_lat=41.0078,
                max_lon=28.9785,
                max_lat=41.0086,
            )

    for blank_val in ("", "   "):
        with pytest.raises(ValidationError):
            OSMBboxImportRequest(
                dataset_id=blank_val,
                name="Valid Name",
                min_lon=28.9775,
                min_lat=41.0078,
                max_lon=28.9785,
                max_lat=41.0086,
            )
        with pytest.raises(ValidationError):
            OSMBboxImportRequest(
                dataset_id="valid_ds",
                name=blank_val,
                min_lon=28.9775,
                min_lat=41.0078,
                max_lon=28.9785,
                max_lat=41.0086,
            )

    with pytest.raises(ValidationError):
        OSMBboxImportRequest(
            dataset_id="valid_ds",
            name="Extra Field",
            min_lon=28.9775,
            min_lat=41.0078,
            max_lon=28.9785,
            max_lat=41.0086,
            extra_param=True,
        )

    # Span > 0.005 degrees rejected on lon or lat
    with pytest.raises(ValidationError, match="policy limit"):
        OSMBboxImportRequest(
            dataset_id="osm_too_wide",
            name="Too Wide Lon",
            min_lon=28.9700,
            min_lat=41.0078,
            max_lon=28.9760,
            max_lat=41.0086,
        )

    with pytest.raises(ValidationError, match="policy limit"):
        OSMBboxImportRequest(
            dataset_id="osm_too_tall",
            name="Too Tall Lat",
            min_lon=28.9775,
            min_lat=41.0000,
            max_lon=28.9785,
            max_lat=41.0060,
        )

    # Inverted or equal min/max rejected
    for coords in (
        (28.9785, 41.0078, 28.9785, 41.0086),
        (28.9790, 41.0078, 28.9785, 41.0086),
        (28.9775, 41.0086, 28.9785, 41.0086),
        (28.9775, 41.0090, 28.9785, 41.0086),
    ):
        with pytest.raises(ValidationError, match="min_lon must be < max_lon"):
            OSMBboxImportRequest(
                dataset_id="osm_bad_order",
                name="Bad Order",
                min_lon=coords[0],
                min_lat=coords[1],
                max_lon=coords[2],
                max_lat=coords[3],
            )

    # Out-of-bounds WGS84 and non-finite coordinates rejected
    for coords in (
        (-181.0, 41.0, -180.999, 41.001),
        (180.0, 41.0, 180.001, 41.001),
        (28.977, -91.0, 28.978, -90.999),
        (28.977, 90.0, 28.978, 90.001),
        (float("nan"), 41.0, 28.978, 41.001),
        (28.977, 41.0, float("inf"), 41.001),
    ):
        with pytest.raises(ValidationError):
            OSMBboxImportRequest(
                dataset_id="osm_bad_wgs84",
                name="Bad WGS84",
                min_lon=coords[0],
                min_lat=coords[1],
                max_lon=coords[2],
                max_lat=coords[3],
            )


def _sample_osm_payload() -> dict[str, object]:
    return {
        "version": 0.6,
        "elements": [
            {"type": "node", "id": 10, "lon": 28.9776, "lat": 41.0079},
            {"type": "node", "id": 11, "lon": 28.9781, "lat": 41.0079},
            {"type": "node", "id": 12, "lon": 28.9781, "lat": 41.0083},
            {
                "type": "way",
                "id": 101,
                "nodes": [10, 11],
                "tags": {
                    "highway": "footway",
                    "name": "Pedestrian Lane",
                    "surface": "paving_stones",
                },
            },
            {
                "type": "way",
                "id": 202,
                "nodes": [11, 12],
                "tags": {
                    "highway": "residential",
                    "name": "Centreline Road Without Sidewalk Tag",
                    "surface": "asphalt",
                },
            },
        ],
    }


def test_import_osm_bbox_to_dataset_mocked_preserves_odbl_and_null_unknowns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _forbid_network(*args, **kwargs):
        raise AssertionError("Live httpx.get must never be called in unit tests")

    monkeypatch.setattr(httpx, "get", _forbid_network)

    captured_calls: list[dict[str, object]] = []

    def _fake_fetch_osm_bbox(
        min_lon: float,
        min_lat: float,
        max_lon: float,
        max_lat: float,
        *,
        timeout_s: float = 10.0,
        base_url: str = "https://api.openstreetmap.org/api/0.6/map.json",
    ) -> dict[str, object]:
        captured_calls.append(
            {
                "min_lon": min_lon,
                "min_lat": min_lat,
                "max_lon": max_lon,
                "max_lat": max_lat,
                "timeout_s": timeout_s,
                "base_url": base_url,
            }
        )
        return _sample_osm_payload()

    monkeypatch.setattr(custom_profiles, "fetch_osm_bbox", _fake_fetch_osm_bbox)

    req = OSMBboxImportRequest(
        dataset_id="osm_custom_sultanahmet_sub_v1",
        name="Sultanahmet Sub-Bbox Test",
        min_lon=28.9775,
        min_lat=41.0078,
        max_lon=28.9785,
        max_lat=41.0086,
    )
    dataset = import_osm_bbox_to_dataset(
        req,
        timeout_s=5.0,
        base_url="https://osm.test.local/api/0.6/map.json",
    )

    assert len(captured_calls) == 1
    assert captured_calls[0] == {
        "min_lon": 28.9775,
        "min_lat": 41.0078,
        "max_lon": 28.9785,
        "max_lat": 41.0086,
        "timeout_s": 5.0,
        "base_url": "https://osm.test.local/api/0.6/map.json",
    }

    assert dataset.dataset_id == "osm_custom_sultanahmet_sub_v1"
    assert dataset.name == "Sultanahmet Sub-Bbox Test"
    assert dataset.dataset_mode == DatasetMode.IMPORTED
    assert dataset.is_synthetic is False
    assert dataset.license_id == "ODbL-1.0"
    assert "OpenStreetMap" in dataset.attribution
    assert len(dataset.evidence) == 2
    assert all(ev.license_id == "ODbL-1.0" for ev in dataset.evidence)
    assert all(ev.source_type == SourceType.OSM for ev in dataset.evidence)
    expected_ref = (
        "https://osm.test.local/api/0.6/map.json?bbox=28.9775,41.0078,28.9785,41.0086"
    )
    assert all(ev.source_reference == expected_ref for ev in dataset.evidence)

    by_id = {seg.id: seg for seg in dataset.segments}
    assert by_id["OSM_W_101"].pedestrian_allowed is True
    assert by_id["OSM_W_101"].width_m is None
    assert by_id["OSM_W_101"].slope_pct is None
    assert by_id["OSM_W_101"].step_m is None

    # Road centreline without sidewalk/foot tag MUST remain pedestrian_allowed=None
    road = by_id["OSM_W_202"]
    assert road.pedestrian_allowed is None
    assert road.width_m is None
    assert road.slope_pct is None
    assert road.step_m is None
    assert road.surface_rating_0_100 is None
    assert road.obstacle_rating_0_100 is None
    assert road.crossing_rating_0_100 is None
    assert road.network_rating_0_100 is None
    assert road.source_type == SourceType.OSM


def test_import_osm_bbox_supports_osm_importer_monkeypatch_and_error_propagation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    req = OSMBboxImportRequest(
        dataset_id="osm_custom_error_test",
        name="Error Propagation Test",
        min_lon=28.9775,
        min_lat=41.0078,
        max_lon=28.9785,
        max_lat=41.0086,
    )

    # 1. Network failure in httpx.get propagates as OSMProviderUnavailableError
    def _fail_httpx(*args, **kwargs):
        raise httpx.ConnectError("Network disabled in unit test")

    monkeypatch.setattr(httpx, "get", _fail_httpx)
    with pytest.raises(OSMProviderUnavailableError, match="Unable to fetch OSM data"):
        import_osm_bbox_to_dataset(req)

    # 2. Monkeypatching osm_importer.fetch_osm_bbox directly also works
    monkeypatch.setattr(
        osm_importer,
        "fetch_osm_bbox",
        lambda *args, **kwargs: _sample_osm_payload(),
    )
    ds = import_osm_bbox_to_dataset(req)
    assert ds.license_id == "ODbL-1.0"
    assert ds.is_synthetic is False

    # 3. Direct OSMProviderUnavailableError from fetch_osm_bbox propagates cleanly
    def _raise_unavailable(*args, **kwargs):
        raise OSMProviderUnavailableError("Upstream OSM 503")

    monkeypatch.setattr(custom_profiles, "fetch_osm_bbox", _raise_unavailable)
    with pytest.raises(OSMProviderUnavailableError, match="Upstream OSM 503"):
        import_osm_bbox_to_dataset(req)

    # 4. Empty OSM payload raises ValueError
    monkeypatch.setattr(
        custom_profiles,
        "fetch_osm_bbox",
        lambda *args, **kwargs: {"version": 0.6, "elements": []},
    )
    with pytest.raises(ValueError, match="zero valid"):
        import_osm_bbox_to_dataset(req)


def test_custom_profile_integrates_with_deterministic_routing_core() -> None:
    dataset = load_synthetic_dataset()
    strict_custom = CustomProfileCreateRequest(
        id="ultra_wide_custom_v1",
        name="Ultra Wide Custom Profile",
        width_m=2.2,
        clearance_margin_m=0.2,
        max_abs_slope_pct=5.0,
        max_step_m=0.02,
        require_network=True,
        minimum_network_rating=50.0,
    ).to_robot_profile()

    # Required clear width 2.6 m blocks normal segments that narrow_robot_v1 traverses
    route = plan_route(dataset, "N_HUB", "N_DEST_A", strict_custom)
    assert route.profile_id == "ultra_wide_custom_v1"
    assert route.status == RouteStatus.NO_PATH
