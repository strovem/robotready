"""Deterministic graph routing solver for RobotReady (Milestone M1).

Strict mode (default) admits only compatible segments with non-null soft scores.
No route is returned when the graph is disconnected or blocked for the chosen
robot profile. Modelled planning output only — never a safety/legal guarantee.
"""

from __future__ import annotations

from collections.abc import Mapping

import networkx as nx

from robotready.core.score import RULE_VERSION, evaluate_segment
from robotready.models import (
    AssessmentStatus,
    ExcludedSegmentSummary,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
    RouteMode,
    RouteResult,
    RouteStatus,
    ScoreResult,
)


def compute_edge_cost(length_m: float, score_0_100: float) -> float:
    """Positive routing cost penalizing lower suitability scores.

    Formula from DATA_CONTRACT.md v0.1:
        cost = length_m * (1 + 2 * (100 - score) / 100)
    """
    if length_m <= 0.0:
        raise ValueError("length_m must be > 0")
    if not (0.0 <= score_0_100 <= 100.0):
        raise ValueError("score_0_100 must lie within [0, 100]")
    return round(length_m * (1.0 + 2.0 * (100.0 - score_0_100) / 100.0), 4)


def evaluate_dataset_segments(
    dataset: PedestrianNetworkDataset,
    profile: RobotProfile,
) -> dict[str, ScoreResult]:
    """Evaluate every segment in a dataset against a RobotProfile."""
    evidence_by_id = {ev.id: ev for ev in dataset.evidence}
    return {
        seg.id: evaluate_segment(seg, profile, evidence_by_id=evidence_by_id)
        for seg in dataset.segments
    }


def _summarize_issues(score_result: ScoreResult) -> str:
    hard_reasons = [
        f"{issue.criterion}: {issue.reason}"
        for issue in score_result.issues
        if issue.is_hard_check and issue.status != AssessmentStatus.COMPATIBLE
    ]
    if hard_reasons:
        return "; ".join(hard_reasons)
    if score_result.score_0_100 is None:
        return (
            f"coverage_0_1={score_result.coverage_0_1:.2f} < 0.60 "
            "(null score disallowed in strict routing)"
        )
    return score_result.status.value


def _base_warnings(
    dataset: PedestrianNetworkDataset,
    profile: RobotProfile,
    mode: RouteMode,
) -> list[str]:
    warnings: list[str] = []
    if dataset.is_synthetic:
        warnings.append(
            "Synthetic test dataset (non-real geometry/evidence); for software verification only."
        )
    if profile.source_type == ProfileSourceType.HYPOTHETICAL:
        warnings.append(
            "Robot limits are hypothetical demo parameters, not verified manufacturer specifications."
        )
    if mode == RouteMode.EXPLORATION_UNVERIFIED:
        warnings.append(
            "EXPLORATION MODE: unverified/unknown segments were permitted with conservative fallback cost; route is NOT verified for passage."
        )
    return warnings


