"""K-shortest alternative route enumeration, Pareto trade-offs, and multi-profile readiness matrix.

Pure deterministic analysis built directly on `score` and `route` rules without
any AI, network calls, or mutating inputs. All outputs preserve synthetic vs
real dataset flags, hypothetical robot profile disclaimers, and null unknowns.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import networkx as nx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from robotready.core.energy import EnergyEstimate, EnergyScenario, estimate
from robotready.core.profiles import get_default_profiles
from robotready.core.route import compute_edge_cost, evaluate_dataset_segments
from robotready.core.score import RULE_VERSION
from robotready.models import (
    AssessmentStatus,
    DatasetMode,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
    RouteMode,
    RouteStatus,
    ScoreResult,
    SourceType,
)

__all__ = [
    "CandidateRouteOption",
    "AlternativeRoutesReport",
    "SegmentProfileAssessmentCell",
    "SegmentCompatibilityRow",
    "ProfileReadinessSummary",
    "ProfileReadinessMatrix",
    "find_alternative_routes",
    "compute_profile_readiness_matrix",
]

_MAX_TIE_LOOKAHEAD = 16


class CandidateRouteOption(BaseModel):
    """Single loop-free candidate route with quality metrics and Pareto status."""

    model_config = ConfigDict(extra="forbid")

    uncertain_ids: list[str] = Field(default_factory=list)
    uncertain_m: float = Field(default=0, ge=0)
    unverified_m: float = Field(default=0, ge=0)
    detour_m: float = Field(default=0, ge=0)
    search_cost: float | None = None
    bottleneck_ids: list[str] = Field(default_factory=list)
    unverified_ids: list[str] = Field(default_factory=list)
    energy: EnergyEstimate | None = None
    estimated_wh: float | None = Field(default=None, ge=0)
    rank: int = Field(ge=1)
    segment_ids: list[str] = Field(min_length=1)
    node_path: list[str] = Field(min_length=2)
    length_m: float = Field(gt=0.0)
    cost: float = Field(gt=0.0)
    min_segment_score: float | None = Field(default=None, ge=0.0, le=100.0)
    mean_segment_score: float | None = Field(default=None, ge=0.0, le=100.0)
    has_uncertainty: bool
    is_pareto_optimal: bool
    tradeoff_note: str = Field(min_length=1)


class AlternativeRoutesReport(BaseModel):
    """Ranked alternative routes and Pareto trade-off summary for an O-D pair."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    is_synthetic: bool
    start_node: str
    end_node: str
    profile_id: str = Field(min_length=1)
    mode: RouteMode = RouteMode.STRICT
    status: RouteStatus
    ranking: Literal["balanced", "distance", "risk", "coverage"] = "balanced"
    uncertainty_penalty: float = Field(default=0, ge=0, le=100)
    shortest_eligible_m: float | None = None
    candidates: list[CandidateRouteOption] = Field(default_factory=list)
    pareto_front_ranks: list[int] = Field(default_factory=list)
    scope_disclaimer: str = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_report_consistency(self) -> "AlternativeRoutesReport":
        if self.status == RouteStatus.FOUND:
            if not self.candidates:
                raise ValueError("candidates must be non-empty when status='found'")
            expected_ranks = list(range(1, len(self.candidates) + 1))
            actual_ranks = [c.rank for c in self.candidates]
            if actual_ranks != expected_ranks:
                raise ValueError(
                    f"candidate ranks must be sequential 1..{len(self.candidates)}, got {actual_ranks}"
                )
            expected_front = [c.rank for c in self.candidates if c.is_pareto_optimal]
            if self.pareto_front_ranks != expected_front:
                raise ValueError(
                    "pareto_front_ranks must match ranks of candidates with is_pareto_optimal=True"
                )
            if not self.pareto_front_ranks:
                raise ValueError(
                    "pareto_front_ranks must be non-empty when status='found'"
                )
        else:
            if self.candidates:
                raise ValueError(
                    f"candidates must be empty when status='{self.status.value}'"
                )
            if self.pareto_front_ranks:
                raise ValueError(
                    f"pareto_front_ranks must be empty when status='{self.status.value}'"
                )
        return self


