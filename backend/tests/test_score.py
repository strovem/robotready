"""Edge-case unit tests for deterministic segment scoring (Milestone M1)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from robotready.core.profiles import get_profile_by_id
from robotready.core.route import evaluate_dataset_segments
from robotready.core.score import evaluate_segment, slope_suitability, width_suitability
from robotready.models import (
    AssessmentStatus,
    Evidence,
    EvidenceStatus,
    GeoJSONLineString,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    Segment,
    SourceType,
)
from robotready.providers.geo.synthetic import load_synthetic_dataset

UTC_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)


def _m(
    value: float | None,
    unit: MeasurementUnit,
    *,
    interval: tuple[float, float] | None = None,
    status: EvidenceStatus = EvidenceStatus.OBSERVED,
    method: MeasurementMethod = MeasurementMethod.SYNTHETIC_SPECIFICATION,
) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=["EV_TEST"],
        uncertainty_interval=interval,
        method=method if value is not None else MeasurementMethod.UNMEASURED,
        status=status if value is not None else EvidenceStatus.UNKNOWN,
    )


def _base_segment(**overrides) -> Segment:
    payload = {
        "id": "SEG_TEST",
        "name": "Test Segment",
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


def test_width_threshold_and_monotonic_scoring() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")  # required = 0.75 m

    exact = evaluate_segment(_base_segment(width_m=_m(0.75, MeasurementUnit.METERS)), narrow)
    assert exact.status == AssessmentStatus.COMPATIBLE
    assert exact.criterion_scores["width_suitability"] == 60.0

    below = evaluate_segment(_base_segment(width_m=_m(0.749, MeasurementUnit.METERS)), narrow)
    assert below.status == AssessmentStatus.BLOCKED
    assert any(i.criterion == "clear_width" and i.status == AssessmentStatus.BLOCKED for i in below.issues)

    # Monotonicity: worsening width must never increase width_suitability or overall score
    widths = [2.0, 1.5, 1.1, 0.75, 0.6, 0.4]
    scores = [
        evaluate_segment(_base_segment(width_m=_m(w, MeasurementUnit.METERS)), narrow)
        for w in widths
    ]
    for prev, curr in zip(scores, scores[1:]):
        assert curr.criterion_scores["width_suitability"] <= prev.criterion_scores["width_suitability"]
        assert curr.score_0_100 <= prev.score_0_100


def test_slope_threshold_and_monotonic_scoring() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")  # max = 8.0%
    wider = get_profile_by_id("wider_robot_v1")    # max = 5.0%

    seg_6pct = _base_segment(slope_pct=_m(6.0, MeasurementUnit.PERCENT))
    assert evaluate_segment(seg_6pct, narrow).status == AssessmentStatus.COMPATIBLE
    assert evaluate_segment(seg_6pct, wider).status == AssessmentStatus.BLOCKED

    seg_8pct = _base_segment(slope_pct=_m(8.0, MeasurementUnit.PERCENT))
    assert evaluate_segment(seg_8pct, narrow).status == AssessmentStatus.COMPATIBLE

    # Monotonicity: worsening slope never increases slope_suitability or overall score
    slopes = [0.0, 2.0, 5.0, 8.0, 10.0, 16.0]
    results = [
        evaluate_segment(_base_segment(slope_pct=_m(s, MeasurementUnit.PERCENT)), narrow)
        for s in slopes
    ]
    for prev, curr in zip(results, results[1:]):
        assert curr.criterion_scores["slope_suitability"] <= prev.criterion_scores["slope_suitability"]
        assert curr.score_0_100 <= prev.score_0_100
    assert slope_suitability(0.0, 0.0) == 100.0
    assert slope_suitability(1.0, 0.0) == 0.0
    assert width_suitability(0.0, 1.0) == 0.0


def test_step_access_obstacle_and_surface_hard_checks() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")  # max_step = 0.03
    wider = get_profile_by_id("wider_robot_v1")    # max_step = 0.02, gravel incompatible

    seg_step_025 = _base_segment(step_m=_m(0.025, MeasurementUnit.METERS))
    assert evaluate_segment(seg_step_025, narrow).status == AssessmentStatus.COMPATIBLE
    assert evaluate_segment(seg_step_025, wider).status == AssessmentStatus.BLOCKED

    seg_no_ped = _base_segment(pedestrian_allowed=False)
    res_no_ped = evaluate_segment(seg_no_ped, narrow)
    assert res_no_ped.status == AssessmentStatus.BLOCKED
    assert any(i.criterion == "pedestrian_access" and i.status == AssessmentStatus.BLOCKED for i in res_no_ped.issues)

    seg_unk_ped = _base_segment(pedestrian_allowed=None)
    res_unk_ped = evaluate_segment(seg_unk_ped, narrow)
    assert res_unk_ped.status == AssessmentStatus.UNKNOWN
    assert res_unk_ped.hard_checks_complete is False

    seg_obs_flag = _base_segment(hard_blocked_obstruction=True)
    assert evaluate_segment(seg_obs_flag, narrow).status == AssessmentStatus.BLOCKED

    seg_obs_zero = _base_segment(obstacle_rating_0_100=_m(0.0, MeasurementUnit.RATING_0_100))
    assert evaluate_segment(seg_obs_zero, narrow).status == AssessmentStatus.BLOCKED

    seg_gravel = _base_segment(surface_type="gravel")
    assert evaluate_segment(seg_gravel, narrow).status == AssessmentStatus.COMPATIBLE
    assert evaluate_segment(seg_gravel, wider).status == AssessmentStatus.BLOCKED

    seg_no_surface = _base_segment(surface_type=None)
    assert evaluate_segment(seg_no_surface, narrow).status == AssessmentStatus.UNKNOWN


def test_required_network_connectivity() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")  # require_network=False
    wider = get_profile_by_id("wider_robot_v1")    # require_network=True, min=60

    low_net = _base_segment(network_rating_0_100=_m(45.0, MeasurementUnit.RATING_0_100))
    assert evaluate_segment(low_net, narrow).status == AssessmentStatus.COMPATIBLE
    res_wider_low = evaluate_segment(low_net, wider)
    assert res_wider_low.status == AssessmentStatus.BLOCKED
    assert any(i.criterion == "network_requirement" and i.status == AssessmentStatus.BLOCKED for i in res_wider_low.issues)

    missing_net = _base_segment(network_rating_0_100=None)
    assert evaluate_segment(missing_net, narrow).status == AssessmentStatus.COMPATIBLE
    res_wider_missing = evaluate_segment(missing_net, wider)
    assert res_wider_missing.status == AssessmentStatus.UNKNOWN
    assert res_wider_missing.hard_checks_complete is False


def test_partial_coverage_null_score_threshold_and_nonapplicable_criteria() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")

    # Missing network (15) + crossing (10) -> known weight = 75 / 100 = 0.75 (>= 0.60)
    partial_ok = _base_segment(network_rating_0_100=None, crossing_rating_0_100=None)
    res_ok = evaluate_segment(partial_ok, narrow)
    assert res_ok.status == AssessmentStatus.COMPATIBLE
    assert res_ok.coverage_0_1 == 0.75
    assert res_ok.is_partial_coverage is True
    assert res_ok.score_0_100 is not None

    # Missing surface (15) + obstacle (20) + network (15) -> known weight = 50 / 100 = 0.50 (< 0.60)
    partial_low = _base_segment(
        surface_rating_0_100=None,
        obstacle_rating_0_100=None,
        network_rating_0_100=None,
    )
    res_low = evaluate_segment(partial_low, narrow)
    assert res_low.status == AssessmentStatus.COMPATIBLE
    assert res_low.coverage_0_1 == 0.50
    assert res_low.is_partial_coverage is True
    assert res_low.score_0_100 is None

    # Excluding crossing_rating (10) as nonapplicable adjusts applicable total to 90.0
    res_nonapp = evaluate_segment(
        _base_segment(crossing_rating_0_100=None),
        narrow,
        nonapplicable_criteria={"crossing_rating": "Mid-block sidewalk without street crossing"},
    )
    assert res_nonapp.coverage_0_1 == 1.0
    assert res_nonapp.is_partial_coverage is False
    assert "crossing_rating" not in res_nonapp.criterion_scores
    assert any(
        i.criterion == "crossing_rating" and "nonapplicable" in i.reason.lower()
        for i in res_nonapp.issues
    )


def test_uncertain_margins_mark_unknown_and_expose_uncertainty() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")  # width>=0.75, slope<=8.0, step<=0.03
    wider = get_profile_by_id("wider_robot_v1")    # min_network>=60

    # Width interval crosses 0.75 even though point value is 0.77
    unc_width = _base_segment(
        width_m=_m(0.77, MeasurementUnit.METERS, interval=(0.70, 0.84), status=EvidenceStatus.ESTIMATED)
    )
    res_w = evaluate_segment(unc_width, narrow)
    assert res_w.status == AssessmentStatus.UNKNOWN
    assert res_w.hard_checks_complete is False
    assert res_w.uncertainty_exposed is True
    assert any(
        i.criterion == "clear_width" and i.status == AssessmentStatus.UNKNOWN and i.uncertainty_note
        for i in res_w.issues
    )

    # Slope interval crosses 8.0 even though point value is 7.8
    unc_slope = _base_segment(
        slope_pct=_m(7.8, MeasurementUnit.PERCENT, interval=(7.2, 8.4), status=EvidenceStatus.ESTIMATED)
    )
    res_s = evaluate_segment(unc_slope, narrow)
    assert res_s.status == AssessmentStatus.UNKNOWN
    assert any(i.criterion == "max_slope" and i.status == AssessmentStatus.UNKNOWN for i in res_s.issues)

    # Step interval crosses 0.03 even though point value is 0.028
    unc_step = _base_segment(
        step_m=_m(0.028, MeasurementUnit.METERS, interval=(0.02, 0.036), status=EvidenceStatus.ESTIMATED)
    )
    res_step = evaluate_segment(unc_step, narrow)
    assert res_step.status == AssessmentStatus.UNKNOWN
    assert any(i.criterion == "max_step" and i.status == AssessmentStatus.UNKNOWN for i in res_step.issues)

    # Network interval crosses 60.0 for wider profile
    unc_net = _base_segment(
        network_rating_0_100=_m(
            62.0, MeasurementUnit.RATING_0_100, interval=(55.0, 69.0), status=EvidenceStatus.ESTIMATED
        )
    )
    res_net = evaluate_segment(unc_net, wider)
    assert res_net.status == AssessmentStatus.UNKNOWN
    assert any(
        i.criterion == "network_requirement" and i.status == AssessmentStatus.UNKNOWN
        for i in res_net.issues
    )


def test_multiple_hard_failures_preserved_without_short_circuiting() -> None:
    wider = get_profile_by_id("wider_robot_v1")
    ev = Evidence(
        id="EV_TEST",
        source_type=SourceType.SYNTHETIC,
        source_reference="synthetic://test",
        license_id="CC0-1.0-SYNTHETIC",
        ingested_at=UTC_NOW,
        method="synthetic_specification",
        status=EvidenceStatus.OBSERVED,
    )
    seg = _base_segment(
        pedestrian_allowed=False,
        hard_blocked_obstruction=True,
        surface_type="stairs",
        width_m=_m(0.50, MeasurementUnit.METERS),
        slope_pct=_m(12.0, MeasurementUnit.PERCENT),
        step_m=_m(0.15, MeasurementUnit.METERS),
        network_rating_0_100=_m(10.0, MeasurementUnit.RATING_0_100),
    )
    res = evaluate_segment(seg, wider, evidence_by_id={"EV_TEST": ev})
    assert res.status == AssessmentStatus.BLOCKED
    blocked_criteria = {
        i.criterion for i in res.issues if i.is_hard_check and i.status == AssessmentStatus.BLOCKED
    }
    assert blocked_criteria == {
        "pedestrian_access",
        "hard_obstruction",
        "surface_compatibility",
        "clear_width",
        "max_slope",
        "max_step",
        "network_requirement",
    }
    assert res.source_types == [SourceType.SYNTHETIC]


def test_synthetic_fixture_assessments_across_both_profiles() -> None:
    dataset = load_synthetic_dataset()
    narrow_res = evaluate_dataset_segments(dataset, get_profile_by_id("narrow_robot_v1"))
    wider_res = evaluate_dataset_segments(dataset, get_profile_by_id("wider_robot_v1"))

    for sid in ("S01", "S02", "S07", "S08", "S11"):
        assert narrow_res[sid].status == AssessmentStatus.COMPATIBLE
        assert wider_res[sid].status == AssessmentStatus.COMPATIBLE

    for sid in ("S03", "S04", "S05", "S06"):
        assert narrow_res[sid].status == AssessmentStatus.COMPATIBLE
        assert wider_res[sid].status == AssessmentStatus.BLOCKED

    assert narrow_res["S09"].status == AssessmentStatus.BLOCKED
    assert wider_res["S09"].status == AssessmentStatus.BLOCKED

    assert narrow_res["S10"].status == AssessmentStatus.UNKNOWN
    assert wider_res["S10"].status == AssessmentStatus.UNKNOWN
    assert narrow_res["S10"].score_0_100 is None
    assert narrow_res["S10"].uncertainty_exposed is True


@pytest.mark.parametrize("rating,interval,decision", [
    (80, None, "compatible"), (79, None, "blocked"), (None, None, "unknown"),
    (80, (78, 82), "unknown"), (76, (75, 79), "blocked"), (84, (80, 90), "compatible"),
])
def test_opt_in_surface_limit(rating, interval, decision):
    from robotready.core.whatif import plan_segment_remediation
    profile = get_profile_by_id("narrow_robot_v1")
    segment = _base_segment(surface_rating_0_100=None if rating is None else
                            _m(rating, MeasurementUnit.RATING_0_100, interval=interval))
    assert evaluate_segment(segment, profile).status == "compatible"
    required = profile.model_copy(update={"require_surface_rating": True, "minimum_surface_rating": 80})
    result = evaluate_segment(segment, required)
    assert result.status == decision
    if decision != "compatible":
        assert any(i.criterion == "surface_requirement" and i.is_hard_check for i in result.issues)
    plan = plan_segment_remediation(segment, required)
    if decision == "unknown":
        assert plan.requires_field_measurement and plan.projected_status == "unknown"
    if decision == "blocked":
        assert plan.projected_status == "compatible"
    assert evaluate_segment(segment, required).status == decision
