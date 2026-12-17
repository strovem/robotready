"""API and persistence integration tests for Milestone M8.

Tests:
- SQLite profile persistence (`save_profile`, `load_profile`, `list_profiles`)
- Isolated `create_app` custom profile creation (`POST /v1/profiles`), 409 duplicate
  conflict, persistence across app restarts, and integration with scoring, routing,
  what-if, Pareto alternatives, matrix, and export endpoints
- Live OSM micro-bbox import endpoint (`POST /v1/datasets/import-osm-bbox`) policy
  guardrails (>0.005 deg -> 422), mocked 200 + SQLite persistence, and 503/400 errors
- Vision license compliance (`GET /v1/vision/compliance`) and KVKK/GDPR privacy
  auditing (`POST /v1/vision/audit-privacy`)
- Rebuilt `web/dist` dashboard HTML and JS assets serving M8 interactive controls
"""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import robotready.core.custom_profiles as custom_profiles
from robotready.api.app import app, create_app
from robotready.models import (
    Evidence,
    EvidenceStatus,
    ProfileSourceType,
    RobotProfile,
    SourceType,
)
from robotready.providers.geo.osm_importer import OSMProviderUnavailableError
from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore
from robotready.providers.vision.base import (
    MAX_UPLOAD_BYTES,
    DetectedClassSummary,
    VisionAnalysisResult,
)
from robotready.providers.vision.mock_provider import MockVisionProvider
from robotready.providers.vision.privacy import PERSONAL_AND_VEHICLE_CUE_LABELS
from robotready.providers.vision.segformer_onnx import SegFormerONNXProvider


def _make_png_bytes(width: int = 64, height: int = 64) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(100, 120, 140)).save(buf, format="PNG")
    return buf.getvalue()


def _sample_osm_payload() -> dict[str, object]:
    return {
        "version": 0.6,
        "elements": [
            {"type": "node", "id": 1001, "lon": 29.0212, "lat": 40.9892},
            {"type": "node", "id": 1002, "lon": 29.0220, "lat": 40.9892},
            {"type": "node", "id": 1003, "lon": 29.0220, "lat": 40.9898},
            {
                "type": "way",
                "id": 5001,
                "nodes": [1001, 1002],
                "tags": {
                    "highway": "footway",
                    "name": "Moda Footpath",
                    "surface": "paving_stones",
                },
            },
            {
                "type": "way",
                "id": 5002,
                "nodes": [1002, 1003],
                "tags": {
                    "highway": "residential",
                    "name": "Unmapped Sidewalk Street",
                    "surface": "asphalt",
                },
            },
        ],
    }


def test_sqlite_store_profile_roundtrip_and_insertion_order(tmp_path: Path) -> None:
    db_path = tmp_path / "profiles_only.db"
    store1 = RobotReadySQLiteStore(db_path)

    p1 = RobotProfile(
        id="custom_alpha_v1",
        name="Alpha Hypothetical Courier",
        description=None,
        width_m=0.60,
        clearance_margin_m=0.10,
        max_abs_slope_pct=7.0,
        max_step_m=0.025,
        require_network=False,
        minimum_network_rating=None,
        minimum_surface_rating=40.0,
        incompatible_surfaces=["stairs", "sand"],
        source_type=ProfileSourceType.HYPOTHETICAL,
        provenance="Unit test hypothetical profile",
        profile_version="0.1.0-custom",
    )
    p2 = RobotProfile(
        id="custom_beta_v2",
        name="Beta Documented Cargo",
        description="Documented vendor spec",
        width_m=0.78,
        clearance_margin_m=0.14,
        max_abs_slope_pct=5.5,
        max_step_m=0.02,
        require_network=True,
        minimum_network_rating=65.0,
        minimum_surface_rating=55.0,
        incompatible_surfaces=["stairs", "gravel"],
        source_type=ProfileSourceType.DOCUMENTED,
        provenance="Vendor datasheet v2",
        profile_version="2.0.0",
    )

    store1.save_profile(p1)
    store1.save_profile(p2)

    assert store1.load_profile("custom_alpha_v1") == p1
    assert store1.load_profile("custom_beta_v2") == p2
    assert store1.load_profile("nonexistent_profile") is None
    assert [p.id for p in store1.list_profiles()] == [
        "custom_alpha_v1",
        "custom_beta_v2",
    ]

    # Upsert updates existing record without duplicating rows
    p1_updated = p1.model_copy(update={"name": "Alpha Courier Revised"})
    store1.save_profile(p1_updated)
    assert [p.id for p in store1.list_profiles()] == [
        "custom_alpha_v1",
        "custom_beta_v2",
    ]
    assert store1.load_profile("custom_alpha_v1") == p1_updated
    store1.close()

    # Reopen on disk and confirm round-trip JSON preservation
    store2 = RobotReadySQLiteStore(db_path)
    loaded = store2.list_profiles()
    assert loaded == [p1_updated, p2]
    assert loaded[0].minimum_network_rating is None
    assert loaded[0].description is None
    assert loaded[1].source_type == ProfileSourceType.DOCUMENTED
    store2.close()


