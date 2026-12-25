"""Deterministic multi-profile observation replay and route comparison (route-compare-v1).

Re-evaluates identical segment observations across multiple robot profiles without mutating
inputs, running AI models, or treating modelled comparisons as field passage guarantees.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from robotready.core.energy import EnergyEstimate, EnergyScenario
from robotready.core.gaps import diagnose
from robotready.core.intelligence import Review, review as review_segment
from robotready.core.pareto import CandidateRouteOption, find_alternative_routes
from robotready.core.route import evaluate_dataset_segments
from robotready.core.score import RULE_VERSION
from robotready.models import (
    AssessmentStatus,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
    RouteMode,
    RouteStatus,
)

SCHEMA = "route-compare-v1"
MAX_COMPARE_PROFILES = 8
MAX_REPLAY_SEGMENTS = 32


class ObservationReplayEffect(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    segment_id: str = Field(min_length=1)
    baseline_status: AssessmentStatus
    replayed_status: AssessmentStatus
    changed: bool
    conflicts: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    vision_cautions_count: int = Field(ge=0)


class ProfileRouteComparison(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    profile_id: str = Field(min_length=1)
    profile_name: str = Field(min_length=1)
    profile_source_type: ProfileSourceType
    required_clear_width_m: float = Field(gt=0)
    max_abs_slope_pct: float = Field(ge=0)
    max_step_m: float = Field(ge=0)
    battery_wh: float | None = Field(default=None, gt=0)
    wh_per_km_used: float | None = Field(default=None, gt=0)
    status: RouteStatus
    shortest_eligible_m: float | None = None
    top_length_m: float | None = None
    top_cost: float | None = None
    top_unknown_segment_ids: list[str] = Field(default_factory=list)
    top_unknown_count: int = Field(default=0, ge=0)
    top_unverified_m: float | None = None
    top_uncertain_m: float | None = None
    top_bottleneck_ids: list[str] = Field(default_factory=list)
    top_min_segment_score: float | None = None
    top_estimated_wh: float | None = None
    top_energy: EnergyEstimate | None = None
    candidates: list[CandidateRouteOption] = Field(default_factory=list)
    pareto_front_ranks: list[int] = Field(default_factory=list)
    gap_diagnosis: Literal["strict_connected", "missing_evidence", "blocked", "disconnected"] | None = None
    gap_segment_ids: list[str] = Field(default_factory=list)
    excluded_blocked_count: int = Field(ge=0)
    excluded_unknown_count: int = Field(ge=0)
    observation_effects: list[ObservationReplayEffect] = Field(default_factory=list)


class CrossProfileDelta(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    same_top_route_for_all: bool
    profiles_with_route: list[str] = Field(default_factory=list)
    profiles_without_route: list[str] = Field(default_factory=list)
    changed_observation_segments: list[str] = Field(default_factory=list)
    length_span_m: float | None = None
    energy_span_wh: float | None = None
    any_unknown_segments_in_routes: bool
    any_bottlenecks_in_routes: bool


class MultiProfileRouteComparison(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, populate_by_name=True)

    schema_version: Literal["route-compare-v1"] = Field(default=SCHEMA, alias="schema")
    dataset_id: str = Field(min_length=1)
    is_synthetic: bool
    attribution: str = Field(min_length=1)
    license_id: str = Field(min_length=1)
    start_node: str = Field(min_length=1)
    end_node: str = Field(min_length=1)
    mode: RouteMode
    ranking: Literal["balanced", "distance", "risk", "coverage"]
    uncertainty_penalty: float = Field(ge=0, le=100)
    observations_replayed_count: int = Field(ge=0)
    routing_verified: Literal[False] = False
    hypothetical_profiles_included: bool
    profiles: list[ProfileRouteComparison] = Field(min_length=2)
    comparison: CrossProfileDelta
    rule_version: str = RULE_VERSION
    scope_disclaimer: str


def _build_disclaimer(
    dataset: PedestrianNetworkDataset,
    profiles: Sequence[RobotProfile],
    mode: RouteMode,
) -> str:
    parts = [
        "Modelled multi-profile comparison only; not deployment-ready, a legal approval, or a safety guarantee."
    ]
    if dataset.is_synthetic:
        parts.append("Synthetic test dataset (non-real geometry/evidence); for software verification only.")
    else:
        parts.append(f"Dataset '{dataset.dataset_id}' ({dataset.dataset_mode.value}, license={dataset.license_id}).")
    if any(p.source_type == ProfileSourceType.HYPOTHETICAL for p in profiles):
        parts.append("One or more robot profiles are hypothetical demo parameters, not verified vendor specs.")
    if mode == RouteMode.EXPLORATION_UNVERIFIED:
        parts.append("EXPLORATION MODE: unknown/unverified segments are shown for review and are NOT verified for passage.")
    return " ".join(parts)


def compare_profiles_on_route(
    dataset: PedestrianNetworkDataset,
    start_node: str,
    end_node: str,
    profiles: Sequence[RobotProfile],
    *,
    observations_by_segment: Mapping[str, Review] | None = None,
    mode: RouteMode = RouteMode.STRICT,
    ranking: Literal["balanced", "distance", "risk", "coverage"] = "balanced",
    uncertainty_penalty: float = 0.0,
    max_candidates: int = 3,
    wh_per_km: float | None = None,
    wh_per_km_by_profile: Mapping[str, float] | None = None,
    energy_scenario: EnergyScenario | None = None,
) -> MultiProfileRouteComparison:
    """Replay identical observations and compare routes across 2-8 robot profiles."""
    profile_list = list(profiles)
    if not (2 <= len(profile_list) <= MAX_COMPARE_PROFILES):
        raise ValueError(f"Provide between 2 and {MAX_COMPARE_PROFILES} profiles to compare")
    profile_ids = [p.id for p in profile_list]
    if len(set(profile_ids)) != len(profile_ids):
        raise ValueError("Duplicate profile IDs are not allowed")
    profile_id_set = set(profile_ids)

    seg_by_id = {seg.id: seg for seg in dataset.segments}
    node_ids = {node.id for node in dataset.nodes}
    obs_map = dict(observations_by_segment or {})
    if len(obs_map) > MAX_REPLAY_SEGMENTS:
        raise ValueError(f"At most {MAX_REPLAY_SEGMENTS} segments can be replayed per comparison")
    unknown_segs = sorted(sid for sid in obs_map if sid not in seg_by_id)
    if unknown_segs:
        raise ValueError(f"Unknown segment ID(s) in observations: {', '.join(unknown_segs)}")

    per_profile_rates = dict(wh_per_km_by_profile or {})
    bad_profile_keys = sorted(pid for pid in per_profile_rates if pid not in profile_id_set)
    if bad_profile_keys:
        raise ValueError(f"Unknown profile ID(s) in wh_per_km_by_profile: {', '.join(bad_profile_keys)}")
    for pid, rate in per_profile_rates.items():
        if not isfinite(rate) or not (0.0 < rate <= 1e6):
            raise ValueError(f"Invalid wh_per_km rate for profile '{pid}'")
    if wh_per_km is not None and (not isfinite(wh_per_km) or not (0.0 < wh_per_km <= 1e6)):
        raise ValueError("Invalid wh_per_km rate")

    profile_rows: list[ProfileRouteComparison] = []
    status_by_obs_segment: dict[str, set[AssessmentStatus]] = {sid: set() for sid in obs_map}
    lengths_found: list[float] = []
    energies_found: list[float] = []
    can_diagnose_gaps = start_node != end_node and {start_node, end_node} <= node_ids

    for profile in profile_list:
        score_map = evaluate_dataset_segments(dataset, profile)
        effects: list[ObservationReplayEffect] = []
        for seg_id in sorted(obs_map):
            rep = review_segment(seg_by_id[seg_id], profile, dataset.evidence, obs_map[seg_id])
            baseline_status = rep["baseline"].status
            replayed_status = rep["assessment"].status
            score_map[seg_id] = rep["assessment"]
            status_by_obs_segment[seg_id].add(replayed_status)
            cautions = sum(
                1 for rec in rep["recommendations"]
                if rec.startswith("Inspect ") or rec.startswith("Check stair")
            )
            effects.append(ObservationReplayEffect(
                segment_id=seg_id,
                baseline_status=baseline_status,
                replayed_status=replayed_status,
                changed=baseline_status != replayed_status,
                conflicts=list(rep["conflicts"]),
                missing=list(rep["missing"]),
                vision_cautions_count=cautions,
            ))

        rate = per_profile_rates.get(profile.id, wh_per_km)
        alt = find_alternative_routes(
            dataset,
            start_node,
            end_node,
            profile,
            max_candidates=max_candidates,
            mode=mode,
            ranking=ranking,
            uncertainty_penalty=uncertainty_penalty,
            wh_per_km=rate,
            energy_scenario=energy_scenario,
            assessments=score_map,
        )

        gap_diag = None
        gap_seg_ids: list[str] = []
        if can_diagnose_gaps:
            gap_rep = diagnose(dataset, profile, start_node, end_node, assessments=score_map)
            gap_diag = gap_rep.diagnosis
            gap_seg_ids = [g.segment_id for g in gap_rep.gaps]

        excluded_blocked = sum(1 for res in score_map.values() if res.status == AssessmentStatus.BLOCKED)
        excluded_unknown = sum(
            1 for res in score_map.values()
            if res.status == AssessmentStatus.UNKNOWN
            or (res.status != AssessmentStatus.BLOCKED and res.score_0_100 is None)
        )

        top = alt.candidates[0] if alt.candidates else None
        if top is not None:
            lengths_found.append(top.length_m)
            if top.estimated_wh is not None:
                energies_found.append(top.estimated_wh)

        profile_rows.append(ProfileRouteComparison(
            profile_id=profile.id,
            profile_name=profile.name,
            profile_source_type=profile.source_type,
            required_clear_width_m=profile.required_clear_width_m,
            max_abs_slope_pct=profile.max_abs_slope_pct,
            max_step_m=profile.max_step_m,
            battery_wh=profile.battery_wh,
            wh_per_km_used=rate,
            status=alt.status,
            shortest_eligible_m=alt.shortest_eligible_m,
            top_length_m=top.length_m if top is not None else None,
            top_cost=top.cost if top is not None else None,
            top_unknown_segment_ids=list(top.unverified_ids) if top is not None else [],
            top_unknown_count=len(top.unverified_ids) if top is not None else 0,
            top_unverified_m=top.unverified_m if top is not None else None,
            top_uncertain_m=top.uncertain_m if top is not None else None,
            top_bottleneck_ids=list(top.bottleneck_ids) if top is not None else [],
            top_min_segment_score=top.min_segment_score if top is not None else None,
            top_estimated_wh=top.estimated_wh if top is not None else None,
            top_energy=top.energy if top is not None else None,
            candidates=alt.candidates,
            pareto_front_ranks=alt.pareto_front_ranks,
            gap_diagnosis=gap_diag,
            gap_segment_ids=gap_seg_ids,
            excluded_blocked_count=excluded_blocked,
            excluded_unknown_count=excluded_unknown,
            observation_effects=effects,
        ))

    top_route_keys = {
        tuple(p.candidates[0].segment_ids) if p.candidates else None
        for p in profile_rows
    }
    delta = CrossProfileDelta(
        same_top_route_for_all=(
            len(top_route_keys) == 1 and all(p.status == RouteStatus.FOUND for p in profile_rows)
        ),
        profiles_with_route=[p.profile_id for p in profile_rows if p.status == RouteStatus.FOUND],
        profiles_without_route=[p.profile_id for p in profile_rows if p.status != RouteStatus.FOUND],
        changed_observation_segments=sorted(
            sid for sid, statuses in status_by_obs_segment.items() if len(statuses) > 1
        ),
        length_span_m=(round(max(lengths_found) - min(lengths_found), 4) if len(lengths_found) >= 2 else None),
        energy_span_wh=(round(max(energies_found) - min(energies_found), 4) if len(energies_found) >= 2 else None),
        any_unknown_segments_in_routes=any(
            bool(c.unverified_ids) or c.unverified_m > 0 for p in profile_rows for c in p.candidates
        ),
        any_bottlenecks_in_routes=any(
            bool(c.bottleneck_ids) for p in profile_rows for c in p.candidates
        ),
    )

    return MultiProfileRouteComparison(
        dataset_id=dataset.dataset_id,
        is_synthetic=dataset.is_synthetic,
        attribution=dataset.attribution,
        license_id=dataset.license_id,
        start_node=start_node,
        end_node=end_node,
        mode=mode,
        ranking=ranking,
        uncertainty_penalty=uncertainty_penalty,
        observations_replayed_count=len(obs_map),
        routing_verified=False,
        hypothetical_profiles_included=any(
            p.source_type == ProfileSourceType.HYPOTHETICAL for p in profile_list
        ),
        profiles=profile_rows,
        comparison=delta,
        rule_version=RULE_VERSION,
        scope_disclaimer=_build_disclaimer(dataset, profile_list, mode),
    )
