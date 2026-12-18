"""Comprehensive unit tests for K-shortest Pareto routing and readiness matrix."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from robotready.core.pareto import (
    AlternativeRoutesReport,
    CandidateRouteOption,
    ProfileReadinessMatrix,
    ProfileReadinessSummary,
    compute_profile_readiness_matrix,
    find_alternative_routes,
)
from robotready.core.profiles import get_profile_by_id
from robotready.core.route import plan_route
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
    RouteMode,
    RouteStatus,
    Segment,
    SourceType,
)
from robotready.providers.geo.osm_importer import load_imported_osm_dataset
from robotready.providers.geo.synthetic import load_synthetic_dataset

UTC_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)


def _ev(ev_id: str = "EV_TEST") -> Evidence:
    return Evidence(
        id=ev_id,
        source_type=SourceType.SYNTHETIC,
        source_reference="synthetic://pareto-test",
        license_id="CC0-1.0-SYNTHETIC",
        ingested_at=UTC_NOW,
        method="synthetic_specification",
        status=EvidenceStatus.OBSERVED,
    )


def _m(
    value: float | None,
    unit: MeasurementUnit,
    *,
    interval: tuple[float, float] | None = None,
    status: EvidenceStatus = EvidenceStatus.OBSERVED,
    ev_id: str = "EV_TEST",
) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=[ev_id],
        uncertainty_interval=interval,
        method=(
            MeasurementMethod.SYNTHETIC_SPECIFICATION
            if value is not None
            else MeasurementMethod.UNMEASURED
        ),
        status=status if value is not None else EvidenceStatus.UNKNOWN,
    )


def _seg(
    seg_id: str,
    u: str,
    v: str,
    *,
    length_m: float = 100.0,
    directed: bool = False,
    width_m: float | None = 1.8,
    slope_pct: float | None = 2.0,
    step_m: float | None = 0.01,
    rating: float | None = 85.0,
    pedestrian_allowed: bool | None = True,
    hard_blocked: bool | None = False,
    surface_type: str | None = "asphalt",
    include_all_ratings: bool = True,
) -> Segment:
    rating_m = (
        _m(rating, MeasurementUnit.RATING_0_100) if rating is not None else None
    )
    return Segment(
        id=seg_id,
        name=f"Segment {seg_id}",
        from_node=u,
        to_node=v,
        geometry=GeoJSONLineString(coordinates=[(0.0, 0.0), (0.001, 0.0)]),
        length_m=length_m,
        directed=directed,
        pedestrian_allowed=pedestrian_allowed,
        hard_blocked_obstruction=hard_blocked,
        surface_type=surface_type,
        width_m=(
            _m(width_m, MeasurementUnit.METERS) if width_m is not None else None
        ),
        slope_pct=(
            _m(slope_pct, MeasurementUnit.PERCENT) if slope_pct is not None else None
        ),
        step_m=_m(step_m, MeasurementUnit.METERS) if step_m is not None else None,
        surface_rating_0_100=rating_m,
        obstacle_rating_0_100=rating_m if include_all_ratings else None,
        crossing_rating_0_100=rating_m if include_all_ratings else None,
        network_rating_0_100=rating_m if include_all_ratings else None,
        evidence_refs=["EV_TEST"],
        source_type=SourceType.SYNTHETIC,
    )


def _dataset_from_segments(
    dataset_id: str,
    node_ids: list[str],
    segments: list[Segment],
) -> PedestrianNetworkDataset:
    nodes = [
        GraphNode(id=nid, coordinates=(0.001 * i, 0.0))
        for i, nid in enumerate(node_ids)
    ]
    return PedestrianNetworkDataset(
        dataset_id=dataset_id,
        name=f"Test {dataset_id}",
        description="Synthetic Pareto unit-test dataset",
        dataset_mode=DatasetMode.SYNTHETIC,
        is_synthetic=True,
        attribution="Unit Test",
        license_id="CC0-1.0-SYNTHETIC",
        created_at=UTC_NOW,
        nodes=nodes,
        evidence=[_ev()],
        segments=segments,
    )


def test_synthetic_network_alternative_routes_and_pareto_front() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")
    wider = get_profile_by_id("wider_robot_v1")

    narrow_alt = find_alternative_routes(
        dataset, "N_HUB", "N_DEST_A", narrow, max_candidates=5
    )
    baseline = plan_route(dataset, "N_HUB", "N_DEST_A", narrow)

    assert narrow_alt.status == RouteStatus.FOUND
    assert narrow_alt.is_synthetic is True
    assert narrow_alt.dataset_id == dataset.dataset_id
    assert len(narrow_alt.candidates) == 4
    assert [c.rank for c in narrow_alt.candidates] == [1, 2, 3, 4]

    # Rank 1 must match plan_route optimal path
    c1 = narrow_alt.candidates[0]
    assert c1.segment_ids == baseline.segment_ids == ["S01", "S02", "S05"]
    assert c1.node_path == ["N_HUB", "N_WEST_1", "N_CENTER", "N_DEST_A"]
    assert c1.length_m == baseline.length_m == 454.0
    assert c1.cost == baseline.cost

    # Rank 2 trades +78 m distance for higher segment suitability score
    c2 = narrow_alt.candidates[1]
    assert c2.segment_ids == ["S01", "S02", "S07", "S08"]
    assert c2.length_m == 532.0
    assert c2.mean_segment_score is not None and c1.mean_segment_score is not None
    assert c2.mean_segment_score > c1.mean_segment_score
    assert c2.min_segment_score is not None and c1.min_segment_score is not None
    assert c2.min_segment_score > c1.min_segment_score

    # Pareto front contains short shortcut (rank 1) and higher-score boulevard (rank 2)
    assert narrow_alt.pareto_front_ranks == [1, 2]
    assert narrow_alt.candidates[0].is_pareto_optimal is True
    assert narrow_alt.candidates[1].is_pareto_optimal is True
    assert narrow_alt.candidates[2].is_pareto_optimal is False
    assert narrow_alt.candidates[3].is_pareto_optimal is False
    assert "Dominated by rank 1" in narrow_alt.candidates[2].tradeoff_note
    assert "Pareto" in narrow_alt.candidates[1].tradeoff_note

    # Costs strictly non-decreasing
    costs = [c.cost for c in narrow_alt.candidates]
    assert costs == sorted(costs)

    # Disclaimers preserved
    assert "synthetic" in narrow_alt.scope_disclaimer.lower()
    assert "hypothetical" in narrow_alt.scope_disclaimer.lower()
    assert "safety guarantee" in narrow_alt.scope_disclaimer.lower()

    # max_candidates limits output
    top2 = find_alternative_routes(
        dataset, "N_HUB", "N_DEST_A", narrow, max_candidates=2
    )
    assert len(top2.candidates) == 2
    assert top2.pareto_front_ranks == [1, 2]

    # Wider robot only has 1 strict path because S03/S04/S05/S06 are blocked
    wider_alt = find_alternative_routes(
        dataset, "N_HUB", "N_DEST_A", wider, max_candidates=5
    )
    assert wider_alt.status == RouteStatus.FOUND
    assert len(wider_alt.candidates) == 1
    assert wider_alt.candidates[0].segment_ids == ["S01", "S02", "S07", "S08"]
    assert wider_alt.pareto_front_ranks == [1]

    # JSON round-trip check
    restored = AlternativeRoutesReport.model_validate_json(
        narrow_alt.model_dump_json()
    )
    assert restored == narrow_alt


def test_directedness_and_loop_free_enumeration() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")

    # S05 is directed N_CENTER -> N_DEST_A, so reverse traversal must use S08 -> S07
    rev_alt = find_alternative_routes(
        dataset, "N_DEST_A", "N_CENTER", narrow, max_candidates=5
    )
    assert rev_alt.status == RouteStatus.FOUND
    assert len(rev_alt.candidates) == 1
    assert rev_alt.candidates[0].segment_ids == ["S08", "S07"]

    # Cyclic triangle graph: must enumerate only loop-free simple paths
    segs = [
        _seg("S_AB", "A", "B", length_m=100.0, rating=90.0),
        _seg("S_BC", "B", "C", length_m=100.0, rating=85.0),
        _seg("S_AC", "A", "C", length_m=220.0, rating=80.0),
        _seg("S_CD", "C", "D", length_m=100.0, rating=90.0),
    ]
    ds = _dataset_from_segments("ds_cycle", ["A", "B", "C", "D"], segs)
    report = find_alternative_routes(ds, "A", "D", narrow, max_candidates=10)
    assert report.status == RouteStatus.FOUND
    assert len(report.candidates) == 2
    for cand in report.candidates:
        assert len(cand.node_path) == len(set(cand.node_path))
        assert cand.has_uncertainty is False


def test_pareto_dominance_across_length_score_and_cost_tradeoffs() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")
    # Build 4 parallel-like simple routes A -> X -> D:
    # 1. Via X1: short (100 m), poor rating (20) -> high cost, low mean_score (Pareto: shortest)
    # 2. Via X2: medium (120 m), high rating (95) -> lowest cost, high mean_score (Pareto: lowest cost & better score)
    # 3. Via X3: longer (160 m), perfect rating (100) -> higher cost than X2, highest mean_score (Pareto: best score)
    # 4. Via X4: dominated (160 m), rating (70) -> worse/equal on all objectives vs X2/X3
    segs = [
        _seg("S_A1", "A", "X1", length_m=50.0, width_m=0.80, slope_pct=7.5, step_m=0.025, rating=20.0),
        _seg("S_1D", "X1", "D", length_m=50.0, width_m=0.80, slope_pct=7.5, step_m=0.025, rating=20.0),
        _seg("S_A2", "A", "X2", length_m=60.0, width_m=2.0, slope_pct=1.0, step_m=0.0, rating=95.0),
        _seg("S_2D", "X2", "D", length_m=60.0, width_m=2.0, slope_pct=1.0, step_m=0.0, rating=95.0),
        _seg("S_A3", "A", "X3", length_m=80.0, width_m=3.0, slope_pct=0.0, step_m=0.0, rating=100.0),
        _seg("S_3D", "X3", "D", length_m=80.0, width_m=3.0, slope_pct=0.0, step_m=0.0, rating=100.0),
        _seg("S_A4", "A", "X4", length_m=80.0, width_m=1.2, slope_pct=4.0, step_m=0.02, rating=60.0),
        _seg("S_4D", "X4", "D", length_m=80.0, width_m=1.2, slope_pct=4.0, step_m=0.02, rating=60.0),
    ]
    ds = _dataset_from_segments("ds_pareto_tradeoff", ["A", "X1", "X2", "X3", "X4", "D"], segs)
    report = find_alternative_routes(ds, "A", "D", narrow, max_candidates=5)

    assert report.status == RouteStatus.FOUND
    assert len(report.candidates) == 4
    # Rank 1 is lowest cost (X2), Rank 2 is X3 or X1 depending on cost
    by_mid = {c.node_path[1]: c for c in report.candidates}
    assert by_mid["X2"].rank == 1
    assert by_mid["X1"].is_pareto_optimal is True
    assert by_mid["X2"].is_pareto_optimal is True
    assert by_mid["X3"].is_pareto_optimal is True
    assert by_mid["X4"].is_pareto_optimal is False
    assert by_mid["X4"].rank not in report.pareto_front_ranks


def test_deterministic_tie_breaking_and_parallel_edge_selection() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")
    # Symmetric diamond with identical costs & lengths, inserted in reverse alpha order
    segs_order_1 = [
        _seg("S_C_1", "A", "C", length_m=100.0, rating=90.0),
        _seg("S_C_2", "C", "D", length_m=100.0, rating=90.0),
        _seg("S_B_1", "A", "B", length_m=100.0, rating=90.0),
        _seg("S_B_2", "B", "D", length_m=100.0, rating=90.0),
        # Parallel edge between A and B: S_B_0 is identical cost but lexicographically smaller ID
        _seg("S_B_0", "A", "B", length_m=100.0, rating=90.0),
    ]
    segs_order_2 = list(reversed(segs_order_1))

    ds1 = _dataset_from_segments("ds_tie_1", ["A", "C", "B", "D"], segs_order_1)
    ds2 = _dataset_from_segments("ds_tie_2", ["A", "B", "C", "D"], segs_order_2)

    rep1 = find_alternative_routes(ds1, "A", "D", narrow, max_candidates=1)
    rep2 = find_alternative_routes(ds2, "A", "D", narrow, max_candidates=1)

    assert rep1.candidates[0].segment_ids == ["S_B_0", "S_B_2"]
    assert rep2.candidates[0].segment_ids == ["S_B_0", "S_B_2"]

    both = find_alternative_routes(ds1, "A", "D", narrow, max_candidates=5)
    assert [c.segment_ids for c in both.candidates] == [
        ["S_B_0", "S_B_2"],
        ["S_B_1", "S_B_2"],
        ["S_C_1", "S_C_2"],
    ]


def test_strict_vs_exploration_mode_null_scores_and_uncertainty() -> None:
    narrow = get_profile_by_id("narrow_robot_v1")
    # Direct path A->B is UNKNOWN (null width & low soft coverage); verified detour A->C->B is longer
    segs = [
        _seg(
            "S_UNK",
            "A",
            "B",
            length_m=60.0,
            directed=True,
            width_m=None,
            slope_pct=None,
            step_m=None,
            pedestrian_allowed=None,
            hard_blocked=None,
            surface_type=None,
            rating=None,
        ),
        _seg("S_AC", "A", "C", length_m=100.0, rating=90.0),
        _seg("S_CB", "C", "B", length_m=100.0, rating=90.0),
    ]
    ds = _dataset_from_segments("ds_exp", ["A", "B", "C"], segs)

    strict_rep = find_alternative_routes(
        ds, "A", "B", narrow, max_candidates=5, mode=RouteMode.STRICT
    )
    assert strict_rep.status == RouteStatus.FOUND
    assert len(strict_rep.candidates) == 1
    assert strict_rep.candidates[0].segment_ids == ["S_AC", "S_CB"]
    assert strict_rep.candidates[0].has_uncertainty is False
    assert strict_rep.candidates[0].mean_segment_score is not None

    exp_rep = find_alternative_routes(
        ds,
        "A",
        "B",
        narrow,
        max_candidates=5,
        mode=RouteMode.EXPLORATION_UNVERIFIED,
    )
    assert exp_rep.status == RouteStatus.FOUND
    assert len(exp_rep.candidates) == 2
    assert "EXPLORATION MODE" in exp_rep.scope_disclaimer

    unk_opt = next(c for c in exp_rep.candidates if c.segment_ids == ["S_UNK"])
    assert unk_opt.length_m == 60.0
    assert unk_opt.cost == 180.0  # 60 * (1 + 2*(100 - 0)/100)
    assert unk_opt.min_segment_score is None
    assert unk_opt.mean_segment_score is None
    assert unk_opt.has_uncertainty is True
    assert unk_opt.is_pareto_optimal is True  # Shortest option
    assert "unverified" in unk_opt.tradeoff_note.lower()

    verified_opt = next(
        c for c in exp_rep.candidates if c.segment_ids == ["S_AC", "S_CB"]
    )
    assert verified_opt.is_pareto_optimal is True  # Verified score > 0 vs null
    assert exp_rep.pareto_front_ranks == [1, 2]


def test_no_path_and_invalid_input_handling() -> None:
    dataset = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1")

    blocked_spur = find_alternative_routes(dataset, "N_HUB", "N_ISOLATED_1", narrow)
    assert blocked_spur.status == RouteStatus.NO_PATH
    assert blocked_spur.candidates == []
    assert blocked_spur.pareto_front_ranks == []

    island = find_alternative_routes(dataset, "N_HUB", "N_ISLAND_2", narrow)
    assert island.status == RouteStatus.NO_PATH
    assert island.candidates == []
    assert island.pareto_front_ranks == []

    for bad_start, bad_end, k in [
        ("MISSING", "N_DEST_A", 5),
        ("N_HUB", "MISSING", 5),
        ("", "N_DEST_A", 5),
        ("N_HUB", "N_HUB", 5),
        ("N_HUB", "N_DEST_A", 0),
    ]:
        bad = find_alternative_routes(
            dataset, bad_start, bad_end, narrow, max_candidates=k
        )
        assert bad.status == RouteStatus.INVALID_INPUT
        assert bad.candidates == []
        assert bad.pareto_front_ranks == []

    with pytest.raises(ValidationError):
        CandidateRouteOption(
            rank=1,
            segment_ids=["S01"],
            node_path=["N_HUB", "N_WEST_1"],
            length_m=100.0,
            cost=120.0,
            min_segment_score=90.0,
            mean_segment_score=90.0,
            has_uncertainty=False,
            is_pareto_optimal=True,
            tradeoff_note="ok",
            unexpected_extra="forbid",  # type: ignore[call-arg]
        )


def test_compute_profile_readiness_matrix_synthetic_and_osm() -> None:
    dataset = load_synthetic_dataset()
    matrix = compute_profile_readiness_matrix(dataset)

    assert matrix.dataset_id == "synthetic_urban_grid_v0_1"
    assert matrix.is_synthetic is True
    assert matrix.profile_ids == ["narrow_robot_v1", "wider_robot_v1"]
    assert len(matrix.summaries) == 2
    assert len(matrix.segment_matrix) == 11

    by_profile: dict[str, ProfileReadinessSummary] = {
        s.profile_id: s for s in matrix.summaries
    }
    narrow_sum = by_profile["narrow_robot_v1"]
    wider_sum = by_profile["wider_robot_v1"]

    assert narrow_sum.total_segments == 11
    assert narrow_sum.compatible_count == 9
    assert narrow_sum.blocked_count == 1
    assert narrow_sum.unknown_count == 1
    assert narrow_sum.total_length_m == 1543.0
    assert narrow_sum.compatible_length_m == 1230.0
    assert narrow_sum.compatible_length_pct == round(100.0 * 1230.0 / 1543.0, 2)
    assert narrow_sum.mean_score_0_100 is not None
    assert narrow_sum.mean_coverage_0_1 == round((10.0 + 0.2) / 11.0, 4)

    assert wider_sum.total_segments == 11
    assert wider_sum.compatible_count == 5
    assert wider_sum.blocked_count == 5
    assert wider_sum.unknown_count == 1
    assert wider_sum.total_length_m == 1543.0
    assert wider_sum.compatible_length_m == 643.0
    assert wider_sum.compatible_length_pct == round(100.0 * 643.0 / 1543.0, 2)
    assert wider_sum.mean_score_0_100 is not None
    assert narrow_sum.mean_score_0_100 > wider_sum.mean_score_0_100

    rows_by_id = {row.segment_id: row for row in matrix.segment_matrix}
    assert rows_by_id["S05"].statuses_by_profile == {
        "narrow_robot_v1": AssessmentStatus.COMPATIBLE,
        "wider_robot_v1": AssessmentStatus.BLOCKED,
    }
    assert set(rows_by_id["S05"].cells_by_profile["wider_robot_v1"].blocking_criteria) == {
        "clear_width",
        "max_slope",
        "network_requirement",
    }
    assert rows_by_id["S10"].statuses_by_profile == {
        "narrow_robot_v1": AssessmentStatus.UNKNOWN,
        "wider_robot_v1": AssessmentStatus.UNKNOWN,
    }
    assert rows_by_id["S10"].scores_by_profile == {
        "narrow_robot_v1": None,
        "wider_robot_v1": None,
    }

    # JSON round-trip check
    assert (
        ProfileReadinessMatrix.model_validate_json(matrix.model_dump_json())
        == matrix
    )

    # Real OSM dataset preserves null mean_score_0_100 and non-synthetic flag
    osm_ds = load_imported_osm_dataset()
    if osm_ds is not None:
        osm_matrix = compute_profile_readiness_matrix(osm_ds)
        assert osm_matrix.is_synthetic is False
        assert osm_matrix.license_id == "ODbL-1.0"
        for summary in osm_matrix.summaries:
            assert summary.compatible_count == 0
            assert summary.compatible_length_m == 0.0
            assert summary.mean_score_0_100 is None


def test_readiness_matrix_custom_profiles_and_validation() -> None:
    dataset = load_synthetic_dataset()
    custom = RobotProfile(
        id="custom_micro_v1",
        name="Custom Micro Test Profile",
        width_m=0.40,
        clearance_margin_m=0.05,
        max_abs_slope_pct=15.0,
        max_step_m=0.15,
        require_network=False,
        incompatible_surfaces=["stairs"],
        source_type=ProfileSourceType.DOCUMENTED,
        provenance="Custom unit test profile",
    )
    matrix = compute_profile_readiness_matrix(dataset, profiles=[custom])
    assert matrix.profile_ids == ["custom_micro_v1"]
    assert len(matrix.summaries) == 1
    assert matrix.summaries[0].profile_source_type == ProfileSourceType.DOCUMENTED
    # S09 still blocked due to pedestrian_allowed=False and hard_blocked_obstruction=True
    assert matrix.summaries[0].blocked_count == 1
    assert matrix.summaries[0].compatible_count == 9
    assert matrix.summaries[0].unknown_count == 1

    with pytest.raises(ValueError, match="empty"):
        compute_profile_readiness_matrix(dataset, profiles=[])

    with pytest.raises(ValueError, match="duplicate"):
        compute_profile_readiness_matrix(dataset, profiles=[custom, custom])


def test_parallel_arc_identity_and_energy():
    ds = load_synthetic_dataset()
    first = ds.segments[0]
    ds.segments.append(first.model_copy(update={"id": "X", "length_m": 30}))
    profile = get_profile_by_id("narrow_robot_v1")
    for a, b in ((first.from_node, first.to_node), (first.to_node, first.from_node)):
        result = find_alternative_routes(ds, a, b, profile, wh_per_km=10)
        assert {tuple(c.segment_ids) for c in result.candidates} >= {("X",), (first.id,)}
        best = result.candidates[0]
        assert best.node_path == [a, b] and best.bottleneck_ids == ["X"]
        assert best.estimated_wh == .3
        assert plan_route(ds, a, b, profile).segment_ids == ["X"]


def test_exposure_penalty_changes_search_before_truncation():
    short = _seg("short", "A", "B", length_m=100, rating=95)
    short.direction_uncertain = True
    ds = _dataset_from_segments("exposure", ["A", "B"], [
        short, _seg("detour", "A", "B", length_m=130, rating=95),
        _seg("blocked", "A", "B", length_m=10, hard_blocked=True)])
    p = get_profile_by_id("narrow_robot_v1")
    baseline = find_alternative_routes(ds, "A", "B", p, max_candidates=1)
    assert baseline.candidates[0].uncertain_m == 100
    assert baseline.candidates[0].unverified_m == 0
    conservative = find_alternative_routes(ds, "A", "B", p, max_candidates=1, uncertainty_penalty=1)
    assert conservative.shortest_eligible_m == 100
    candidate = conservative.candidates[0]
    assert candidate.segment_ids == ["detour"]
    assert candidate.detour_m == 30 and candidate.uncertain_m == 0
    both = find_alternative_routes(ds, "A", "B", p, uncertainty_penalty=1)
    assert both.pareto_front_ranks == [1, 2]
    assert both.candidates[1].uncertain_ids == ["short"]


def test_distance_ranking_respects_hard_gates_and_counts_exposure_once():
    ds = _dataset_from_segments("exposure", ["A", "B"], [
        _seg("unknown", "A", "B", length_m=55, width_m=None),
        _seg("eligible", "A", "B", length_m=100, rating=95)])
    p = get_profile_by_id("narrow_robot_v1")
    strict = find_alternative_routes(ds, "A", "B", p, ranking="distance")
    assert strict.shortest_eligible_m == 100
    exploration = find_alternative_routes(ds, "A", "B", p, ranking="distance",
                                          mode=RouteMode.EXPLORATION_UNVERIFIED)
    first = exploration.candidates[0]
    assert first.uncertain_m == first.unverified_m == first.search_cost == 55
    assert first.cost == 165
    assert first.unverified_ids == ["unknown"]


def test_gap_planning_prefers_fewer_constraints_and_never_uses_blocked():
    from robotready.core.gaps import diagnose
    p = get_profile_by_id("narrow_robot_v1")
    ds = _dataset_from_segments("gaps", ["A", "B", "C"], [
        _seg("short", "A", "B", length_m=15, width_m=None, step_m=None, directed=True),
        _seg("survey", "A", "B", length_m=60, width_m=None, directed=True),
        _seg("barrier", "A", "B", length_m=1, hard_blocked=True, directed=True),
        _seg("blocked", "B", "C", hard_blocked=True, directed=True)])
    r = diagnose(ds, p, "A", "B")
    assert r.diagnosis == "missing_evidence"
    assert [g.segment_id for g in r.gaps] == ["survey"]
    assert r.gaps[0].unresolved_checks == ["clear_width"]
    assert diagnose(ds, p, "A", "C").diagnosis == "blocked"
    assert diagnose(ds, p, "B", "A").diagnosis == "disconnected"
    assert plan_route(ds, "A", "B", p).status == "no_path"


def test_gap_coverage_and_strict_detour():
    from robotready.core.gaps import diagnose
    p = get_profile_by_id("narrow_robot_v1")
    ds = _dataset_from_segments("gaps", ["A", "B"], [
        _seg("low", "A", "B", length_m=5, rating=None)])
    r = diagnose(ds, p, "A", "B")
    assert r.gaps[0].unresolved_checks == ["score_coverage"]
    assert "surface_quality" in r.gaps[0].missing_soft_inputs
    ds.segments.append(_seg("long", "A", "B", length_m=800))
    assert diagnose(ds, p, "A", "B").diagnosis == "strict_connected"
    with pytest.raises(ValueError):
        diagnose(ds, p, "A", "A")


@pytest.mark.parametrize("ranking", ["risk", "coverage"])
def test_deficit_search_reuses_hard_gates(ranking):
    p = get_profile_by_id("narrow_robot_v1")
    ds = _dataset_from_segments("policy", ["A", "B"], [
        _seg("missing", "A", "B", length_m=20, width_m=None),
        _seg("blocked", "A", "B", length_m=1, hard_blocked=True),
        _seg("partial", "A", "B", length_m=90, include_all_ratings=False),
        _seg("full", "A", "B", length_m=100, rating=100, slope_pct=0)])
    strict = find_alternative_routes(ds, "A", "B", p, ranking=ranking)
    assert strict.candidates[0].segment_ids == ["full"]
    assert all(c.segment_ids[0] not in {"missing", "blocked"} for c in strict.candidates)
    exploration = find_alternative_routes(ds, "A", "B", p, ranking=ranking,
                                          max_candidates=4, mode=RouteMode.EXPLORATION_UNVERIFIED)
    assert all(c.segment_ids != ["blocked"] for c in exploration.candidates)
    unknown = next(c for c in exploration.candidates if c.segment_ids == ["missing"])
    assert unknown.unverified_m == 20 and unknown.search_cost == pytest.approx(20)