def plan_route(
    dataset: PedestrianNetworkDataset,
    start_node: str,
    end_node: str,
    profile: RobotProfile,
    mode: RouteMode = RouteMode.STRICT,
    *,
    assessments: Mapping[str, ScoreResult] | None = None,
) -> RouteResult:
    """Solve a modelled pedestrian route for a specific RobotProfile."""
    node_ids = {node.id for node in dataset.nodes}
    warnings = _base_warnings(dataset, profile, mode)

    if start_node not in node_ids:
        reason = f"Unknown start_node '{start_node}'."
        return RouteResult(
            start_node=start_node,
            end_node=end_node,
            profile_id=profile.id,
            mode=mode,
            status=RouteStatus.INVALID_INPUT,
            segment_ids=[],
            warnings=[*warnings, reason],
            explanation=reason,
            rule_version=RULE_VERSION,
        )

    if end_node not in node_ids:
        reason = f"Unknown end_node '{end_node}'."
        return RouteResult(
            start_node=start_node,
            end_node=end_node,
            profile_id=profile.id,
            mode=mode,
            status=RouteStatus.INVALID_INPUT,
            segment_ids=[],
            warnings=[*warnings, reason],
            explanation=reason,
            rule_version=RULE_VERSION,
        )

    if start_node == end_node:
        reason = f"start_node and end_node must differ (received '{start_node}')."
        return RouteResult(
            start_node=start_node,
            end_node=end_node,
            profile_id=profile.id,
            mode=mode,
            status=RouteStatus.INVALID_INPUT,
            segment_ids=[],
            warnings=[*warnings, reason],
            explanation=reason,
            rule_version=RULE_VERSION,
        )

    score_map = (
        dict(assessments)
        if assessments is not None
        else evaluate_dataset_segments(dataset, profile)
    )

    blocked_ids: list[str] = []
    unknown_ids: list[str] = []
    reasons_by_segment: dict[str, str] = {}

    routing_graph = nx.DiGraph()
    for node_id in node_ids:
        routing_graph.add_node(node_id)

    def _add_candidate_edge(
        u: str,
        v: str,
        segment_id: str,
        length_m: float,
        cost: float,
        score_res: ScoreResult,
        unverified: bool,
    ) -> None:
        existing = routing_graph.get_edge_data(u, v)
        if existing is not None:
            if (cost, segment_id) >= (existing["cost"], existing["segment_id"]):
                return
        routing_graph.add_edge(
            u,
            v,
            segment_id=segment_id,
            length_m=length_m,
            cost=cost,
            score_result=score_res,
            unverified=unverified,
        )

    for seg in dataset.segments:
        res = score_map[seg.id]
        if res.status == AssessmentStatus.BLOCKED:
            blocked_ids.append(seg.id)
            reasons_by_segment[seg.id] = _summarize_issues(res)
            continue

        if res.status == AssessmentStatus.UNKNOWN:
            unknown_ids.append(seg.id)
            reasons_by_segment[seg.id] = _summarize_issues(res)
            if mode != RouteMode.EXPLORATION_UNVERIFIED:
                continue
            fallback_score = 0.0
            edge_cost = compute_edge_cost(seg.length_m, fallback_score)
            unverified = True
        elif res.score_0_100 is None:
            unknown_ids.append(seg.id)
            reasons_by_segment[seg.id] = (
                f"coverage_0_1={res.coverage_0_1:.2f} < 0.60 "
                "(null score disallowed in strict routing)"
            )
            if mode != RouteMode.EXPLORATION_UNVERIFIED:
                continue
            fallback_score = 0.0
            edge_cost = compute_edge_cost(seg.length_m, fallback_score)
            unverified = True
        else:
            edge_cost = compute_edge_cost(seg.length_m, res.score_0_100)
            unverified = False

        _add_candidate_edge(
            seg.from_node, seg.to_node, seg.id, seg.length_m, edge_cost, res, unverified
        )
        if not seg.directed:
            _add_candidate_edge(
                seg.to_node,
                seg.from_node,
                seg.id,
                seg.length_m,
                edge_cost,
                res,
                unverified,
            )

    exclusion_summary = ExcludedSegmentSummary(
        blocked_segment_ids=blocked_ids,
        unknown_segment_ids=unknown_ids,
        reasons_by_segment=reasons_by_segment,
    )

    try:
        node_path = nx.dijkstra_path(
            routing_graph, source=start_node, target=end_node, weight="cost"
        )
    except nx.NetworkXNoPath:
        explanation = (
            f"No eligible path from '{start_node}' to '{end_node}' for profile "
            f"'{profile.id}' under mode '{mode.value}'. Excluded {len(blocked_ids)} "
            f"blocked segment(s) and {len(unknown_ids)} unknown/insufficient-coverage segment(s)."
        )
        return RouteResult(
            start_node=start_node,
            end_node=end_node,
            profile_id=profile.id,
            mode=mode,
            status=RouteStatus.NO_PATH,
            segment_ids=[],
            length_m=None,
            cost=None,
            warnings=warnings,
            exclusion_summary=exclusion_summary,
            explanation=explanation,
            rule_version=RULE_VERSION,
        )

    chosen_segment_ids: list[str] = []
    total_length_m = 0.0
    total_cost = 0.0
    partial_segs: list[str] = []
    uncertain_segs: list[str] = []
    unverified_segs: list[str] = []

    seg_by_id = {seg.id: seg for seg in dataset.segments}
    for u, v in zip(node_path, node_path[1:]):
        edge = routing_graph[u][v]
        seg_id = edge["segment_id"]
        chosen_segment_ids.append(seg_id)
        total_length_m += edge["length_m"]
        total_cost += edge["cost"]
        res = edge["score_result"]
        if res.is_partial_coverage:
            partial_segs.append(seg_id)
        if res.uncertainty_exposed or seg_by_id[seg_id].direction_uncertain:
            uncertain_segs.append(seg_id)
        if edge["unverified"]:
            unverified_segs.append(seg_id)

    if partial_segs:
        warnings.append(
            f"Route includes partial-coverage segment(s) (< 100% soft criteria known): {partial_segs}."
        )
    if uncertain_segs:
        warnings.append(
            f"Route includes segment(s) carrying measurement or direction uncertainty: {uncertain_segs}."
        )
    if unverified_segs:
        warnings.append(
            f"Route relies on UNVERIFIED segment(s) in exploration mode: {unverified_segs}."
        )

    total_length_m = round(total_length_m, 4)
    total_cost = round(total_cost, 4)

    explanation = (
        f"Selected path {' -> '.join(node_path)} via segments {chosen_segment_ids} "
        f"(total length={total_length_m:.1f} m, modelled cost={total_cost:.2f}) for profile "
        f"'{profile.id}' under '{mode.value}' mode. Excluded {len(blocked_ids)} blocked and "
        f"{len(unknown_ids)} unknown/null-score segment(s)."
    )

    return RouteResult(
        start_node=start_node,
        end_node=end_node,
        profile_id=profile.id,
        mode=mode,
        status=RouteStatus.FOUND,
        segment_ids=chosen_segment_ids,
        length_m=total_length_m,
        cost=total_cost,
        warnings=warnings,
        exclusion_summary=exclusion_summary,
        explanation=explanation,
        rule_version=RULE_VERSION,
    )