class SegmentProfileAssessmentCell(BaseModel):
    """Per-segment assessment summary cell under a specific robot profile."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(min_length=1)
    status: AssessmentStatus
    score_0_100: float | None = Field(default=None, ge=0.0, le=100.0)
    coverage_0_1: float = Field(ge=0.0, le=1.0)
    hard_checks_complete: bool
    uncertainty_exposed: bool
    blocking_criteria: list[str] = Field(default_factory=list)
    unknown_criteria: list[str] = Field(default_factory=list)


class SegmentCompatibilityRow(BaseModel):
    """Cross-profile compatibility row for a single pedestrian network segment."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1)
    segment_name: str | None = None
    from_node: str = Field(min_length=1)
    to_node: str = Field(min_length=1)
    length_m: float = Field(gt=0.0)
    directed: bool
    source_type: SourceType
    statuses_by_profile: dict[str, AssessmentStatus]
    scores_by_profile: dict[str, float | None]
    cells_by_profile: dict[str, SegmentProfileAssessmentCell]


class ProfileReadinessSummary(BaseModel):
    """Aggregated network readiness KPIs for a single robot profile."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(min_length=1)
    profile_name: str = Field(min_length=1)
    profile_source_type: ProfileSourceType
    total_segments: int = Field(ge=0)
    compatible_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)
    unknown_count: int = Field(ge=0)
    compatible_length_m: float = Field(ge=0.0)
    total_length_m: float = Field(ge=0.0)
    compatible_length_pct: float = Field(ge=0.0, le=100.0)
    mean_score_0_100: float | None = Field(default=None, ge=0.0, le=100.0)
    mean_coverage_0_1: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_counts(self) -> "ProfileReadinessSummary":
        count_sum = self.compatible_count + self.blocked_count + self.unknown_count
        if count_sum != self.total_segments:
            raise ValueError(
                f"status counts sum ({count_sum}) must equal total_segments ({self.total_segments})"
            )
        return self


class ProfileReadinessMatrix(BaseModel):
    """Multi-profile readiness summary and per-segment compatibility matrix."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    dataset_mode: DatasetMode
    is_synthetic: bool
    attribution: str = Field(min_length=1)
    license_id: str = Field(min_length=1)
    profile_ids: list[str] = Field(min_length=1)
    summaries: list[ProfileReadinessSummary] = Field(min_length=1)
    segment_matrix: list[SegmentCompatibilityRow] = Field(min_length=1)
    rule_version: str = Field(min_length=1)
    scope_disclaimer: str = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_matrix_consistency(self) -> "ProfileReadinessMatrix":
        summary_ids = [s.profile_id for s in self.summaries]
        if summary_ids != self.profile_ids:
            raise ValueError("summaries profile_ids must match top-level profile_ids")
        expected_set = set(self.profile_ids)
        for row in self.segment_matrix:
            if set(row.statuses_by_profile.keys()) != expected_set:
                raise ValueError(
                    f"Segment '{row.segment_id}' statuses_by_profile keys mismatch profile_ids"
                )
            if set(row.scores_by_profile.keys()) != expected_set:
                raise ValueError(
                    f"Segment '{row.segment_id}' scores_by_profile keys mismatch profile_ids"
                )
            if set(row.cells_by_profile.keys()) != expected_set:
                raise ValueError(
                    f"Segment '{row.segment_id}' cells_by_profile keys mismatch profile_ids"
                )
        return self


@dataclass(frozen=True)
class _RawCandidate:
    node_path: list[str]
    segment_ids: list[str]
    length_m: float
    cost: float
    min_segment_score: float | None
    mean_segment_score: float | None
    has_uncertainty: bool
    has_unverified: bool
    uncertain_ids: list[str]
    uncertain_m: float
    unverified_m: float
    search_cost: float

    @property
    def objective_vector(self) -> tuple[float, float, float]:
        """Minimize (length_m, -mean_segment_score_or_0, cost)."""
        score_or_0 = (
            self.mean_segment_score if self.mean_segment_score is not None else 0.0
        )
        return (self.length_m, -score_or_0, self.cost)

    @property
    def sort_key(self) -> tuple[float, float, float, tuple[str, ...]]:
        """Deterministic cost order with tie-breaking."""
        score_or_0 = (
            self.mean_segment_score if self.mean_segment_score is not None else 0.0
        )
        return (self.search_cost, self.length_m, -score_or_0, tuple(self.segment_ids))


