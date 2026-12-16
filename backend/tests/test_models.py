"""Automated validation and round-trip tests for RobotReady domain models."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from robotready.models import (
    AssessmentStatus,
    CriterionIssue,
    DatasetMode,
    Evidence,
    EvidenceStatus,
    ExcludedSegmentSummary,
    GeoJSONLineString,
    GraphNode,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
    RouteMode,
    RouteResult,
    RouteStatus,
    ScoreResult,
    Segment,
    SourceType,
)

UTC_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)


def _sample_evidence(
    evidence_id: str = "EV_1",
    source_type: SourceType = SourceType.SYNTHETIC,
    status: EvidenceStatus = EvidenceStatus.OBSERVED,
) -> Evidence:
    return Evidence(
        id=evidence_id,
        source_type=source_type,
        source_reference="synthetic://robotready/test/ev1",
        license_id="CC0-1.0-SYNTHETIC",
        observed_at=UTC_NOW if status == EvidenceStatus.OBSERVED else None,
        ingested_at=UTC_NOW,
        method="synthetic_specification",
        confidence=0.9 if status != EvidenceStatus.UNKNOWN else None,
        confidence_basis=(
            "Synthetic unit test datum" if status != EvidenceStatus.UNKNOWN else None
        ),
        status=status,
        notes="Test evidence record",
    )


def _sample_measurement(
    value: float | None = 1.5,
    unit: MeasurementUnit = MeasurementUnit.METERS,
    status: EvidenceStatus = EvidenceStatus.OBSERVED,
    method: MeasurementMethod = MeasurementMethod.SYNTHETIC_SPECIFICATION,
    uncertainty_interval: tuple[float, float] | None = (1.4, 1.6),
    evidence_ids: list[str] | None = None,
) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=evidence_ids or ["EV_1"],
        uncertainty_interval=uncertainty_interval,
        method=method,
        status=status,
    )


def _sample_segment(
    segment_id: str = "SEG_1",
    from_node: str = "N1",
    to_node: str = "N2",
    source_type: SourceType = SourceType.SYNTHETIC,
    evidence_refs: list[str] | None = None,
    **overrides,
) -> Segment:
    payload = {
        "id": segment_id,
        "name": "Test Segment",
        "from_node": from_node,
        "to_node": to_node,
        "geometry": GeoJSONLineString(coordinates=[(0.0, 0.0), (0.001, 0.0)]),
        "length_m": 100.0,
        "directed": False,
        "pedestrian_allowed": True,
        "hard_blocked_obstruction": False,
        "surface_type": "asphalt",
        "width_m": _sample_measurement(),
        "slope_pct": _sample_measurement(
            value=2.0,
            unit=MeasurementUnit.PERCENT,
            uncertainty_interval=(1.8, 2.2),
        ),
        "step_m": _sample_measurement(
            value=0.01,
            unit=MeasurementUnit.METERS,
            uncertainty_interval=(0.005, 0.015),
        ),
        "surface_rating_0_100": _sample_measurement(
            value=85.0,
            unit=MeasurementUnit.RATING_0_100,
            uncertainty_interval=None,
        ),
        "evidence_refs": evidence_refs or ["EV_1"],
        "source_type": source_type,
    }
    payload.update(overrides)
    return Segment(**payload)


def test_domain_models_valid_construction_and_json_round_trip() -> None:
    ev_obs = _sample_evidence("EV_1", status=EvidenceStatus.OBSERVED)
    ev_unk = _sample_evidence("EV_UNK", status=EvidenceStatus.UNKNOWN)
    seg = _sample_segment(
        width_m=_sample_measurement(
            value=None,
            unit=MeasurementUnit.METERS,
            status=EvidenceStatus.UNKNOWN,
            method=MeasurementMethod.UNMEASURED,
            uncertainty_interval=None,
            evidence_ids=["EV_UNK"],
        ),
        network_rating_0_100=None,
        evidence_refs=["EV_1", "EV_UNK"],
    )
    dataset = PedestrianNetworkDataset(
        dataset_id="ds_roundtrip",
        name="Roundtrip Test Dataset",
        description="Synthetic schema roundtrip check",
        dataset_mode=DatasetMode.SYNTHETIC,
        is_synthetic=True,
        attribution="RobotReady Unit Test",
        license_id="CC0-1.0-SYNTHETIC",
        created_at=UTC_NOW,
        nodes=[
            GraphNode(id="N1", coordinates=(0.0, 0.0)),
            GraphNode(id="N2", coordinates=(0.001, 0.0)),
        ],
        evidence=[ev_obs, ev_unk],
        segments=[seg],
    )

    serialized = dataset.model_dump_json()
    restored = PedestrianNetworkDataset.model_validate_json(serialized)

    assert restored == dataset
    assert restored.segments[0].width_m is not None
    assert restored.segments[0].width_m.value is None
    assert restored.segments[0].width_m.status == EvidenceStatus.UNKNOWN
    assert restored.segments[0].network_rating_0_100 is None


def test_score_and_route_result_round_trip() -> None:
    score = ScoreResult(
        segment_id="SEG_1",
        profile_id="narrow_robot_v1",
        status=AssessmentStatus.COMPATIBLE,
        issues=[
            CriterionIssue(
                criterion="width_m",
                status=AssessmentStatus.COMPATIBLE,
                is_hard_check=True,
                reason="1.50 m >= 0.75 m required clear width",
                evidence_ids=["EV_1"],
            )
        ],
        criterion_scores={"width_suitability": 88.0},
        score_0_100=85.5,
        coverage_0_1=0.85,
        is_partial_coverage=True,
        hard_checks_complete=True,
        uncertainty_exposed=False,
        rule_version="0.1.0-exp",
        source_types=[SourceType.SYNTHETIC],
        evaluated_at=UTC_NOW,
    )
    route = RouteResult(
        start_node="N1",
        end_node="N2",
        profile_id="narrow_robot_v1",
        mode=RouteMode.STRICT,
        status=RouteStatus.FOUND,
        segment_ids=["SEG_1"],
        length_m=100.0,
        cost=129.0,
        warnings=["Synthetic test dataset only."],
        exclusion_summary=ExcludedSegmentSummary(
            blocked_segment_ids=["S09"],
            unknown_segment_ids=["S10"],
            reasons_by_segment={"S09": "hard blocked", "S10": "unknown width"},
        ),
        explanation="Selected SEG_1",
        rule_version="0.1.0-exp",
    )

    assert ScoreResult.model_validate_json(score.model_dump_json()) == score
    assert RouteResult.model_validate_json(route.model_dump_json()) == route


def test_unknown_value_cannot_be_numeric_and_null_cannot_be_observed() -> None:
    with pytest.raises(ValidationError, match="unknown"):
        _sample_measurement(
            value=0.0,
            unit=MeasurementUnit.METERS,
            status=EvidenceStatus.UNKNOWN,
            uncertainty_interval=None,
        )

    with pytest.raises(ValidationError, match="status='unknown'"):
        _sample_measurement(
            value=None,
            unit=MeasurementUnit.METERS,
            status=EvidenceStatus.OBSERVED,
            uncertainty_interval=None,
        )


def test_reject_invalid_units_on_segment_measurements() -> None:
    with pytest.raises(ValidationError, match="width_m must use unit='m'"):
        _sample_segment(
            width_m=_sample_measurement(
                value=2.0,
                unit=MeasurementUnit.PERCENT,
                uncertainty_interval=None,
            )
        )

    with pytest.raises(ValidationError, match="slope_pct must use unit='pct'"):
        _sample_segment(
            slope_pct=_sample_measurement(
                value=2.0,
                unit=MeasurementUnit.METERS,
                uncertainty_interval=None,
            )
        )

    with pytest.raises(
        ValidationError, match="surface_rating_0_100 must use unit='rating_0_100'"
    ):
        _sample_segment(
            surface_rating_0_100=_sample_measurement(
                value=50.0,
                unit=MeasurementUnit.METERS,
                uncertainty_interval=None,
            )
        )


def test_reject_out_of_range_values_and_coordinates() -> None:
    with pytest.raises(ValidationError):
        _sample_segment(
            width_m=_sample_measurement(
                value=-0.5,
                unit=MeasurementUnit.METERS,
                uncertainty_interval=None,
            )
        )

    with pytest.raises(ValidationError, match="width_m.value must be > 0"):
        _sample_segment(
            width_m=_sample_measurement(
                value=0.0,
                unit=MeasurementUnit.METERS,
                uncertainty_interval=None,
            )
        )

    with pytest.raises(ValidationError):
        _sample_segment(length_m=0.0)

    with pytest.raises(ValidationError):
        _sample_measurement(
            value=101.0,
            unit=MeasurementUnit.RATING_0_100,
            uncertainty_interval=None,
        )

    with pytest.raises(ValidationError):
        _sample_measurement(
            value=-1.0,
            unit=MeasurementUnit.RATING_0_100,
            uncertainty_interval=None,
        )

    with pytest.raises(ValidationError):
        Evidence(
            id="EV_BAD_CONF",
            source_type=SourceType.SYNTHETIC,
            source_reference="synthetic://bad",
            license_id="CC0-1.0-SYNTHETIC",
            ingested_at=UTC_NOW,
            method="synthetic_specification",
            confidence=1.2,
            confidence_basis="Invalid > 1.0",
            status=EvidenceStatus.OBSERVED,
        )

    with pytest.raises(ValidationError, match="confidence_basis"):
        Evidence(
            id="EV_NO_BASIS",
            source_type=SourceType.SYNTHETIC,
            source_reference="synthetic://bad",
            license_id="CC0-1.0-SYNTHETIC",
            ingested_at=UTC_NOW,
            method="synthetic_specification",
            confidence=0.8,
            confidence_basis=None,
            status=EvidenceStatus.OBSERVED,
        )

    with pytest.raises(ValidationError, match="WGS84"):
        GeoJSONLineString(coordinates=[(181.0, 0.0), (0.0, 0.0)])

    with pytest.raises(ValidationError, match="WGS84"):
        GeoJSONLineString(coordinates=[(0.0, -91.0), (0.0, 0.0)])


def test_reject_invalid_uncertainty_intervals() -> None:
    with pytest.raises(ValidationError, match="lower bound"):
        _sample_measurement(
            value=1.5,
            unit=MeasurementUnit.METERS,
            uncertainty_interval=(2.0, 1.0),
        )

    with pytest.raises(ValidationError, match="must lie within uncertainty_interval"):
        _sample_measurement(
            value=1.5,
            unit=MeasurementUnit.METERS,
            uncertainty_interval=(1.6, 2.0),
        )


def test_reject_duplicate_ids_self_loops_missing_refs_and_mixed_synthetic() -> None:
    ev = _sample_evidence("EV_1")
    nodes = [
        GraphNode(id="N1", coordinates=(0.0, 0.0)),
        GraphNode(id="N2", coordinates=(0.001, 0.0)),
    ]

    with pytest.raises(ValidationError, match="self-loop"):
        _sample_segment(segment_id="SEG_LOOP", from_node="N1", to_node="N1")

    with pytest.raises(ValidationError, match="duplicate segment IDs"):
        PedestrianNetworkDataset(
            dataset_id="ds_dup_seg",
            name="Dup Seg",
            description="Duplicate segment ID test",
            dataset_mode=DatasetMode.SYNTHETIC,
            is_synthetic=True,
            attribution="Test",
            license_id="CC0-1.0-SYNTHETIC",
            created_at=UTC_NOW,
            nodes=nodes,
            evidence=[ev],
            segments=[
                _sample_segment(segment_id="SEG_DUP"),
                _sample_segment(segment_id="SEG_DUP"),
            ],
        )

    with pytest.raises(ValidationError, match="duplicate node IDs"):
        PedestrianNetworkDataset(
            dataset_id="ds_dup_node",
            name="Dup Node",
            description="Duplicate node ID test",
            dataset_mode=DatasetMode.SYNTHETIC,
            is_synthetic=True,
            attribution="Test",
            license_id="CC0-1.0-SYNTHETIC",
            created_at=UTC_NOW,
            nodes=[nodes[0], nodes[0]],
            evidence=[ev],
            segments=[_sample_segment()],
        )

    with pytest.raises(ValidationError, match="unknown to_node"):
        PedestrianNetworkDataset(
            dataset_id="ds_missing_node",
            name="Missing Node",
            description="Missing node ref test",
            dataset_mode=DatasetMode.SYNTHETIC,
            is_synthetic=True,
            attribution="Test",
            license_id="CC0-1.0-SYNTHETIC",
            created_at=UTC_NOW,
            nodes=nodes,
            evidence=[ev],
            segments=[_sample_segment(to_node="N_MISSING")],
        )

    with pytest.raises(ValidationError, match="unknown evidence IDs"):
        PedestrianNetworkDataset(
            dataset_id="ds_missing_ev",
            name="Missing Ev",
            description="Missing evidence ref test",
            dataset_mode=DatasetMode.SYNTHETIC,
            is_synthetic=True,
            attribution="Test",
            license_id="CC0-1.0-SYNTHETIC",
            created_at=UTC_NOW,
            nodes=nodes,
            evidence=[ev],
            segments=[_sample_segment(evidence_refs=["EV_UNKNOWN_REF"])],
        )

    with pytest.raises(ValidationError, match="non-synthetic evidence"):
        PedestrianNetworkDataset(
            dataset_id="ds_mixed_syn",
            name="Mixed Synthetic",
            description="Reject non-synthetic evidence inside synthetic dataset",
            dataset_mode=DatasetMode.SYNTHETIC,
            is_synthetic=True,
            attribution="Test",
            license_id="CC0-1.0-SYNTHETIC",
            created_at=UTC_NOW,
            nodes=nodes,
            evidence=[ev, _sample_evidence("EV_OSM", source_type=SourceType.OSM)],
            segments=[_sample_segment()],
        )


def test_score_and_route_contract_invariants() -> None:
    with pytest.raises(ValidationError, match="coverage_0_1 < 0.60"):
        ScoreResult(
            segment_id="SEG_1",
            profile_id="narrow_robot_v1",
            status=AssessmentStatus.UNKNOWN,
            coverage_0_1=0.59,
            score_0_100=75.0,
            hard_checks_complete=False,
            rule_version="0.1.0-exp",
            source_types=[SourceType.SYNTHETIC],
            evaluated_at=UTC_NOW,
        )

    with pytest.raises(ValidationError, match="hard_checks_complete=True"):
        ScoreResult(
            segment_id="SEG_1",
            profile_id="narrow_robot_v1",
            status=AssessmentStatus.COMPATIBLE,
            coverage_0_1=0.80,
            score_0_100=80.0,
            hard_checks_complete=False,
            rule_version="0.1.0-exp",
            source_types=[SourceType.SYNTHETIC],
            evaluated_at=UTC_NOW,
        )

    with pytest.raises(ValidationError, match="segment_ids must be empty"):
        RouteResult(
            start_node="N1",
            end_node="N2",
            profile_id="narrow_robot_v1",
            status=RouteStatus.NO_PATH,
            segment_ids=["SEG_1"],
            rule_version="0.1.0-exp",
        )

    with pytest.raises(ValidationError, match="segment_ids must be non-empty"):
        RouteResult(
            start_node="N1",
            end_node="N2",
            profile_id="narrow_robot_v1",
            status=RouteStatus.FOUND,
            segment_ids=[],
            length_m=10.0,
            cost=10.0,
            rule_version="0.1.0-exp",
        )
