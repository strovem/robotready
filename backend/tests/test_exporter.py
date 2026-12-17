"""Unit tests for WGS84 GeoJSON and Markdown audit report exporters (M7)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from robotready.core.profiles import get_profile_by_id
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.core.score import RULE_VERSION
from robotready.models import (
    AssessmentStatus,
    DatasetMode,
    Evidence,
    EvidenceStatus,
    GeoJSONLineString,
    GraphNode,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    PedestrianNetworkDataset,
    RouteMode,
    RouteStatus,
    Segment,
    SourceType,
)
from robotready.providers.geo.exporter import (
    export_assessed_geojson,
    generate_markdown_audit_report,
)
from robotready.providers.geo.geojson_importer import load_sample_geojson_dataset
from robotready.providers.geo.geometry import validate_crs_is_wgs84
from robotready.providers.geo.osm_importer import load_imported_osm_dataset
from robotready.providers.geo.synthetic import load_synthetic_dataset

UTC_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)

EXPECTED_FEATURE_PROPERTY_KEYS = {
    "segment_id",
    "name",
    "from_node",
    "to_node",
    "length_m",
    "directed",
    "source_type",
    "is_synthetic",
    "status",
    "score_0_100",
    "coverage_0_1",
    "hard_checks_complete",
    "uncertainty_exposed",
    "in_selected_route",
    "evidence_refs",
    "issues",
}


def _make_obs(
    value: float | None,
    unit: MeasurementUnit,
    ev_id: str,
    *,
    status: EvidenceStatus = EvidenceStatus.OBSERVED,
    method: MeasurementMethod = MeasurementMethod.SYNTHETIC_SPECIFICATION,
) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=[ev_id],
        method=method if value is not None else MeasurementMethod.UNMEASURED,
        status=status if value is not None else EvidenceStatus.UNKNOWN,
    )


def test_export_assessed_geojson_synthetic_metadata_and_properties() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")

    fc = export_assessed_geojson(dataset, narrow)
    validate_crs_is_wgs84(fc)

    # Round-trip through JSON to verify pure JSON compatibility and null serialization
    serialized = json.dumps(fc)
    round_trip = json.loads(serialized)

    assert round_trip["type"] == "FeatureCollection"
    assert round_trip["dataset_id"] == "synthetic_urban_grid_v0_1"
    assert round_trip["dataset_mode"] == "synthetic"
    assert round_trip["is_synthetic"] is True
    assert round_trip["attribution"] == dataset.attribution
    assert round_trip["license_id"] == "CC0-1.0-SYNTHETIC"
    assert round_trip["profile_id"] == "narrow_robot_v1"
    assert round_trip["rule_version"] == RULE_VERSION
    assert "synthetic" in round_trip["disclaimer"].lower()
    assert "hypothetical" in round_trip["disclaimer"].lower()
    assert "not deployment-ready" in round_trip["disclaimer"].lower()

    features = round_trip["features"]
    assert len(features) == len(dataset.segments) == 11

    seg_by_id = {seg.id: seg for seg in dataset.segments}
    feat_by_id = {feat["id"]: feat for feat in features}
    assert set(feat_by_id) == set(seg_by_id)

    for seg_id, feat in feat_by_id.items():
        seg = seg_by_id[seg_id]
        assert feat["type"] == "Feature"
        assert feat["id"] == seg.id
        assert feat["geometry"] == seg.geometry.model_dump(mode="json")
        props = feat["properties"]
        assert set(props.keys()) == EXPECTED_FEATURE_PROPERTY_KEYS
        assert props["segment_id"] == seg.id
        assert props["name"] == seg.name
        assert props["from_node"] == seg.from_node
        assert props["to_node"] == seg.to_node
        assert props["length_m"] == seg.length_m
        assert props["directed"] is seg.directed
        assert props["source_type"] == "synthetic"
        assert props["is_synthetic"] is True
        assert props["in_selected_route"] is False
        assert isinstance(props["evidence_refs"], list)
        assert isinstance(props["issues"], list)

    s01 = feat_by_id["S01"]["properties"]
    assert s01["status"] == "compatible"
    assert s01["coverage_0_1"] == 1.0
    assert s01["score_0_100"] is not None and s01["score_0_100"] > 80.0
    assert s01["hard_checks_complete"] is True
    # S01 specifies measurement uncertainty_intervals (e.g., [2.1, 2.3] m), so uncertainty_exposed is True
    assert s01["uncertainty_exposed"] is True

    s09 = feat_by_id["S09"]["properties"]
    assert s09["status"] == "blocked"
    assert s09["coverage_0_1"] == 1.0
    assert s09["hard_checks_complete"] is True
    assert any(
        iss["criterion"] == "hard_obstruction" and iss["status"] == "blocked"
        for iss in s09["issues"]
    )

    s10 = feat_by_id["S10"]["properties"]
    assert s10["status"] == "unknown"
    assert s10["coverage_0_1"] < 0.60
    assert s10["score_0_100"] is None
    assert s10["hard_checks_complete"] is False
    assert s10["uncertainty_exposed"] is True
    assert set(s10["evidence_refs"]) == {"EV_SYN_UNKNOWN", "EV_SYN_EST"}
    assert any(
        iss["criterion"] == "max_step" and iss["uncertainty_note"] is not None
        for iss in s10["issues"]
    )


def test_export_assessed_geojson_route_highlighting_and_mismatch_guard() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    wider = get_profile_by_id("wider_robot_v1")

    narrow_route = plan_route(dataset, "N_HUB", "N_DEST_A", narrow)
    assert narrow_route.status == RouteStatus.FOUND
    fc_narrow = export_assessed_geojson(dataset, narrow, route=narrow_route)
    feat_narrow = {f["id"]: f["properties"] for f in fc_narrow["features"]}
    for seg_id, props in feat_narrow.items():
        assert props["in_selected_route"] is (seg_id in {"S01", "S02", "S05"})

    wider_route = plan_route(dataset, "N_HUB", "N_DEST_A", wider)
    assert wider_route.status == RouteStatus.FOUND
    fc_wider = export_assessed_geojson(dataset, wider, route=wider_route)
    feat_wider = {f["id"]: f["properties"] for f in fc_wider["features"]}
    for seg_id, props in feat_wider.items():
        assert props["in_selected_route"] is (seg_id in {"S01", "S02", "S07", "S08"})
    assert feat_wider["S05"]["status"] == "blocked"
    assert feat_wider["S05"]["in_selected_route"] is False

    no_path_route = plan_route(dataset, "N_HUB", "N_ISOLATED_1", narrow)
    assert no_path_route.status == RouteStatus.NO_PATH
    fc_no_path = export_assessed_geojson(dataset, narrow, route=no_path_route)
    assert all(
        f["properties"]["in_selected_route"] is False for f in fc_no_path["features"]
    )

    exp_route = plan_route(
        dataset,
        "N_HUB",
        "N_DEST_A",
        narrow,
        mode=RouteMode.EXPLORATION_UNVERIFIED,
    )
    fc_exp = export_assessed_geojson(dataset, narrow, route=exp_route)
    assert "EXPLORATION MODE" in fc_exp["disclaimer"]

    with pytest.raises(ValueError, match="profile_id"):
        export_assessed_geojson(dataset, wider, route=narrow_route)


def test_export_geojson_null_score_when_coverage_below_threshold() -> None:
    ev = Evidence(
        id="EV_LOW_COV",
        source_type=SourceType.SYNTHETIC,
        source_reference="synthetic://low-cov",
        license_id="CC0-1.0-SYNTHETIC",
        ingested_at=UTC_NOW,
        method="synthetic_specification",
        status=EvidenceStatus.OBSERVED,
    )
    # Hard checks pass, but only width (25) + slope (15) = 0.40 (< 0.60) soft coverage
    seg = Segment(
        id="SEG_LOW_COV",
        name="Partial Coverage Segment",
        from_node="A",
        to_node="B",
        geometry=GeoJSONLineString(coordinates=[(0.0, 0.0), (0.001, 0.0)]),
        length_m=100.0,
        directed=False,
        pedestrian_allowed=True,
        hard_blocked_obstruction=False,
        surface_type="asphalt",
        width_m=_make_obs(1.5, MeasurementUnit.METERS, "EV_LOW_COV"),
        slope_pct=_make_obs(2.0, MeasurementUnit.PERCENT, "EV_LOW_COV"),
        step_m=_make_obs(0.01, MeasurementUnit.METERS, "EV_LOW_COV"),
        evidence_refs=["EV_LOW_COV"],
        source_type=SourceType.SYNTHETIC,
    )
    ds = PedestrianNetworkDataset(
        dataset_id="ds_low_cov_export",
        name="Low Coverage Export Dataset",
        description="Ensures score_0_100 remains null when coverage < 0.60",
        dataset_mode=DatasetMode.SYNTHETIC,
        is_synthetic=True,
        attribution="RobotReady Unit Test",
        license_id="CC0-1.0-SYNTHETIC",
        created_at=UTC_NOW,
        nodes=[
            GraphNode(id="A", coordinates=(0.0, 0.0)),
            GraphNode(id="B", coordinates=(0.001, 0.0)),
        ],
        evidence=[ev],
        segments=[seg],
    )
    narrow = get_profile_by_id("narrow_robot_v1")

    fc = export_assessed_geojson(ds, narrow)
    props = fc["features"][0]["properties"]
    assert props["status"] == "compatible"
    assert props["coverage_0_1"] == 0.4
    assert props["hard_checks_complete"] is True
    assert props["uncertainty_exposed"] is False
    assert props["score_0_100"] is None
    assert '"score_0_100": null' in json.dumps(fc)

    md = generate_markdown_audit_report(ds, profiles=[narrow])
    assert "| `compatible` | null | 0.40 | true | false |" in md
    assert "**Mean Soft Score (scored segments only):** `null`" in md


def test_export_geojson_imported_and_mixed_datasets_preserve_provenance() -> None:
    geojson_ds = load_sample_geojson_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    fc_gj = export_assessed_geojson(geojson_ds, narrow)
    assert fc_gj["dataset_mode"] == "imported"
    assert fc_gj["is_synthetic"] is False
    assert fc_gj["license_id"] == "CC0-1.0"
    feat_gj = {f["id"]: f["properties"] for f in fc_gj["features"]}
    assert feat_gj["GJ_03"]["status"] == "unknown"
    assert feat_gj["GJ_03"]["score_0_100"] is None
    assert feat_gj["GJ_03"]["is_synthetic"] is False

    osm_ds = load_imported_osm_dataset()
    assert osm_ds is not None
    fc_osm = export_assessed_geojson(osm_ds, narrow)
    assert fc_osm["dataset_mode"] == "imported"
    assert fc_osm["is_synthetic"] is False
    assert fc_osm["license_id"] == "ODbL-1.0"
    assert "OpenStreetMap" in fc_osm["attribution"]
    assert all(f["properties"]["is_synthetic"] is False for f in fc_osm["features"])

    # Mixed provenance dataset keeps synthetic vs real segments distinguishable per feature
    ev_syn = Evidence(
        id="EV_MIX_SYN",
        source_type=SourceType.SYNTHETIC,
        source_reference="synthetic://mix",
        license_id="CC0-1.0-SYNTHETIC",
        ingested_at=UTC_NOW,
        method="synthetic_specification",
        status=EvidenceStatus.OBSERVED,
    )
    ev_man = Evidence(
        id="EV_MIX_MAN",
        source_type=SourceType.MANUAL,
        source_reference="manual://survey",
        license_id="CC0-1.0",
        ingested_at=UTC_NOW,
        method="calibrated_field_instrument",
        status=EvidenceStatus.OBSERVED,
    )
    mixed_ds = PedestrianNetworkDataset(
        dataset_id="mixed_provenance_ds",
        name="Mixed Provenance Test",
        description="Synthetic and manual segments must stay visibly separate",
        dataset_mode=DatasetMode.MIXED,
        is_synthetic=False,
        attribution="Test Attribution | Survey",
        license_id="CC0-1.0",
        created_at=UTC_NOW,
        nodes=[
            GraphNode(id="N1", coordinates=(28.977, 41.008)),
            GraphNode(id="N2", coordinates=(28.978, 41.008)),
            GraphNode(id="N3", coordinates=(28.979, 41.008)),
        ],
        evidence=[ev_syn, ev_man],
        segments=[
            Segment(
                id="SEG_SYN",
                name="Synthetic | Part",
                from_node="N1",
                to_node="N2",
                geometry=GeoJSONLineString(coordinates=[(28.977, 41.008), (28.978, 41.008)]),
                length_m=85.0,
                directed=False,
                pedestrian_allowed=True,
                hard_blocked_obstruction=False,
                surface_type="asphalt",
                width_m=_make_obs(1.8, MeasurementUnit.METERS, "EV_MIX_SYN"),
                slope_pct=_make_obs(1.5, MeasurementUnit.PERCENT, "EV_MIX_SYN"),
                step_m=_make_obs(0.0, MeasurementUnit.METERS, "EV_MIX_SYN"),
                evidence_refs=["EV_MIX_SYN"],
                source_type=SourceType.SYNTHETIC,
            ),
            Segment(
                id="SEG_REAL",
                name="Manual Surveyed Part",
                from_node="N2",
                to_node="N3",
                geometry=GeoJSONLineString(coordinates=[(28.978, 41.008), (28.979, 41.008)]),
                length_m=85.0,
                directed=False,
                pedestrian_allowed=True,
                hard_blocked_obstruction=False,
                surface_type="paving_stones",
                width_m=_make_obs(1.6, MeasurementUnit.METERS, "EV_MIX_MAN", method=MeasurementMethod.CALIBRATED_METRIC),
                slope_pct=_make_obs(2.0, MeasurementUnit.PERCENT, "EV_MIX_MAN", method=MeasurementMethod.CALIBRATED_METRIC),
                step_m=_make_obs(0.01, MeasurementUnit.METERS, "EV_MIX_MAN", method=MeasurementMethod.CALIBRATED_METRIC),
                evidence_refs=["EV_MIX_MAN"],
                source_type=SourceType.MANUAL,
            ),
        ],
    )
    fc_mixed = export_assessed_geojson(mixed_ds, narrow)
    assert fc_mixed["dataset_mode"] == "mixed"
    assert fc_mixed["is_synthetic"] is False
    assert "MIXED PROVENANCE" in fc_mixed["disclaimer"]
    mixed_props = {f["id"]: f["properties"] for f in fc_mixed["features"]}
    assert mixed_props["SEG_SYN"]["is_synthetic"] is True
    assert mixed_props["SEG_REAL"]["is_synthetic"] is False


def test_generate_markdown_audit_report_synthetic_and_route() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    wider = get_profile_by_id("wider_robot_v1")

    report_no_route = generate_markdown_audit_report(dataset)

    assert "# RobotReady Engineering Audit Report" in report_no_route
    assert "`synthetic_urban_grid_v0_1`" in report_no_route
    assert "`CC0-1.0-SYNTHETIC`" in report_no_route
    assert "SYNTHETIC TEST DATASET" in report_no_route
    assert dataset.attribution in report_no_route
    assert "narrow_robot_v1" in report_no_route
    assert "wider_robot_v1" in report_no_route
    assert "hypothetical" in report_no_route.lower()
    assert "NOT deployment-ready" in report_no_route
    assert "Human pedestrian access" in report_no_route
    assert "Modelled Route Summary" not in report_no_route

    # Check per-profile counts match deterministic core
    narrow_evals = evaluate_dataset_segments(dataset, narrow)
    wider_evals = evaluate_dataset_segments(dataset, wider)
    assert sum(1 for r in narrow_evals.values() if r.status == AssessmentStatus.COMPATIBLE) == 9
    assert sum(1 for r in wider_evals.values() if r.status == AssessmentStatus.COMPATIBLE) == 5
    assert "`compatible=9`" in report_no_route
    assert "`compatible=5`" in report_no_route
    assert "`blocked=1`" in report_no_route
    assert "`blocked=5`" in report_no_route
    assert "`unknown=1`" in report_no_route

    # Check S10 preserves 'null' for unknown score and unknown measurements (never 0)
    s10_assessment_rows = [
        line
        for line in report_no_route.splitlines()
        if line.startswith("| `S10` |") and "`unknown`" in line
    ]
    assert len(s10_assessment_rows) == 2
    for row in s10_assessment_rows:
        assert "| `unknown` | null | 0.20 | false | true |" in row

    # Report with FOUND route
    narrow_route = plan_route(dataset, "N_HUB", "N_DEST_A", narrow)
    report_with_route = generate_markdown_audit_report(
        dataset, profiles=[narrow], route=narrow_route
    )
    assert "## 4. Modelled Route Summary" in report_with_route
    assert "`N_HUB` -> `N_DEST_A`" in report_with_route
    assert "`found`" in report_with_route
    assert "`S01`, `S02`, `S05`" in report_with_route
    assert "`454.0`" in report_with_route
    assert "`S09`" in report_with_route
    assert "`S10`" in report_with_route
    assert "## 5. Non-Operational & Safety Disclaimer" in report_with_route

    # Report with NO_PATH route preserves null length and cost
    no_path = plan_route(dataset, "N_HUB", "N_ISOLATED_1", narrow)
    report_no_path = generate_markdown_audit_report(
        dataset, profiles=[narrow], route=no_path
    )
    assert "`no_path`" in report_no_path
    assert "**Total Length (m):** `null`" in report_no_path
    assert "**Modelled Cost:** `null`" in report_no_path


def test_generate_markdown_audit_report_imported_osm_preserves_all_nulls() -> None:
    osm_ds = load_imported_osm_dataset()
    assert osm_ds is not None

    report = generate_markdown_audit_report(osm_ds)
    assert "`osm_sultanahmet_pedestrian_v1`" in report
    assert "`false` (NON-SYNTHETIC)" in report
    assert "`ODbL-1.0`" in report
    assert "OpenStreetMap contributors" in report
    assert "**Mean Soft Score (scored segments only):** `null`" in report
    assert "`compatible=0`" in report


def test_exporter_determinism_no_mutation_escaping_and_validation() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    route = plan_route(dataset, "N_HUB", "N_DEST_A", narrow)
    snapshot_before = dataset.model_dump(mode="json")

    fc1 = export_assessed_geojson(dataset, narrow, route=route)
    fc2 = export_assessed_geojson(dataset, narrow, route=route)
    assert fc1 == fc2

    md1 = generate_markdown_audit_report(dataset, profiles=[narrow], route=route)
    md2 = generate_markdown_audit_report(dataset, profiles=[narrow], route=route)
    assert md1 == md2

    # Inputs were not mutated
    assert dataset.model_dump(mode="json") == snapshot_before

    # Empty profiles list rejected
    with pytest.raises(ValueError, match="must not be empty"):
        generate_markdown_audit_report(dataset, profiles=[])

    # Route referencing unknown segment IDs rejected
    foreign_route = route.model_copy(update={"segment_ids": ["NON_EXISTENT_SEG"]})
    with pytest.raises(ValueError, match="not present in dataset"):
        export_assessed_geojson(dataset, narrow, route=foreign_route)
    with pytest.raises(ValueError, match="not present in dataset"):
        generate_markdown_audit_report(dataset, profiles=[narrow], route=foreign_route)

    # Markdown pipe characters in attribution/segment names are escaped cleanly
    pipe_ds = dataset.model_copy(
        update={
            "attribution": "Partner A | Partner B",
            "segments": [
                dataset.segments[0].model_copy(update={"name": "Walk | Plaza\nLine2"}),
                *dataset.segments[1:],
            ],
        }
    )
    pipe_md = generate_markdown_audit_report(pipe_ds, profiles=[narrow])
    assert "Partner A \\| Partner B" in pipe_md
    assert "Walk \\| Plaza Line2" in pipe_md