def _build_route_disclaimer(
    dataset: PedestrianNetworkDataset,
    profile: RobotProfile,
    mode: RouteMode,
) -> str:
    parts = [
        "Modelled planning output only; not deployment-ready, a legal approval, or a safety guarantee."
    ]
    if dataset.is_synthetic:
        parts.append(
            "Synthetic test dataset (non-real geometry/evidence); for software verification only."
        )
    else:
        parts.append(
            f"Dataset '{dataset.dataset_id}' ({dataset.dataset_mode.value}, license={dataset.license_id})."
        )
    if profile.source_type == ProfileSourceType.HYPOTHETICAL:
        parts.append(
            "Robot limits are hypothetical demo parameters, not verified manufacturer specifications."
        )
    if mode == RouteMode.EXPLORATION_UNVERIFIED:
        parts.append(
            "EXPLORATION MODE: unverified/unknown segments were permitted with conservative fallback cost; route is NOT verified for passage."
        )
    return " ".join(parts)


def _build_matrix_disclaimer(
    dataset: PedestrianNetworkDataset,
    profiles: Sequence[RobotProfile],
) -> str:
    parts = [
        "Modelled readiness matrix only; not field-validated, deployment-ready, or a safety guarantee."
    ]
    if dataset.is_synthetic:
        parts.append(
            "Synthetic test dataset (non-real geometry/evidence); for software verification only."
        )
    else:
        parts.append(
            f"Dataset '{dataset.dataset_id}' ({dataset.dataset_mode.value}, license={dataset.license_id})."
        )
    if any(p.source_type == ProfileSourceType.HYPOTHETICAL for p in profiles):
        parts.append(
            "One or more robot profiles use hypothetical demo parameters, not verified manufacturer specifications."
        )
    return " ".join(parts)


def _build_eligible_digraph(
    dataset: PedestrianNetworkDataset,
    score_map: Mapping[str, ScoreResult],
    mode: RouteMode,
    ranking: str = "balanced",
    uncertainty_penalty: float = 0,
) -> nx.DiGraph:
    """Build directed graph containing only mode-eligible segments."""
    routing_graph = nx.DiGraph()
    for node in dataset.nodes:
        routing_graph.add_node(node.id)

    def _add_candidate_edge(
        u: str,
        v: str,
        segment_id: str,
        length_m: float,
        cost: float,
        score_res: ScoreResult,
        unverified: bool,
        direction_uncertain: bool,
    ) -> None:
        # Yen requires a simple graph. A distinct intermediate node
        # per directed segment preserves parallel choices and loop freedom.
        arc = (u, segment_id)
        uncertain = (score_res.uncertainty_exposed or direction_uncertain or unverified
                     or score_res.is_partial_coverage or not score_res.hard_checks_complete)
        # Additive exposure objectives. Missing hard evidence incurs full deficit.
        # A tiny positive term avoids long arbitrary ties on fully covered paths.
        if ranking == "coverage":
            covered = 0 if unverified else score_res.coverage_0_1
            search_cost = length_m * (1 - covered + 1e-6)
        elif ranking == "risk":
            quality = 0 if unverified else score_res.score_0_100 / 100
            search_cost = length_m * (1 - quality * score_res.coverage_0_1 + 1e-6)
        else:
            search_cost = length_m if ranking == "distance" else cost
        if uncertain:
            search_cost += uncertainty_penalty * length_m
        routing_graph.add_edge(arc, v, cost=0.0, length_m=0.0, search_cost=0.0)
        routing_graph.add_edge(
            u, arc,
            segment_id=segment_id,
            length_m=length_m,
            cost=cost,
            score_result=score_res,
            uncertain=uncertain,
            search_cost=search_cost,
            unverified=unverified,
            direction_uncertain=direction_uncertain,
        )

    for seg in dataset.segments:
        res = score_map[seg.id]
        if res.status == AssessmentStatus.BLOCKED:
            continue

        if res.status == AssessmentStatus.UNKNOWN or res.score_0_100 is None:
            if mode != RouteMode.EXPLORATION_UNVERIFIED:
                continue
            edge_cost = compute_edge_cost(seg.length_m, 0.0)
            unverified = True
        else:
            edge_cost = compute_edge_cost(seg.length_m, res.score_0_100)
            unverified = False

        _add_candidate_edge(
            seg.from_node,
            seg.to_node,
            seg.id,
            seg.length_m,
            edge_cost,
            res,
            unverified,
            seg.direction_uncertain,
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
                seg.direction_uncertain,
            )

    return routing_graph


