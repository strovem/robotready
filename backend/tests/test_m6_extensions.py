"""Tests for M6 post-MVP engineering core: calibration, terrain/network adapters, SQLite store."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from robotready.api.app import create_app
from robotready.core.calibration import (
    GroundTruthSegmentRecord,
    analyze_weight_sensitivity,
    evaluate_calibration,
)
from robotready.core.profiles import get_profile_by_id
from robotready.models import (
    Evidence,
    EvidenceStatus,
    GeoJSONLineString,
    Segment,
    SourceType,
)
from robotready.providers.geo.synthetic import load_synthetic_dataset
from robotready.providers.network import (
    ConnectivityObservation,
    apply_connectivity_observation,
)
from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore
from robotready.providers.terrain import TerrainObservation, apply_terrain_observation

UTC_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)


def _manual_segment(segment_id: str = "MAN_1", length_m: float = 25.0) -> Segment:
    return Segment(
        id=segment_id,
        name="Surveyed Corridor",
        from_node="N1",
        to_node="N2",
        geometry=GeoJSONLineString(coordinates=[(28.977, 41.008), (28.9773, 41.008)]),
        length_m=length_m,
        directed=False,
        pedestrian_allowed=True,
        hard_blocked_obstruction=False,
        surface_type="paving_stones",
        evidence_refs=["EV_BASE"],
        source_type=SourceType.MANUAL,
    )


def _field_evidence(ev_id: str = "EV_FIELD", source_type: SourceType = SourceType.MANUAL) -> Evidence:
    return Evidence(
        id=ev_id,
        source_type=source_type,
        source_reference="field://survey-2026-12",
        license_id="CC0-1.0",
        observed_at=UTC_NOW,
        ingested_at=UTC_NOW,
        method="calibrated_field_instrument",
        confidence=0.95,
        confidence_basis="Calibrated laser inclinometer and tape survey",
        status=EvidenceStatus.OBSERVED,
    )


def test_calibration_metrics_and_weight_sensitivity() -> None:
    ds = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")

    records = [
        GroundTruthSegmentRecord(
            segment_id="S01",
            profile_id="narrow_robot_v1",
            observed_passable=True,
            measured_width_m=2.15,
            measured_slope_pct=1.9,
            measured_step_m=0.0,
            evidence_id="EV_BENCH_1",
            is_synthetic_benchmark=True,
        ),
        GroundTruthSegmentRecord(
            segment_id="S09",
            profile_id="narrow_robot_v1",
            observed_passable=False,
            measured_width_m=1.20,
            measured_slope_pct=11.0,
            measured_step_m=0.12,
            evidence_id="EV_BENCH_2",
            is_synthetic_benchmark=True,
        ),
        GroundTruthSegmentRecord(
            segment_id="S02",
            profile_id="narrow_robot_v1",
            observed_passable=False,  # Deliberate disagreement to verify false_compatible tracking
            evidence_id="EV_BENCH_3",
            is_synthetic_benchmark=True,
        ),
    ]

    metrics = evaluate_calibration(ds, narrow, records)
    assert metrics.sample_count == 3
    assert metrics.is_synthetic_benchmark is True
    assert metrics.false_compatible_count == 1
    assert metrics.status_agreement_rate == round(2 / 3, 4)
    assert metrics.width_mae_m is not None and metrics.width_mae_m < 0.1
    assert "Synthetic benchmark" in metrics.disclaimer

    # Hard check invariance under +/-20% soft weight perturbations
    by_id = {s.id: s for s in ds.segments}
    sens_s01 = analyze_weight_sensitivity(by_id["S01"], narrow, 0.20)
    assert sens_s01["hard_status_invariant"] is True
    assert sens_s01["baseline_status"] == "compatible"
    assert sens_s01["max_abs_delta"] >= 0.0

    sens_s09 = analyze_weight_sensitivity(by_id["S09"], narrow, 0.20)
    assert sens_s09["hard_status_invariant"] is True
    assert sens_s09["baseline_status"] == "blocked"


def test_terrain_adapter_enforces_scale_and_provenance_rules() -> None:
    short_seg = _manual_segment(length_m=20.0)
    long_seg = _manual_segment(length_m=45.0)
    ev = _field_evidence("EV_TERRAIN")

    # Regional raster DEM cannot establish curb step or short-segment / coarse slope
    with pytest.raises(ValueError, match="curb height"):
        apply_terrain_observation(
            long_seg,
            TerrainObservation(
                segment_id="MAN_1",
                step_m=0.02,
                source_method="regional_raster_dem",
                spatial_resolution_m=0.5,
                evidence=ev,
            ),
        )

    with pytest.raises(ValueError, match="resolution"):
        apply_terrain_observation(
            long_seg,
            TerrainObservation(
                segment_id="MAN_1",
                slope_pct=3.5,
                source_method="regional_raster_dem",
                spatial_resolution_m=10.0,
                evidence=ev,
            ),
        )

    with pytest.raises(ValueError, match="short-segment"):
        apply_terrain_observation(
            short_seg,
            TerrainObservation(
                segment_id="MAN_1",
                slope_pct=3.5,
                source_method="regional_raster_dem",
                spatial_resolution_m=1.0,
                evidence=ev,
            ),
        )

    # Calibrated terrestrial LiDAR works on short segments and sets step + slope
    updated = apply_terrain_observation(
        short_seg,
        TerrainObservation(
            segment_id="MAN_1",
            slope_pct=3.2,
            step_m=0.015,
            uncertainty_interval_slope=(2.9, 3.5),
            uncertainty_interval_step=(0.012, 0.018),
            source_method="terrestrial_lidar",
            spatial_resolution_m=0.02,
            evidence=ev,
        ),
    )
    assert updated.slope_pct is not None and updated.slope_pct.value == 3.2
    assert updated.step_m is not None and updated.step_m.value == 0.015
    assert "EV_TERRAIN" in updated.evidence_refs

    # Prevent mixing non-synthetic evidence onto synthetic segment
    syn_seg = load_synthetic_dataset().segments[0]
    with pytest.raises(ValueError, match="non-synthetic"):
        apply_terrain_observation(
            syn_seg,
            TerrainObservation(
                segment_id=syn_seg.id,
                slope_pct=2.0,
                source_method="calibrated_inclinometer",
                spatial_resolution_m=0.1,
                evidence=ev,
            ),
        )


def test_connectivity_adapter_attaches_provenance_and_blocks_mixing() -> None:
    seg = _manual_segment()
    ev = _field_evidence("EV_RF")
    updated = apply_connectivity_observation(
        seg,
        ConnectivityObservation(
            segment_id="MAN_1",
            network_rating_0_100=78.0,
            uncertainty_interval=(72.0, 84.0),
            measurement_method="calibrated_rf_survey",
            evidence=ev,
        ),
    )
    assert updated.network_rating_0_100 is not None
    assert updated.network_rating_0_100.value == 78.0
    assert updated.network_rating_0_100.status == EvidenceStatus.OBSERVED
    assert "EV_RF" in updated.evidence_refs

    syn_seg = load_synthetic_dataset().segments[0]
    with pytest.raises(ValueError, match="non-synthetic"):
        apply_connectivity_observation(
            syn_seg,
            ConnectivityObservation(
                segment_id=syn_seg.id,
                network_rating_0_100=80.0,
                measurement_method="calibrated_rf_survey",
                evidence=ev,
            ),
        )


def test_sqlite_store_and_api_audit_and_geojson_import(tmp_path: Path) -> None:
    db_file = tmp_path / "robotready_m6.db"
    store = RobotReadySQLiteStore(db_file)
    ds = load_synthetic_dataset()
    store.save_dataset(ds)

    restored = store.load_dataset(ds.dataset_id)
    assert restored == ds
    restored_s10 = next(s for s in restored.segments if s.id == "S10")
    assert restored_s10.width_m is not None and restored_s10.width_m.value is None

    app = create_app(store=store)
    client = TestClient(app)

    # Import permitted GeoJSON via API and verify it persists in SQLite
    import_resp = client.post(
        "/v1/datasets/import-geojson",
        json={
            "dataset_id": "custom_geojson_m6",
            "name": "Custom M6 Sidewalk Test",
            "license_id": "CC0-1.0",
            "attribution": "Test Survey",
            "geojson": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "id": "C_01",
                        "properties": {
                            "highway": "footway",
                            "pedestrian_allowed": True,
                            "hard_blocked_obstruction": False,
                            "surface": "asphalt",
                            "width_m": 1.6,
                            "slope_pct": 2.0,
                            "step_m": 0.01,
                            "surface_rating_0_100": 85,
                            "obstacle_rating_0_100": 90,
                            "crossing_rating_0_100": 85,
                            "network_rating_0_100": 80,
                        },
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[28.97, 41.00], [28.971, 41.00]],
                        },
                    }
                ],
            },
        },
    )
    assert import_resp.status_code == 200
    assert import_resp.json()["dataset_id"] == "custom_geojson_m6"
    assert import_resp.json()["is_synthetic"] is False

    # Bad CRS rejected
    bad_import = client.post(
        "/v1/datasets/import-geojson",
        json={
            "dataset_id": "bad_crs",
            "name": "Bad CRS",
            "license_id": "CC0-1.0",
            "attribution": "Test",
            "geojson": {
                "type": "FeatureCollection",
                "crs": {"properties": {"name": "EPSG:3857"}},
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "LineString", "coordinates": [[0, 0], [0.001, 0]]},
                        "properties": {},
                    }
                ],
            },
        },
    )
    assert bad_import.status_code == 400

    # Route query records audit entry in SQLite
    route_resp = client.post(
        "/v1/routes",
        json={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "narrow_robot_v1",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
        },
    )
    assert route_resp.status_code == 200

    audits_resp = client.get("/v1/audit/routes")
    assert audits_resp.status_code == 200
    audits = audits_resp.json()["audits"]
    assert len(audits) == 1
    assert audits[0]["dataset_id"] == "synthetic_urban_grid_v0_1"
    assert audits[0]["is_synthetic"] is True
    assert audits[0]["segment_ids"] == ["S01", "S02", "S05"]

    store.close()
