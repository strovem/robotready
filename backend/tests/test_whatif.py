"""Unit tests for what-if infrastructure intervention & corridor remediation (M7)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from robotready.core.profiles import get_profile_by_id
from robotready.core.whatif import (
    CorridorImprovementReport,
    RemediationAction,
    SegmentRemediationPlan,
    plan_segment_remediation,
    simulate_corridor_interventions,
)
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
    ProfileSourceType,
    RobotProfile,
    RouteStatus,
    Segment,
    SourceType,
)
from robotready.providers.geo.osm_importer import load_imported_osm_dataset
from robotready.providers.geo.synthetic import load_synthetic_dataset

UTC_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)


def _m(
    value: float | None,
    unit: MeasurementUnit,
    *,
    interval: tuple[float, float] | None = None,
    status: EvidenceStatus = EvidenceStatus.OBSERVED,
    method: MeasurementMethod = MeasurementMethod.SYNTHETIC_SPECIFICATION,
    ev_id: str = "EV_TEST",
) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=[ev_id],
        uncertainty_interval=interval,
        method=method if value is not None else MeasurementMethod.UNMEASURED,
        status=status if value is not None else EvidenceStatus.UNKNOWN,
    )


def _base_segment(**overrides) -> Segment:
    payload = {
        "id": "SEG_TEST",
        "name": "What-If Test Segment",
        "from_node": "N1",
        "to_node": "N2",
        "geometry": GeoJSONLineString(coordinates=[(0.0, 0.0), (0.001, 0.0)]),
        "length_m": 100.0,
        "directed": False,
        "pedestrian_allowed": True,
        "hard_blocked_obstruction": False,
        "surface_type": "asphalt",
        "width_m": _m(1.50, MeasurementUnit.METERS),
        "slope_pct": _m(2.0, MeasurementUnit.PERCENT),
        "step_m": _m(0.01, MeasurementUnit.METERS),
        "surface_rating_0_100": _m(85.0, MeasurementUnit.RATING_0_100),
        "obstacle_rating_0_100": _m(90.0, MeasurementUnit.RATING_0_100),
        "crossing_rating_0_100": _m(80.0, MeasurementUnit.RATING_0_100),
        "network_rating_0_100": _m(85.0, MeasurementUnit.RATING_0_100),
        "evidence_refs": ["EV_TEST"],
        "source_type": SourceType.SYNTHETIC,
    }
    payload.update(overrides)
    return Segment(**payload)


def test_compatible_segment_requires_no_remediation() -> None:
    dataset = load_synthetic_dataset()
    seg_s01 = next(s for s in dataset.segments if s.id == "S01")
    snapshot = seg_s01.model_copy(deep=True)

    for profile_id in ("narrow_robot_v1", "wider_robot_v1"):
        profile = get_profile_by_id(profile_id)
        plan = plan_segment_remediation(seg_s01, profile)
        assert plan.segment_id == "S01"
        assert plan.profile_id == profile_id
        assert plan.original_status == AssessmentStatus.COMPATIBLE
        assert plan.projected_status == AssessmentStatus.COMPATIBLE
        assert plan.original_score is not None
        assert plan.projected_score == plan.original_score
        assert plan.actions == []
        assert plan.requires_field_measurement is False

    assert seg_s01 == snapshot


def test_blocked_segment_all_engineering_fixes_and_immutability() -> None:
    dataset = load_synthetic_dataset()
    seg_s09 = next(s for s in dataset.segments if s.id == "S09")
    snapshot = seg_s09.model_copy(deep=True)

    wider = get_profile_by_id("wider_robot_v1")
    plan_wider = plan_segment_remediation(seg_s09, wider)
    assert plan_wider.original_status == AssessmentStatus.BLOCKED
    assert plan_wider.projected_status == AssessmentStatus.COMPATIBLE
    assert plan_wider.original_score is not None
    assert plan_wider.projected_score is not None
    assert plan_wider.projected_score > plan_wider.original_score
    assert plan_wider.requires_field_measurement is False

    action_types = {a.action_type for a in plan_wider.actions}
    assert action_types == {
        "enable_pedestrian_access",
        "clear_obstruction",
        "replace_surface",
        "regrade_slope",
        "curb_ramp_step",
        "upgrade_network_coverage",
    }
    assert all("simulated" in a.delta_description.lower() for a in plan_wider.actions)
    assert seg_s09 == snapshot

    narrow = get_profile_by_id("narrow_robot_v1")
    plan_narrow = plan_segment_remediation(seg_s09, narrow)
    assert plan_narrow.projected_status == AssessmentStatus.COMPATIBLE
    assert plan_narrow.requires_field_measurement is False
    assert {a.action_type for a in plan_narrow.actions} == {
        "enable_pedestrian_access",
        "clear_obstruction",
        "regrade_slope",
        "curb_ramp_step",
    }

    # Edge case: obstacle_rating_0_100 == 0.0 with hard_blocked_obstruction=False
    obs_zero_seg = _base_segment(
        id="SEG_OBS_ZERO",
        obstacle_rating_0_100=_m(0.0, MeasurementUnit.RATING_0_100),
    )
    obs_plan = plan_segment_remediation(obs_zero_seg, narrow)
    assert obs_plan.original_status == AssessmentStatus.BLOCKED
    assert obs_plan.projected_status == AssessmentStatus.COMPATIBLE
    assert obs_plan.actions[0].action_type == "clear_obstruction"
    assert obs_plan.actions[0].current_value == 0.0
    assert obs_plan.actions[0].target_value == 100.0

    # Edge case: custom profile rejecting asphalt chooses fallback paved surface
    no_asphalt_profile = RobotProfile(
        id="no_asphalt_v1",
        name="No Asphalt Test Profile",
        width_m=0.6,
        clearance_margin_m=0.1,
        max_abs_slope_pct=6.0,
        max_step_m=0.02,
        require_network=False,
        incompatible_surfaces=["asphalt", "gravel"],
        source_type=ProfileSourceType.HYPOTHETICAL,
        provenance="Unit test custom profile",
    )
    surf_plan = plan_segment_remediation(_base_segment(surface_type="asphalt"), no_asphalt_profile)
    assert surf_plan.projected_status == AssessmentStatus.COMPATIBLE
    assert surf_plan.actions[0].action_type == "replace_surface"
    assert surf_plan.actions[0].target_value == "paved_concrete"


def test_unknown_segment_flags_field_measurement_without_fabricating() -> None:
    dataset = load_synthetic_dataset()
    seg_s10 = next(s for s in dataset.segments if s.id == "S10")
    snapshot = seg_s10.model_copy(deep=True)

    for profile_id in ("narrow_robot_v1", "wider_robot_v1"):
        profile = get_profile_by_id(profile_id)
        plan = plan_segment_remediation(seg_s10, profile)
        assert plan.original_status == AssessmentStatus.UNKNOWN
        assert plan.projected_status == AssessmentStatus.UNKNOWN
        assert plan.original_score is None
        assert plan.projected_score is None
        assert plan.requires_field_measurement is True
        assert any(a.action_type == "field_measurement" for a in plan.actions)

    assert seg_s10 == snapshot

    osm_ds = load_imported_osm_dataset()
    assert osm_ds is not None
    osm_plan = plan_segment_remediation(osm_ds.segments[0], get_profile_by_id("narrow_robot_v1"))
    assert osm_plan.original_status == AssessmentStatus.UNKNOWN
    assert osm_plan.projected_status == AssessmentStatus.UNKNOWN
    assert osm_plan.requires_field_measurement is True


def test_threshold_crossing_uncertainty_and_low_coverage_gates() -> None:
    dataset = load_synthetic_dataset()
    seg_s05 = next(s for s in dataset.segments if s.id == "S05")
    wider = get_profile_by_id("wider_robot_v1")
    narrow = get_profile_by_id("narrow_robot_v1")

    # S05 has blocked width/slope/network plus step_m=0.02 [0.018, 0.022] crossing 0.02
    s05_plan = plan_segment_remediation(seg_s05, wider)
    assert s05_plan.original_status == AssessmentStatus.BLOCKED
    assert s05_plan.projected_status == AssessmentStatus.COMPATIBLE
    assert s05_plan.requires_field_measurement is True
    assert {a.action_type for a in s05_plan.actions} == {
        "widen_clear_width",
        "regrade_slope",
        "curb_ramp_step",
        "upgrade_network_coverage",
    }

    # Threshold-crossing width uncertainty
    unc_width = _base_segment(
        width_m=_m(0.77, MeasurementUnit.METERS, interval=(0.70, 0.84), status=EvidenceStatus.ESTIMATED)
    )
    w_plan = plan_segment_remediation(unc_width, narrow)
    assert w_plan.original_status == AssessmentStatus.UNKNOWN
    assert w_plan.projected_status == AssessmentStatus.COMPATIBLE
    assert w_plan.requires_field_measurement is True
    assert w_plan.actions[0].action_type == "widen_clear_width"

    # Threshold-crossing slope uncertainty
    unc_slope = _base_segment(
        slope_pct=_m(8.2, MeasurementUnit.PERCENT, interval=(7.8, 8.6), status=EvidenceStatus.ESTIMATED)
    )
    s_plan = plan_segment_remediation(unc_slope, narrow)
    assert s_plan.original_status == AssessmentStatus.UNKNOWN
    assert s_plan.projected_status == AssessmentStatus.COMPATIBLE
    assert s_plan.requires_field_measurement is True
    assert s_plan.actions[0].action_type == "regrade_slope"
    assert s_plan.actions[0].target_value == 8.0

    # Threshold-crossing network uncertainty
    unc_net = _base_segment(
        network_rating_0_100=_m(
            62.0, MeasurementUnit.RATING_0_100, interval=(55.0, 69.0), status=EvidenceStatus.ESTIMATED
        )
    )
    n_plan = plan_segment_remediation(unc_net, wider)
    assert n_plan.original_status == AssessmentStatus.UNKNOWN
    assert n_plan.projected_status == AssessmentStatus.COMPATIBLE
    assert n_plan.requires_field_measurement is True
    assert n_plan.actions[0].action_type == "upgrade_network_coverage"

    # Low soft-score coverage (< 0.60) keeps score null and flags field measurement
    low_cov = _base_segment(
        surface_rating_0_100=None,
        obstacle_rating_0_100=None,
        crossing_rating_0_100=None,
        network_rating_0_100=None,
    )
    low_cov_plan = plan_segment_remediation(low_cov, narrow)
    assert low_cov_plan.original_status == AssessmentStatus.COMPATIBLE
    assert low_cov_plan.projected_status == AssessmentStatus.COMPATIBLE
    assert low_cov_plan.original_score is None
    assert low_cov_plan.projected_score is None
    assert low_cov_plan.requires_field_measurement is True
    assert len(low_cov_plan.actions) == 1
    assert low_cov_plan.actions[0].action_type == "field_measurement"


def test_corridor_interventions_shortens_route_and_reduces_cost() -> None:
    dataset = load_synthetic_dataset()
    ds_snapshot = dataset.model_copy(deep=True)
    wider = get_profile_by_id("wider_robot_v1")

    # Targeted remediation of S05 unlocks shorter N_CENTER -> N_DEST_A shortcut
    report_s05 = simulate_corridor_interventions(
        dataset, "N_HUB", "N_DEST_A", wider, target_segment_ids=["S05"]
    )
    assert report_s05.baseline_route.status == RouteStatus.FOUND
    assert report_s05.baseline_route.segment_ids == ["S01", "S02", "S07", "S08"]
    assert report_s05.baseline_route.length_m == 532.0

    assert report_s05.remediated_route.status == RouteStatus.FOUND
    assert report_s05.remediated_route.segment_ids == ["S01", "S02", "S05"]
    assert report_s05.remediated_route.length_m == 454.0
    assert report_s05.unlocked_segments == ["S05"]
    assert report_s05.length_reduction_m == 78.0
    assert report_s05.cost_reduction is not None and report_s05.cost_reduction > 0.0
    assert "simulated" in report_s05.disclaimer.lower()
    assert "synthetic" in report_s05.disclaimer.lower()
    assert "hypothetical" in report_s05.disclaimer.lower()

    # Default target_segment_ids=None targets all blocked/unknown segments, yet keeps S10 locked
    report_all = simulate_corridor_interventions(dataset, "N_HUB", "N_DEST_A", wider)
    assert report_all.remediated_route.segment_ids == ["S01", "S02", "S05"]
    assert "S05" in report_all.unlocked_segments
    assert "S10" not in report_all.unlocked_segments
    assert any(p.segment_id == "S10" and p.projected_status == AssessmentStatus.UNKNOWN for p in report_all.segment_plans)
    assert report_all.length_reduction_m == 78.0
    assert dataset == ds_snapshot


def test_corridor_interventions_unlocks_no_path_corridor() -> None:
    dataset = load_synthetic_dataset()
    wider = get_profile_by_id("wider_robot_v1")
    narrow = get_profile_by_id("narrow_robot_v1")

    bypass_report = simulate_corridor_interventions(
        dataset, "N_HUB", "N_BYPASS_1", wider, target_segment_ids=["S06"]
    )
    assert bypass_report.baseline_route.status == RouteStatus.NO_PATH
    assert bypass_report.remediated_route.status == RouteStatus.FOUND
    assert bypass_report.remediated_route.segment_ids == ["S01", "S02", "S06"]
    assert bypass_report.unlocked_segments == ["S06"]
    assert bypass_report.length_reduction_m is None
    assert bypass_report.cost_reduction is None

    spur_report = simulate_corridor_interventions(
        dataset, "N_HUB", "N_ISOLATED_1", narrow, target_segment_ids=["S09"]
    )
    assert spur_report.baseline_route.status == RouteStatus.NO_PATH
    assert spur_report.remediated_route.status == RouteStatus.FOUND
    assert spur_report.remediated_route.segment_ids == ["S01", "S02", "S06", "S09"]
    assert spur_report.unlocked_segments == ["S09"]


def test_corridor_validation_unknown_targets_invalid_nodes_and_strict_models() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    wider = get_profile_by_id("wider_robot_v1")

    with pytest.raises(ValueError, match="Unknown segment ID"):
        simulate_corridor_interventions(
            dataset, "N_HUB", "N_DEST_A", wider, target_segment_ids=["DOES_NOT_EXIST"]
        )

    # Duplicate target IDs deduplicated cleanly; empty list performs no changes
    dup_report = simulate_corridor_interventions(
        dataset, "N_HUB", "N_DEST_A", wider, target_segment_ids=["S05", "S05"]
    )
    assert len(dup_report.segment_plans) == 1
    assert dup_report.unlocked_segments == ["S05"]

    empty_report = simulate_corridor_interventions(
        dataset, "N_HUB", "N_DEST_A", narrow, target_segment_ids=[]
    )
    assert empty_report.segment_plans == []
    assert empty_report.unlocked_segments == []
    assert empty_report.length_reduction_m == 0.0
    assert empty_report.cost_reduction == 0.0

    # Invalid node returns INVALID_INPUT cleanly
    invalid_report = simulate_corridor_interventions(
        dataset, "MISSING_NODE", "N_DEST_A", narrow
    )
    assert invalid_report.baseline_route.status == RouteStatus.INVALID_INPUT
    assert invalid_report.remediated_route.status == RouteStatus.INVALID_INPUT
    assert invalid_report.length_reduction_m is None
    assert invalid_report.cost_reduction is None

    # Non-synthetic imported dataset preserves non-synthetic disclaimer & unknowns
    ev_manual = Evidence(
        id="EV_MAN",
        source_type=SourceType.MANUAL,
        source_reference="survey://local",
        license_id="CC0-1.0",
        ingested_at=UTC_NOW,
        method="calibrated_tape",
        confidence=0.9,
        confidence_basis="Tape measure",
        status=EvidenceStatus.OBSERVED,
    )
    imported_ds = PedestrianNetworkDataset(
        dataset_id="imported_corridor_test",
        name="Imported Corridor Test",
        description="Imported non-synthetic test network",
        dataset_mode=DatasetMode.IMPORTED,
        is_synthetic=False,
        attribution="Local Survey",
        license_id="CC0-1.0",
        created_at=UTC_NOW,
        nodes=[
            GraphNode(id="A", coordinates=(28.97, 41.00)),
            GraphNode(id="B", coordinates=(28.971, 41.00)),
            GraphNode(id="C", coordinates=(28.972, 41.00)),
        ],
        evidence=[ev_manual],
        segments=[
            _base_segment(
                id="IMP_BLOCKED",
                from_node="A",
                to_node="B",
                geometry=GeoJSONLineString(coordinates=[(28.97, 41.00), (28.971, 41.00)]),
                width_m=_m(0.60, MeasurementUnit.METERS, ev_id="EV_MAN"),
                slope_pct=_m(2.0, MeasurementUnit.PERCENT, ev_id="EV_MAN"),
                step_m=_m(0.01, MeasurementUnit.METERS, ev_id="EV_MAN"),
                surface_rating_0_100=_m(85.0, MeasurementUnit.RATING_0_100, ev_id="EV_MAN"),
                obstacle_rating_0_100=_m(90.0, MeasurementUnit.RATING_0_100, ev_id="EV_MAN"),
                crossing_rating_0_100=_m(80.0, MeasurementUnit.RATING_0_100, ev_id="EV_MAN"),
                network_rating_0_100=_m(85.0, MeasurementUnit.RATING_0_100, ev_id="EV_MAN"),
                evidence_refs=["EV_MAN"],
                source_type=SourceType.MANUAL,
            ),
            Segment(
                id="IMP_UNKNOWN",
                from_node="B",
                to_node="C",
                geometry=GeoJSONLineString(coordinates=[(28.971, 41.00), (28.972, 41.00)]),
                length_m=90.0,
                directed=False,
                pedestrian_allowed=True,
                hard_blocked_obstruction=False,
                surface_type="asphalt",
                width_m=None,
                evidence_refs=["EV_MAN"],
                source_type=SourceType.MANUAL,
            ),
        ],
    )
    imp_report = simulate_corridor_interventions(imported_ds, "A", "C", narrow)
    assert imp_report.unlocked_segments == ["IMP_BLOCKED"]
    assert imp_report.remediated_route.status == RouteStatus.NO_PATH
    assert "explicitly synthetic" not in imp_report.disclaimer.lower()
    assert "requires_field_measurement=true" in imp_report.disclaimer.lower()

    # Pydantic extra="forbid" checks
    with pytest.raises(ValidationError):
        RemediationAction(
            segment_id="S01",
            action_type="widen_clear_width",
            current_value=0.6,
            target_value=0.75,
            delta_description="Simulated",
            unexpected="bad",
        )
    with pytest.raises(ValidationError):
        SegmentRemediationPlan(
            segment_id="S01",
            profile_id="narrow_robot_v1",
            original_status=AssessmentStatus.COMPATIBLE,
            projected_status=AssessmentStatus.COMPATIBLE,
            original_score=90.0,
            projected_score=90.0,
            actions=[],
            requires_field_measurement=False,
            unexpected="bad",
        )
    with pytest.raises(ValidationError):
        CorridorImprovementReport(
            start_node="N_HUB",
            end_node="N_DEST_A",
            profile_id="narrow_robot_v1",
            baseline_route=empty_report.baseline_route,
            remediated_route=empty_report.remediated_route,
            segment_plans=[],
            unlocked_segments=[],
            length_reduction_m=0.0,
            cost_reduction=0.0,
            disclaimer="Simulated",
            unexpected="bad",
        )