def _evaluate_path_metrics(
    routing_graph: nx.DiGraph,
    node_path: list[str],
) -> _RawCandidate:
    segment_ids: list[str] = []
    total_length_m = 0.0
    total_cost = 0.0
    seg_scores: list[float | None] = []
    uncertain_ids = []
    uncertain_m = unverified_m = search_cost = 0.0

    for u, v in zip(node_path[::2], node_path[1::2]):
        edge = routing_graph[u][v]
        segment_ids.append(edge["segment_id"])
        total_length_m += edge["length_m"]
        total_cost += edge["cost"]
        res: ScoreResult = edge["score_result"]
        seg_scores.append(res.score_0_100)
        search_cost += edge["search_cost"]
        if edge["unverified"]:
            unverified_m += edge["length_m"]
        if edge["uncertain"]:
            uncertain_ids.append(edge["segment_id"])
            uncertain_m += edge["length_m"]

    if all(s is not None for s in seg_scores):
        known_scores = [s for s in seg_scores if s is not None]
        min_score: float | None = round(min(known_scores), 2)
        mean_score: float | None = round(sum(known_scores) / len(known_scores), 2)
    else:
        min_score = None
        mean_score = None

    return _RawCandidate(
        node_path=node_path[::2],
        segment_ids=segment_ids,
        length_m=round(total_length_m, 4),
        cost=round(total_cost, 4),
        min_segment_score=min_score,
        mean_segment_score=mean_score,
        has_uncertainty=bool(uncertain_ids),
        has_unverified=unverified_m > 0,
        uncertain_ids=uncertain_ids,
        uncertain_m=round(uncertain_m, 4),
        unverified_m=round(unverified_m, 4),
        search_cost=round(search_cost, 4),
    )


def _dominates(a: _RawCandidate, b: _RawCandidate, exposure: bool = False, search: bool = False) -> bool:
    """Return True if candidate `a` Pareto-dominates `b` across (length_m, -mean_score, cost)."""
    va = a.objective_vector
    vb = b.objective_vector
    if search:
        va += (a.search_cost,)
        vb += (b.search_cost,)
    if exposure:
        va += (a.uncertain_m,)
        vb += (b.uncertain_m,)
    return all(x <= y for x, y in zip(va, vb)) and any(x < y for x, y in zip(va, vb))


def _format_tradeoff_note(
    rank: int,
    candidate: _RawCandidate,
    all_candidates: list[_RawCandidate],
    dominating_ranks: list[int],
    is_pareto: bool,
) -> str:
    flags: list[str] = []
    if candidate.has_unverified:
        flags.append("includes unverified exploration segment(s)")
    elif candidate.has_uncertainty:
        flags.append("contains measurement/coverage uncertainty")
    flag_suffix = f" ({'; '.join(flags)})" if flags else ""

    if not is_pareto:
        dom_txt = ", ".join(f"rank {r}" for r in dominating_ranks)
        return (
            f"Dominated by {dom_txt}: does not improve distance, mean segment score, "
            f"or modelled cost{flag_suffix}."
        )

    min_length = min(c.length_m for c in all_candidates)
    best_mean = max(
        (c.mean_segment_score for c in all_candidates if c.mean_segment_score is not None),
        default=None,
    )

    if rank == 1:
        highlights = ["Lowest modelled cost"]
        if candidate.length_m == min_length:
            highlights.append("shortest distance")
        else:
            delta_m = round(candidate.length_m - min_length, 1)
            highlights.append(f"+{delta_m:.1f} m vs shortest path for higher suitability")
        if (
            best_mean is not None
            and candidate.mean_segment_score is not None
            and candidate.mean_segment_score == best_mean
        ):
            highlights.append(f"highest mean score ({best_mean:.2f})")
        return f"Pareto-optimal: {', '.join(highlights)}{flag_suffix}."

    baseline = all_candidates[0]
    len_diff = round(candidate.length_m - baseline.length_m, 1)
    cost_diff = round(candidate.cost - baseline.cost, 2)
    len_desc = (
        f"+{len_diff:.1f} m longer"
        if len_diff > 0
        else (f"{abs(len_diff):.1f} m shorter" if len_diff < 0 else "equal length")
    )
    cost_desc = f"+{cost_diff:.2f}" if cost_diff >= 0 else f"{cost_diff:.2f}"
    if candidate.mean_segment_score is not None and baseline.mean_segment_score is not None:
        score_diff = round(candidate.mean_segment_score - baseline.mean_segment_score, 2)
        score_desc = (
            f"+{score_diff:.2f} higher mean score ({candidate.mean_segment_score:.2f} vs {baseline.mean_segment_score:.2f})"
            if score_diff > 0
            else (
                f"{score_diff:.2f} mean score ({candidate.mean_segment_score:.2f} vs {baseline.mean_segment_score:.2f})"
            )
        )
    elif candidate.mean_segment_score is None:
        score_desc = "mean score null (unverified segments)"
    else:
        score_desc = f"verified mean score {candidate.mean_segment_score:.2f} vs null baseline"

    return (
        f"Pareto trade-off vs rank 1: {len_desc}, {score_desc}, "
        f"{cost_desc} modelled cost{flag_suffix}."
    )


