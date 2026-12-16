"""Edge-case tests for deterministic graph routing and CLI demo (Milestone M1)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from robotready import cli
from robotready.core.profiles import get_profile_by_id
from robotready.core.route import compute_edge_cost, plan_route
from robotready.models import (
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
from robotready.providers.geo.synthetic import load_synthetic_dataset

UTC_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)


def test_compute_edge_cost_positive_and_penalizes_lower_scores() -> None:
    assert compute_edge_cost(100.0, 100.0) == 100.0
    assert compute_edge_cost(100.0, 50.0) == 200.0
    assert compute_edge_cost(100.0, 0.0) == 300.0


def test_profile_rerouting_on_synthetic_network() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    wider = get_profile_by_id("wider_robot_v1")

    narrow_route = plan_route(dataset, "N_HUB", "N_DEST_A", narrow)
    wider_route = plan_route(dataset, "N_HUB", "N_DEST_A", wider)

    assert narrow_route.status == RouteStatus.FOUND
    assert narrow_route.segment_ids == ["S01", "S02", "S05"]
    assert narrow_route.length_m == 454.0
    assert "S09" in narrow_route.exclusion_summary.blocked_segment_ids
    assert "S10" in narrow_route.exclusion_summary.unknown_segment_ids

    assert wider_route.status == RouteStatus.FOUND
    assert wider_route.segment_ids == ["S01", "S02", "S07", "S08"]
    assert wider_route.length_m == 532.0
    assert "S05" in wider_route.exclusion_summary.blocked_segment_ids
    assert "S09" in wider_route.exclusion_summary.blocked_segment_ids
    assert "S10" in wider_route.exclusion_summary.unknown_segment_ids
    assert any("hypothetical" in w.lower() for w in wider_route.warnings)
    assert any("synthetic" in w.lower() for w in wider_route.warnings)


def test_profile_comparison_found_vs_no_path() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    wider = get_profile_by_id("wider_robot_v1")

    narrow_bypass = plan_route(dataset, "N_HUB", "N_BYPASS_1", narrow)
    wider_bypass = plan_route(dataset, "N_HUB", "N_BYPASS_1", wider)

    assert narrow_bypass.status == RouteStatus.FOUND
    assert narrow_bypass.segment_ids == ["S01", "S02", "S06"]
    assert wider_bypass.status == RouteStatus.NO_PATH
    assert wider_bypass.segment_ids == []


def test_no_path_for_blocked_spur_and_disconnected_island() -> None:
    dataset = load_synthetic_dataset()
    for profile_id in ("narrow_robot_v1", "wider_robot_v1"):
        profile = get_profile_by_id(profile_id)

        spur_res = plan_route(dataset, "N_HUB", "N_ISOLATED_1", profile)
        assert spur_res.status == RouteStatus.NO_PATH
        assert spur_res.segment_ids == []
        assert "S09" in spur_res.exclusion_summary.blocked_segment_ids

        island_res = plan_route(dataset, "N_HUB", "N_ISLAND_2", profile)
        assert island_res.status == RouteStatus.NO_PATH
        assert island_res.segment_ids == []


def test_directed_edge_not_traversed_in_reverse() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")

    # S05 is directed N_CENTER -> N_DEST_A, so N_DEST_A -> N_CENTER must use S08 -> S07
    rev_route = plan_route(dataset, "N_DEST_A", "N_CENTER", narrow)
    assert rev_route.status == RouteStatus.FOUND
    assert rev_route.segment_ids == ["S08", "S07"]


def test_strict_disallows_null_score_and_exploration_mode_flags_unverified() -> None:
    ev = Evidence(
        id="EV_PARTIAL",
        source_type=SourceType.SYNTHETIC,
        source_reference="synthetic://partial-test",
        license_id="CC0-1.0-SYNTHETIC",
        ingested_at=UTC_NOW,
        method="synthetic_specification",
        status=EvidenceStatus.OBSERVED,
    )
    # Hard checks pass, but only width (25) + slope (15) = 40% (< 60%) soft coverage -> score_0_100=None
    low_cov_seg = Segment(
        id="S_LOW_COV",
        from_node="A",
        to_node="B",
        geometry=GeoJSONLineString(coordinates=[(0.0, 0.0), (0.001, 0.0)]),
        length_m=100.0,
        directed=False,
        pedestrian_allowed=True,
        hard_blocked_obstruction=False,
        surface_type="asphalt",
        width_m=Measurement(
            value=1.5,
            unit=MeasurementUnit.METERS,
            evidence_ids=["EV_PARTIAL"],
            method=MeasurementMethod.SYNTHETIC_SPECIFICATION,
            status=EvidenceStatus.OBSERVED,
        ),
        slope_pct=Measurement(
            value=2.0,
            unit=MeasurementUnit.PERCENT,
            evidence_ids=["EV_PARTIAL"],
            method=MeasurementMethod.SYNTHETIC_SPECIFICATION,
            status=EvidenceStatus.OBSERVED,
        ),
        step_m=Measurement(
            value=0.01,
            unit=MeasurementUnit.METERS,
            evidence_ids=["EV_PARTIAL"],
            method=MeasurementMethod.SYNTHETIC_SPECIFICATION,
            status=EvidenceStatus.OBSERVED,
        ),
        evidence_refs=["EV_PARTIAL"],
        source_type=SourceType.SYNTHETIC,
    )
    ds = PedestrianNetworkDataset(
        dataset_id="ds_low_cov",
        name="Low Coverage Test",
        description="Test strict null-score exclusion",
        dataset_mode=DatasetMode.SYNTHETIC,
        is_synthetic=True,
        attribution="Test",
        license_id="CC0-1.0-SYNTHETIC",
        created_at=UTC_NOW,
        nodes=[
            GraphNode(id="A", coordinates=(0.0, 0.0)),
            GraphNode(id="B", coordinates=(0.001, 0.0)),
        ],
        evidence=[ev],
        segments=[low_cov_seg],
    )
    narrow = get_profile_by_id("narrow_robot_v1")

    strict_res = plan_route(ds, "A", "B", narrow, mode=RouteMode.STRICT)
    assert strict_res.status == RouteStatus.NO_PATH
    assert "S_LOW_COV" in strict_res.exclusion_summary.unknown_segment_ids

    exp_res = plan_route(ds, "A", "B", narrow, mode=RouteMode.EXPLORATION_UNVERIFIED)
    assert exp_res.status == RouteStatus.FOUND
    assert exp_res.segment_ids == ["S_LOW_COV"]
    assert exp_res.cost == 300.0
    assert any("UNVERIFIED" in w for w in exp_res.warnings)


def test_invalid_route_inputs() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")

    bad_start = plan_route(dataset, "MISSING", "N_DEST_A", narrow)
    assert bad_start.status == RouteStatus.INVALID_INPUT
    assert bad_start.segment_ids == []

    bad_end = plan_route(dataset, "N_HUB", "MISSING", narrow)
    assert bad_end.status == RouteStatus.INVALID_INPUT
    assert bad_end.segment_ids == []

    same_node = plan_route(dataset, "N_HUB", "N_HUB", narrow)
    assert same_node.status == RouteStatus.INVALID_INPUT
    assert same_node.segment_ids == []


def test_cli_demo_text_and_json_outputs(capsys) -> None:
    exit_code = cli.main(["--format", "text"])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "SYNTHETIC" in captured.out
    assert "HYPOTHETICAL" in captured.out
    assert "narrow_robot_v1" in captured.out
    assert "wider_robot_v1" in captured.out
    assert "['S01', 'S02', 'S05']" in captured.out
    assert "['S01', 'S02', 'S07', 'S08']" in captured.out

    exit_code_json = cli.main(["--format", "json"])
    assert exit_code_json == 0
    json_out = capsys.readouterr().out
    parsed = json.loads(json_out)
    assert parsed["dataset"]["is_synthetic"] is True
    assert parsed["routes"]["narrow_robot_v1"][0]["result"]["segment_ids"] == [
        "S01",
        "S02",
        "S05",
    ]
    assert parsed["routes"]["wider_robot_v1"][0]["result"]["segment_ids"] == [
        "S01",
        "S02",
        "S07",
        "S08",
    ]