def test_custom_profile_api_persistence_409_and_full_endpoint_integration(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "m8_profiles.db"
    store1 = RobotReadySQLiteStore(db_path)
    client1 = TestClient(create_app(store=store1))

    custom_payload = {
        "id": "campus_courier_m8",
        "name": "Campus Courier M8",
        "description": "Custom profile for M8 isolated integration test",
        "width_m": 0.65,
        "clearance_margin_m": 0.10,
        "max_abs_slope_pct": 6.0,
        "max_step_m": 0.025,
        "require_network": False,
        "minimum_network_rating": None,
        "minimum_surface_rating": 40.0,
        "incompatible_surfaces": ["stairs", "sand"],
        "source_type": "hypothetical",
        "provenance": "M8 API test hypothetical profile",
        "profile_version": "0.1.0-custom",
    }

    created = client1.post("/v1/profiles", json=custom_payload)
    assert created.status_code == 200
    created_data = created.json()
    assert created_data["id"] == "campus_courier_m8"
    assert created_data["source_type"] == "hypothetical"
    assert created_data["minimum_network_rating"] is None

    # Duplicate custom profile ID -> HTTP 409 Conflict
    duplicate = client1.post("/v1/profiles", json=custom_payload)
    assert duplicate.status_code == 409
    assert "campus_courier_m8" in duplicate.json()["detail"]

    # Reserved built-in profile ID rejected at request schema boundary -> HTTP 422
    reserved = client1.post(
        "/v1/profiles",
        json={**custom_payload, "id": "narrow_robot_v1"},
    )
    assert reserved.status_code == 422

    health1 = client1.get("/health")
    assert health1.status_code == 200
    assert health1.json()["profiles_available"] == [
        "narrow_robot_v1",
        "wider_robot_v1",
        "campus_courier_m8",
    ]
    store1.close()

    # Second create_app instance backed by the same SQLite DB must see the persisted profile
    store2 = RobotReadySQLiteStore(db_path)
    client2 = TestClient(create_app(store=store2))

    profiles_resp = client2.get("/v1/profiles")
    assert profiles_resp.status_code == 200
    assert [p["id"] for p in profiles_resp.json()["profiles"]] == [
        "narrow_robot_v1",
        "wider_robot_v1",
        "campus_courier_m8",
    ]

    # Segment scoring with custom profile
    segs = client2.get(
        "/v1/segments",
        params={"dataset_id": "synthetic_urban_grid_v0_1", "profile_id": "campus_courier_m8"},
    )
    assert segs.status_code == 200
    assert segs.json()["profile_id"] == "campus_courier_m8"

    # Routing with custom profile
    route = client2.post(
        "/v1/routes",
        json={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "campus_courier_m8",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "mode": "strict",
        },
    )
    assert route.status_code == 200
    assert route.json()["status"] == "found"
    assert route.json()["profile_id"] == "campus_courier_m8"

    # What-if & Pareto alternatives with custom profile
    whatif_seg = client2.get(
        "/v1/segments/S09/whatif",
        params={"dataset_id": "synthetic_urban_grid_v0_1", "profile_id": "campus_courier_m8"},
    )
    assert whatif_seg.status_code == 200
    assert whatif_seg.json()["profile_id"] == "campus_courier_m8"

    whatif_corridor = client2.post(
        "/v1/routes/whatif",
        json={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "campus_courier_m8",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
        },
    )
    assert whatif_corridor.status_code == 200
    assert whatif_corridor.json()["profile_id"] == "campus_courier_m8"

    alts = client2.post(
        "/v1/routes/alternatives",
        json={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "campus_courier_m8",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
        },
    )
    assert alts.status_code == 200
    assert alts.json()["status"] == "found"
    assert alts.json()["profile_id"] == "campus_courier_m8"

    # Matrix includes custom profile automatically when profile_ids is omitted
    matrix = client2.get(
        "/v1/matrix",
        params={"dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert matrix.status_code == 200
    matrix_data = matrix.json()
    assert matrix_data["profile_ids"] == [
        "narrow_robot_v1",
        "wider_robot_v1",
        "campus_courier_m8",
    ]
    assert len(matrix_data["summaries"]) == 3
    assert "campus_courier_m8" in matrix_data["segment_matrix"][0]["cells_by_profile"]

    # GeoJSON and Markdown audit report support custom profile (both explicit and default all-profiles)
    gj = client2.get(
        "/v1/export/geojson",
        params={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "campus_courier_m8",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
        },
    )
    assert gj.status_code == 200
    assert gj.json()["profile_id"] == "campus_courier_m8"

    report_all = client2.get(
        "/v1/export/report",
        params={"dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert report_all.status_code == 200
    assert "`campus_courier_m8`" in report_all.text

    report_single = client2.get(
        "/v1/export/report",
        params={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "campus_courier_m8",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
        },
    )
    assert report_single.status_code == 200
    assert "`campus_courier_m8`" in report_single.text
    assert "## 4. Modelled Route Summary" in report_single.text

    store2.close()

    # Critical isolation assertion: module-level app must remain untouched
    module_profiles = TestClient(app).get("/v1/profiles")
    assert module_profiles.status_code == 200
    assert {p["id"] for p in module_profiles.json()["profiles"]} == {
        "narrow_robot_v1",
        "wider_robot_v1",
    }


def test_osm_bbox_import_endpoint_validation_persistence_and_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _forbid_network(*args, **kwargs):
        raise AssertionError("Live httpx.get must not run during unit/API tests")

    monkeypatch.setattr(httpx, "get", _forbid_network)

    db_path = tmp_path / "m8_osm.db"
    store1 = RobotReadySQLiteStore(db_path)
    client1 = TestClient(create_app(store=store1))

    # Policy guardrail: span > 0.005 deg rejected with HTTP 422
    too_wide = client1.post(
        "/v1/datasets/import-osm-bbox",
        json={
            "dataset_id": "osm_moda_too_wide",
            "name": "Moda Too Wide",
            "min_lon": 29.0200,
            "min_lat": 40.9890,
            "max_lon": 29.0260,
            "max_lat": 40.9900,
        },
    )
    assert too_wide.status_code == 422

    too_tall = client1.post(
        "/v1/datasets/import-osm-bbox",
        json={
            "dataset_id": "osm_moda_too_tall",
            "name": "Moda Too Tall",
            "min_lon": 29.0200,
            "min_lat": 40.9800,
            "max_lon": 29.0210,
            "max_lat": 40.9860,
        },
    )
    assert too_tall.status_code == 422

    # Reserved built-in dataset ID rejected with HTTP 422
    reserved_ds = client1.post(
        "/v1/datasets/import-osm-bbox",
        json={
            "dataset_id": "osm_sultanahmet_pedestrian_v1",
            "name": "Reserved ID",
            "min_lon": 28.9775,
            "min_lat": 41.0078,
            "max_lon": 28.9785,
            "max_lat": 41.0086,
        },
    )
    assert reserved_ds.status_code == 422

    # Upstream OSM provider failure -> HTTP 503
    def _raise_unavailable(*args, **kwargs):
        raise OSMProviderUnavailableError("Mocked upstream OSM 503 timeout")

    monkeypatch.setattr(custom_profiles, "fetch_osm_bbox", _raise_unavailable)
    resp_503 = client1.post(
        "/v1/datasets/import-osm-bbox",
        json={
            "dataset_id": "osm_moda_unavailable",
            "name": "Moda Unavailable",
            "min_lon": 29.0210,
            "min_lat": 40.9890,
            "max_lon": 29.0225,
            "max_lat": 40.9900,
        },
    )
    assert resp_503.status_code == 503
    assert "503" in resp_503.json()["detail"]

    # Empty OSM ways payload -> HTTP 400
    monkeypatch.setattr(
        custom_profiles,
        "fetch_osm_bbox",
        lambda *args, **kwargs: {"version": 0.6, "elements": []},
    )
    resp_400 = client1.post(
        "/v1/datasets/import-osm-bbox",
        json={
            "dataset_id": "osm_moda_empty",
            "name": "Moda Empty",
            "min_lon": 29.0210,
            "min_lat": 40.9890,
            "max_lon": 29.0225,
            "max_lat": 40.9900,
        },
    )
    assert resp_400.status_code == 400

    # Valid mocked OSM bbox import -> HTTP 200 and persisted in SQLite
    monkeypatch.setattr(
        custom_profiles,
        "fetch_osm_bbox",
        lambda *args, **kwargs: _sample_osm_payload(),
    )
    resp_200 = client1.post(
        "/v1/datasets/import-osm-bbox",
        json={
            "dataset_id": "osm_moda_micro_m8",
            "name": "Moda Micro M8",
            "min_lon": 29.0210,
            "min_lat": 40.9890,
            "max_lon": 29.0225,
            "max_lat": 40.9900,
        },
    )
    assert resp_200.status_code == 200
    summary = resp_200.json()
    assert summary["dataset_id"] == "osm_moda_micro_m8"
    assert summary["dataset_mode"] == "imported"
    assert summary["is_synthetic"] is False
    assert summary["license_id"] == "ODbL-1.0"
    assert "OpenStreetMap" in summary["attribution"]
    assert summary["node_count"] == 3
    assert summary["segment_count"] == 2
    store1.close()

    # Persisted dataset survives second create_app instance and preserves null unknowns
    store2 = RobotReadySQLiteStore(db_path)
    client2 = TestClient(create_app(store=store2))
    datasets_resp = client2.get("/v1/datasets")
    assert datasets_resp.status_code == 200
    assert any(
        d["dataset_id"] == "osm_moda_micro_m8"
        for d in datasets_resp.json()["datasets"]
    )

    segs_resp = client2.get(
        "/v1/segments",
        params={"dataset_id": "osm_moda_micro_m8", "profile_id": "narrow_robot_v1"},
    )
    assert segs_resp.status_code == 200
    segs_data = segs_resp.json()
    assert segs_data["is_synthetic"] is False
    assert segs_data["license_id"] == "ODbL-1.0"
    by_id = {item["segment"]["id"]: item for item in segs_data["segments"]}
    assert by_id["OSM_W_5001"]["segment"]["pedestrian_allowed"] is True
    assert by_id["OSM_W_5002"]["segment"]["pedestrian_allowed"] is None
    assert by_id["OSM_W_5002"]["segment"]["width_m"] is None
    assert by_id["OSM_W_5002"]["assessment"]["status"] == "unknown"
    assert by_id["OSM_W_5002"]["assessment"]["score_0_100"] is None
    store2.close()

    # Module-level app must not contain the isolated test dataset
    module_ds = TestClient(app).get("/v1/datasets")
    assert all(
        d["dataset_id"] != "osm_moda_micro_m8"
        for d in module_ds.json()["datasets"]
    )


def test_vision_compliance_and_audit_privacy_endpoints(tmp_path: Path) -> None:
    unavailable_real = SegFormerONNXProvider(
        onnx_path=tmp_path / "missing.onnx",
        config_path=tmp_path / "missing.json",
    )
    store = RobotReadySQLiteStore(":memory:")
    client = TestClient(create_app(vision_provider=unavailable_real, store=store))

    comp_resp = client.get("/v1/vision/compliance")
    assert comp_resp.status_code == 200
    comp = comp_resp.json()

    real_comp = comp["real_provider_compliance"]
    assert real_comp["provider_name"] == "segformer_b0_ade20k_onnx"
    assert real_comp["is_mock"] is False
    assert real_comp["research_eval_allowed"] is True
    assert real_comp["commercial_deployment_allowed"] is False
    assert "mit/apache-2.0/bsd" in real_comp["action_required_for_commercial"].lower()

    mock_comp = comp["mock_provider_compliance"]
    assert mock_comp["provider_name"] == "mock_simulated"
    assert mock_comp["is_mock"] is True
    assert mock_comp["research_eval_allowed"] is False
    assert mock_comp["commercial_deployment_allowed"] is False

    policy = comp["privacy_policy"]
    assert policy["persists_raw_uploads"] is False
    assert policy["max_upload_bytes"] == MAX_UPLOAD_BYTES
    assert policy["external_cloud_upload"] is False
    assert set(policy["flagged_cue_classes"]) == PERSONAL_AND_VEHICLE_CUE_LABELS

    # Audit privacy on a mock VisionAnalysisResult (no personal/vehicle cues)
    mock_result = MockVisionProvider().analyze_image_bytes(_make_png_bytes())
    clean_audit = client.post(
        "/v1/vision/audit-privacy",
        json=mock_result.model_dump(mode="json"),
    )
    assert clean_audit.status_code == 200
    clean_data = clean_audit.json()
    assert clean_data["contains_personal_or_vehicle_cues"] is False
    assert clean_data["flagged_classes"] == []
    assert clean_data["flagged_pixel_fraction"] == 0.0
    assert clean_data["raw_persisted"] is False
    assert "kvkk" in clean_data["privacy_recommendation"].lower()

    # Audit privacy with personal & vehicle cues + raw_persisted=True
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    cued_result = VisionAnalysisResult(
        provider_name="segformer_b0_ade20k_onnx",
        is_mock=False,
        model_id="Xenova/segformer-b0-finetuned-ade-512-512",
        model_revision="d3e5499f",
        weight_license="NVIDIA-NonCommercial-Research",
        image_width=128,
        image_height=128,
        image_format="PNG",
        inference_time_ms=42.0,
        detected_classes=[
            DetectedClassSummary(label="sidewalk", pixel_fraction=0.50),
            DetectedClassSummary(label="person", pixel_fraction=0.18),
            DetectedClassSummary(label="car", pixel_fraction=0.12),
        ],
        pedestrian_surface_cues=["sidewalk (50.0% pixels)"],
        potential_obstacle_cues=["person (18.0% pixels)", "car (12.0% pixels)"],
        uncertainty_note="Uncalibrated semantic cues only.",
        derived_evidence=[
            Evidence(
                id="EV_VISION_AUDIT_1",
                source_type=SourceType.USER_IMAGE,
                source_reference="upload://street.png",
                license_id="user-provided",
                observed_at=now,
                ingested_at=now,
                method="onnx_semantic_segmentation:test",
                confidence=0.80,
                confidence_basis="Mean softmax probability",
                status=EvidenceStatus.ESTIMATED,
            )
        ],
        raw_persisted=True,
    )
    cued_audit = client.post(
        "/v1/vision/audit-privacy",
        json=cued_result.model_dump(mode="json"),
    )
    assert cued_audit.status_code == 200
    cued_data = cued_audit.json()
    assert cued_data["contains_personal_or_vehicle_cues"] is True
    assert cued_data["flagged_classes"] == ["person", "car"]
    assert cued_data["flagged_pixel_fraction"] == pytest.approx(0.30)
    assert cued_data["raw_persisted"] is True
    assert "anonymization" in cued_data["privacy_recommendation"].lower()

    # Invalid extra field rejected with HTTP 422
    bad_payload = mock_result.model_dump(mode="json")
    bad_payload["unexpected_extra"] = True
    assert client.post("/v1/vision/audit-privacy", json=bad_payload).status_code == 422
    store.close()


def test_dashboard_serves_rebuilt_m8_dom_ids_and_assets() -> None:
    client = TestClient(app)

    root = client.get("/")
    assert root.status_code == 200
    assert "text/html" in root.headers["content-type"]
    html = root.text
    for required_fragment in (
        "RobotReady",
        "null kalır",
        'id="alt-routes-btn"',
        'id="alt-routes-box"',
        'id="whatif-route-btn"',
        'id="whatif-result-box"',
        'id="matrix-box"',
        'id="custom-profile-form"',
        'id="audit-log-box"',
        'id="export-geojson-link"',
        'id="export-report-link"',
    ):
        assert required_fragment in html

    css_resp = client.get("/styles.css")
    assert css_resp.status_code == 200

    main_js = client.get("/assets/main.js")
    assert main_js.status_code == 200
    for fn_name in (
        "postRouteAlternatives",
        "postRouteWhatIf",
        "fetchReadinessMatrix",
        "postCustomProfile",
        "fetchVisionCompliance",
    ):
        assert fn_name in main_js.text

    api_js = client.get("/assets/api.js")
    assert api_js.status_code == 200
    assert "/v1/vision/compliance" in api_js.text