def find_alternative_routes(
    dataset: PedestrianNetworkDataset,
    start_node: str,
    end_node: str,
    profile: RobotProfile,
    max_candidates: int = 5,
    mode: RouteMode = RouteMode.STRICT,
    *,
    ranking: Literal["balanced", "distance", "risk", "coverage"] = "balanced",
    uncertainty_penalty: float = 0,
    wh_per_km: float | None = None,
    energy_scenario: EnergyScenario | None = None,
    assessments: Mapping[str, ScoreResult] | None = None,
) -> AlternativeRoutesReport:
    """Enumerate up to `max_candidates` loop-free alternative routes and compute Pareto front."""
    base_disclaimer = _build_route_disclaimer(dataset, profile, mode)
    node_ids = {node.id for node in dataset.nodes}

    if ranking not in ("balanced", "distance", "risk", "coverage") or not 0 <= uncertainty_penalty <= 100:
        raise ValueError("Invalid ranking policy")
    if ranking == "distance" and mode == RouteMode.EXPLORATION_UNVERIFIED:
        base_disclaimer += (" Distance ranking ignores the fallback cost during search."
                            " The reported baseline cost retains that penalty.")
    if ranking in ("risk", "coverage"):
        base_disclaimer += (" Ranking minimizes cumulative model deficit, not a calibrated probability."
                            " Unverified segments have full deficit. Baseline cost is reported separately.")
    policy = dict(ranking=ranking, uncertainty_penalty=uncertainty_penalty)
    estimate(0, wh_per_km, profile.battery_wh, energy_scenario)  # validate even for disconnected endpoints
    invalid_reason: str | None = None
    if max_candidates < 1:
        invalid_reason = f"max_candidates must be >= 1 (received {max_candidates})."
    elif start_node not in node_ids:
        invalid_reason = f"Unknown start_node '{start_node}'."
    elif end_node not in node_ids:
        invalid_reason = f"Unknown end_node '{end_node}'."
    elif start_node == end_node:
        invalid_reason = f"start_node and end_node must differ (received '{start_node}')."

    if invalid_reason is not None:
        return AlternativeRoutesReport(
            **policy,
            dataset_id=dataset.dataset_id,
            is_synthetic=dataset.is_synthetic,
            start_node=start_node,
            end_node=end_node,
            profile_id=profile.id,
            mode=mode,
            status=RouteStatus.INVALID_INPUT,
            candidates=[],
            pareto_front_ranks=[],
            scope_disclaimer=f"Invalid input: {invalid_reason} {base_disclaimer}",
        )

    score_map = (
        dict(assessments)
        if assessments is not None
        else evaluate_dataset_segments(dataset, profile)
    )
    routing_graph = _build_eligible_digraph(dataset, score_map, mode, ranking, uncertainty_penalty)

    raw_candidates: list[_RawCandidate] = []
    cutoff_cost: float | None = None
    max_pull = max_candidates + _MAX_TIE_LOOKAHEAD

    try:
        path_gen = nx.shortest_simple_paths(
            routing_graph, source=start_node, target=end_node, weight="search_cost"
        )
        for node_path in path_gen:
            candidate = _evaluate_path_metrics(routing_graph, node_path)
            if cutoff_cost is not None and candidate.search_cost > cutoff_cost + 1e-6:
                break
            raw_candidates.append(candidate)
            if cutoff_cost is None and len(raw_candidates) >= max_candidates:
                cutoff_cost = max(c.search_cost for c in raw_candidates)
            if len(raw_candidates) >= max_pull:
                break
    except nx.NetworkXNoPath:
        pass

    if not raw_candidates:
        return AlternativeRoutesReport(
            **policy,
            dataset_id=dataset.dataset_id,
            is_synthetic=dataset.is_synthetic,
            start_node=start_node,
            end_node=end_node,
            profile_id=profile.id,
            mode=mode,
            status=RouteStatus.NO_PATH,
            candidates=[],
            pareto_front_ranks=[],
            scope_disclaimer=base_disclaimer,
        )

    shortest = round(nx.shortest_path_length(
        routing_graph, source=start_node, target=end_node, weight="length_m"), 4)
    ordered = sorted(raw_candidates, key=lambda c: c.sort_key)[:max_candidates]

    candidate_options: list[CandidateRouteOption] = []
    pareto_front_ranks: list[int] = []

    for idx, cand in enumerate(ordered):
        rank = idx + 1
        dominating_ranks = [
            other_idx + 1
            for other_idx, other in enumerate(ordered)
            if other_idx != idx and _dominates(other, cand, uncertainty_penalty > 0, ranking in ("risk", "coverage"))
        ]
        is_pareto = len(dominating_ranks) == 0
        if is_pareto:
            pareto_front_ranks.append(rank)

        note = _format_tradeoff_note(
            rank=rank,
            candidate=cand,
            all_candidates=ordered,
            dominating_ranks=dominating_ranks,
            is_pareto=is_pareto,
        )
        if ranking != "balanced" or uncertainty_penalty:
            note = (f"Search rank {rank}, {ranking}, exposure penalty {uncertainty_penalty:g}. "
                    f"Extra distance {cand.length_m-shortest:.1f} m, uncertain {cand.uncertain_m:g} m, "
                    f"unverified {cand.unverified_m:g} m. "
                    + ("Pareto among candidates." if is_pareto else f"Dominated by ranks {dominating_ranks}."))
        energy = estimate(cand.length_m, wh_per_km, profile.battery_wh, energy_scenario)
        candidate_options.append(
            CandidateRouteOption(
                rank=rank,
                segment_ids=cand.segment_ids,
                bottleneck_ids=[i for i in cand.segment_ids if cand.min_segment_score is not None
                                and score_map[i].score_0_100 == cand.min_segment_score],
                unverified_ids=[i for i in cand.segment_ids if score_map[i].status != AssessmentStatus.COMPATIBLE
                                or score_map[i].score_0_100 is None],
                energy=energy,
                search_cost=cand.search_cost,
                uncertain_ids=cand.uncertain_ids,
                uncertain_m=cand.uncertain_m,
                unverified_m=cand.unverified_m,
                detour_m=round(max(0, cand.length_m-shortest), 4),
                estimated_wh=None if energy is None else round(energy.nominal_wh, 4),
                node_path=cand.node_path,
                length_m=cand.length_m,
                cost=cand.cost,
                min_segment_score=cand.min_segment_score,
                mean_segment_score=cand.mean_segment_score,
                has_uncertainty=cand.has_uncertainty,
                is_pareto_optimal=is_pareto,
                tradeoff_note=note,
            )
        )

    return AlternativeRoutesReport(
        **policy,
        shortest_eligible_m=shortest,
        dataset_id=dataset.dataset_id,
        is_synthetic=dataset.is_synthetic,
        start_node=start_node,
        end_node=end_node,
        profile_id=profile.id,
        mode=mode,
        status=RouteStatus.FOUND,
        candidates=candidate_options,
        pareto_front_ranks=pareto_front_ranks,
        scope_disclaimer=base_disclaimer,
    )


def compute_profile_readiness_matrix(
    dataset: PedestrianNetworkDataset,
    profiles: list[RobotProfile] | None = None,
) -> ProfileReadinessMatrix:
    """Summarize segment readiness metrics and per-segment matrix across robot profiles."""
    active_profiles = (
        get_default_profiles() if profiles is None else list(profiles)
    )
    if not active_profiles:
        raise ValueError("profiles must not be empty")

    profile_ids = [p.id for p in active_profiles]
    if len(set(profile_ids)) != len(profile_ids):
        raise ValueError("profiles must not contain duplicate profile IDs")

    assessments_by_profile: dict[str, dict[str, ScoreResult]] = {
        profile.id: evaluate_dataset_segments(dataset, profile)
        for profile in active_profiles
    }

    total_segments = len(dataset.segments)
    total_length_m = round(sum(seg.length_m for seg in dataset.segments), 4)

    summaries: list[ProfileReadinessSummary] = []
    for profile in active_profiles:
        score_map = assessments_by_profile[profile.id]
        compatible_count = 0
        blocked_count = 0
        unknown_count = 0
        compatible_length_m = 0.0
        scored_values: list[float] = []
        coverages: list[float] = []

        for seg in dataset.segments:
            res = score_map[seg.id]
            coverages.append(res.coverage_0_1)
            if res.score_0_100 is not None:
                scored_values.append(res.score_0_100)
            if res.status == AssessmentStatus.COMPATIBLE:
                compatible_count += 1
                compatible_length_m += seg.length_m
            elif res.status == AssessmentStatus.BLOCKED:
                blocked_count += 1
            else:
                unknown_count += 1

        compatible_length_m = round(compatible_length_m, 4)
        compatible_length_pct = (
            round(100.0 * compatible_length_m / total_length_m, 2)
            if total_length_m > 0.0
            else 0.0
        )
        mean_score = (
            round(sum(scored_values) / len(scored_values), 2)
            if scored_values
            else None
        )
        mean_coverage = (
            round(sum(coverages) / len(coverages), 4) if coverages else 0.0
        )

        summaries.append(
            ProfileReadinessSummary(
                profile_id=profile.id,
                profile_name=profile.name,
                profile_source_type=profile.source_type,
                total_segments=total_segments,
                compatible_count=compatible_count,
                blocked_count=blocked_count,
                unknown_count=unknown_count,
                compatible_length_m=compatible_length_m,
                total_length_m=total_length_m,
                compatible_length_pct=compatible_length_pct,
                mean_score_0_100=mean_score,
                mean_coverage_0_1=mean_coverage,
            )
        )

    segment_matrix: list[SegmentCompatibilityRow] = []
    for seg in dataset.segments:
        statuses_by_profile: dict[str, AssessmentStatus] = {}
        scores_by_profile: dict[str, float | None] = {}
        cells_by_profile: dict[str, SegmentProfileAssessmentCell] = {}

        for profile in active_profiles:
            res = assessments_by_profile[profile.id][seg.id]
            statuses_by_profile[profile.id] = res.status
            scores_by_profile[profile.id] = res.score_0_100
            blocking_criteria = [
                iss.criterion
                for iss in res.issues
                if iss.is_hard_check and iss.status == AssessmentStatus.BLOCKED
            ]
            unknown_criteria = [
                iss.criterion
                for iss in res.issues
                if iss.is_hard_check and iss.status == AssessmentStatus.UNKNOWN
            ]
            cells_by_profile[profile.id] = SegmentProfileAssessmentCell(
                profile_id=profile.id,
                status=res.status,
                score_0_100=res.score_0_100,
                coverage_0_1=res.coverage_0_1,
                hard_checks_complete=res.hard_checks_complete,
                uncertainty_exposed=res.uncertainty_exposed,
                blocking_criteria=blocking_criteria,
                unknown_criteria=unknown_criteria,
            )

        segment_matrix.append(
            SegmentCompatibilityRow(
                segment_id=seg.id,
                segment_name=seg.name,
                from_node=seg.from_node,
                to_node=seg.to_node,
                length_m=seg.length_m,
                directed=seg.directed,
                source_type=seg.source_type,
                statuses_by_profile=statuses_by_profile,
                scores_by_profile=scores_by_profile,
                cells_by_profile=cells_by_profile,
            )
        )

    return ProfileReadinessMatrix(
        dataset_id=dataset.dataset_id,
        dataset_mode=dataset.dataset_mode,
        is_synthetic=dataset.is_synthetic,
        attribution=dataset.attribution,
        license_id=dataset.license_id,
        profile_ids=profile_ids,
        summaries=summaries,
        segment_matrix=segment_matrix,
        rule_version=RULE_VERSION,
        scope_disclaimer=_build_matrix_disclaimer(dataset, active_profiles),
    )
