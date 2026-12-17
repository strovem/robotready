"""Deterministic what-if infrastructure intervention & corridor remediation planner.

Simulates minimal hypothetical engineering interventions on pedestrian segments
against a specific RobotProfile without mutating inputs, and compares baseline
vs post-intervention corridor routes using the deterministic scoring and routing
core. All projected improvements are explicitly labelled as simulated
hypothetical scenarios; unknown/unmeasured attributes are flagged for field
measurement rather than fabricated.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator

from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.core.score import MIN_SCORE_COVERAGE, evaluate_segment
from robotready.models import (
    AssessmentStatus,
    Evidence,
    EvidenceStatus,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
    RouteResult,
    RouteStatus,
    Segment,
    SourceType,
)

__all__ = [
    "RemediationAction",
    "SegmentRemediationPlan",
    "CorridorImprovementReport",
    "plan_segment_remediation",
    "simulate_corridor_interventions",
]

_CANDIDATE_COMPATIBLE_SURFACES = (
    "asphalt",
    "paved_concrete",
    "paving_stones",
    "concrete",
)


def _require_non_blank(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace-only")
    return stripped


class RemediationAction(BaseModel):
    """Single simulated hypothetical intervention or field-measurement flag."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1)
    action_type: str = Field(min_length=1)
    current_value: str | float | bool | None = None
    target_value: str | float | bool | None = None
    delta_description: str = Field(min_length=1)

    @field_validator("segment_id", "action_type", "delta_description")
    @classmethod
    def _strip_required(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class SegmentRemediationPlan(BaseModel):
    """Segment-level what-if remediation summary comparing baseline vs projected state."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    original_status: AssessmentStatus
    projected_status: AssessmentStatus
    original_score: float | None = Field(default=None, ge=0.0, le=100.0)
    projected_score: float | None = Field(default=None, ge=0.0, le=100.0)
    actions: list[RemediationAction] = Field(default_factory=list)
    requires_field_measurement: bool

    @field_validator("segment_id", "profile_id")
    @classmethod
    def _strip_ids(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class CorridorImprovementReport(BaseModel):
    """Corridor-level comparison between baseline routing and simulated interventions."""

    model_config = ConfigDict(extra="forbid")

    start_node: str = Field(min_length=1)
    end_node: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    baseline_route: RouteResult
    remediated_route: RouteResult
    segment_plans: list[SegmentRemediationPlan] = Field(default_factory=list)
    unlocked_segments: list[str] = Field(default_factory=list)
    length_reduction_m: float | None = None
    cost_reduction: float | None = None
    disclaimer: str = Field(min_length=1)

    @field_validator("start_node", "end_node", "profile_id", "disclaimer")
    @classmethod
    def _strip_strings(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


def _choose_compatible_surface(profile: RobotProfile) -> str:
    incompatible = set(profile.incompatible_surfaces)
    for candidate in _CANDIDATE_COMPATIBLE_SURFACES:
        if candidate not in incompatible:
            return candidate
    return "compatible_paved_surface"


def _simulated_method(segment: Segment) -> MeasurementMethod:
    if segment.source_type == SourceType.SYNTHETIC:
        return MeasurementMethod.SYNTHETIC_SPECIFICATION
    return MeasurementMethod.QUALITATIVE_CLASSIFICATION


def _evidence_ids_for(
    measurement: Measurement | None, segment: Segment
) -> list[str]:
    if measurement is not None and measurement.evidence_ids:
        return list(measurement.evidence_ids)
    return list(segment.evidence_refs)


def _make_simulated_measurement(
    *,
    value: float,
    unit: MeasurementUnit,
    base_measurement: Measurement | None,
    segment: Segment,
) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=_evidence_ids_for(base_measurement, segment),
        uncertainty_interval=None,
        method=_simulated_method(segment),
        status=EvidenceStatus.ESTIMATED,
    )


def _simulate_segment_remediation(
    segment: Segment,
    profile: RobotProfile,
    *,
    evidence_by_id: Mapping[str, Evidence] | None = None,
) -> tuple[SegmentRemediationPlan, Segment]:
    """Evaluate a segment and compute a non-mutating simulated remediation plan."""
    original = evaluate_segment(
        segment, profile, evidence_by_id=evidence_by_id
    )
    sim = segment.model_copy(deep=True)
    actions: list[RemediationAction] = []
    requires_field_measurement = False

    # 1. Pedestrian access
    if sim.pedestrian_allowed is False:
        sim.pedestrian_allowed = True
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="enable_pedestrian_access",
                current_value=False,
                target_value=True,
                delta_description=(
                    "Simulated hypothetical policy/access intervention: allow pedestrian "
                    "access (pedestrian_allowed: False -> True); requires municipal "
                    "authorization and human pedestrian priority review."
                ),
            )
        )
    elif sim.pedestrian_allowed is None:
        requires_field_measurement = True
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="field_measurement",
                current_value=None,
                target_value="field_verified_pedestrian_access",
                delta_description=(
                    "Simulated field-verification flag: pedestrian_allowed is unknown "
                    "(null); verify mapped sidewalk/pedestrian legal access on site "
                    "without fabricating access permission."
                ),
            )
        )

    # 2. Hard obstruction
    total_obstacle_block = (
        sim.obstacle_rating_0_100 is not None
        and sim.obstacle_rating_0_100.value == 0.0
        and (
            sim.obstacle_rating_0_100.uncertainty_interval is None
            or sim.obstacle_rating_0_100.uncertainty_interval[1] == 0.0
        )
    )
    if sim.hard_blocked_obstruction is True:
        sim.hard_blocked_obstruction = False
        obstacle_note = ""
        if total_obstacle_block:
            sim.obstacle_rating_0_100 = _make_simulated_measurement(
                value=100.0,
                unit=MeasurementUnit.RATING_0_100,
                base_measurement=sim.obstacle_rating_0_100,
                segment=sim,
            )
            obstacle_note = "; obstacle_rating_0_100: 0.0 -> 100.0"
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="clear_obstruction",
                current_value=True,
                target_value=False,
                delta_description=(
                    "Simulated hypothetical obstruction removal: clear blocking obstacle "
                    f"(hard_blocked_obstruction: True -> False{obstacle_note})."
                ),
            )
        )
    elif sim.hard_blocked_obstruction is False and total_obstacle_block:
        sim.obstacle_rating_0_100 = _make_simulated_measurement(
            value=100.0,
            unit=MeasurementUnit.RATING_0_100,
            base_measurement=sim.obstacle_rating_0_100,
            segment=sim,
        )
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="clear_obstruction",
                current_value=0.0,
                target_value=100.0,
                delta_description=(
                    "Simulated hypothetical obstruction removal: raise "
                    "obstacle_rating_0_100 from 0.0 (impassable) to 100.0 (unobstructed)."
                ),
            )
        )
    elif sim.hard_blocked_obstruction is None:
        requires_field_measurement = True
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="field_measurement",
                current_value=None,
                target_value="field_verified_obstruction_status",
                delta_description=(
                    "Simulated field-verification flag: hard_blocked_obstruction is "
                    "unknown (null); inspect segment for physical barriers or bollards."
                ),
            )
        )

    # 3. Surface compatibility
    if sim.surface_type is None or not sim.surface_type.strip():
        requires_field_measurement = True
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="field_measurement",
                current_value=None,
                target_value="field_verified_surface_type",
                delta_description=(
                    "Simulated field-verification flag: surface_type is unknown (null); "
                    "field survey required to confirm surface material."
                ),
            )
        )
    elif sim.surface_type.strip().lower() in profile.incompatible_surfaces:
        old_surface = sim.surface_type
        target_surface = _choose_compatible_surface(profile)
        sim.surface_type = target_surface
        rating_note = ""
        if (
            sim.surface_rating_0_100 is not None
            and sim.surface_rating_0_100.value is not None
        ):
            target_surf_rating = round(
                max(
                    sim.surface_rating_0_100.value,
                    max(profile.minimum_surface_rating, 80.0),
                ),
                2,
            )
            if target_surf_rating > sim.surface_rating_0_100.value:
                old_rating = sim.surface_rating_0_100.value
                sim.surface_rating_0_100 = _make_simulated_measurement(
                    value=target_surf_rating,
                    unit=MeasurementUnit.RATING_0_100,
                    base_measurement=sim.surface_rating_0_100,
                    segment=sim,
                )
                rating_note = (
                    f" and surface_rating_0_100 ({old_rating:.1f} -> "
                    f"{target_surf_rating:.1f})"
                )
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="replace_surface",
                current_value=old_surface,
                target_value=target_surface,
                delta_description=(
                    f"Simulated hypothetical surface replacement: '{old_surface}' -> "
                    f"'{target_surface}'{rating_note}."
                ),
            )
        )

    if profile.require_surface_rating:
        rating = sim.surface_rating_0_100
        threshold = profile.minimum_surface_rating
        uncertainty = rating.uncertainty_interval if rating else None
        if (rating is None or rating.value is None or
                (uncertainty and uncertainty[0] < threshold <= uncertainty[1])):
            requires_field_measurement = True
            actions.append(RemediationAction(
                segment_id=sim.id, action_type="field_measurement",
                current_value=rating.value if rating else None, target_value=threshold,
                delta_description="Confirm surface quality against the required minimum rating.",
            ))
        elif rating.value < threshold:
            sim.surface_rating_0_100 = _make_simulated_measurement(
                value=threshold, unit=MeasurementUnit.RATING_0_100,
                base_measurement=rating, segment=sim,
            )
            actions.append(RemediationAction(
                segment_id=sim.id, action_type="improve_surface_rating",
                current_value=rating.value, target_value=threshold,
                delta_description="Simulate surface repair up to the profile minimum.",
            ))

    # 4. Clear width >= required_clear_width_m
    req_width = profile.required_clear_width_m
    width_m = sim.width_m
    if width_m is None or width_m.value is None:
        requires_field_measurement = True
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="field_measurement",
                current_value=None,
                target_value=f">= {req_width:.3f} m (field measurement required)",
                delta_description=(
                    "Simulated field-verification flag: clear width_m is unknown (null); "
                    f"measure clear width on site against required {req_width:.3f} m."
                ),
            )
        )
    else:
        val = width_m.value
        interval = width_m.uncertainty_interval
        crosses = interval is not None and interval[0] < req_width <= interval[1]
        strictly_blocked = (
            interval[1] < req_width if interval is not None else val < req_width
        )
        if strictly_blocked or crosses:
            target_width = round(max(val, req_width), 4)
            sim.width_m = _make_simulated_measurement(
                value=target_width,
                unit=MeasurementUnit.METERS,
                base_measurement=width_m,
                segment=sim,
            )
            if crosses and interval is not None:
                requires_field_measurement = True
                desc = (
                    f"Simulated hypothetical widening/clearance verification: width "
                    f"{val:.3f} m with interval [{interval[0]:.3f}, {interval[1]:.3f}] m "
                    f"crosses required {req_width:.3f} m; target verified >= "
                    f"{target_width:.3f} m (requires field measurement)."
                )
            else:
                desc = (
                    f"Simulated hypothetical sidewalk widening: clear width {val:.3f} m "
                    f"-> {target_width:.3f} m (meets required >= {req_width:.3f} m)."
                )
            actions.append(
                RemediationAction(
                    segment_id=sim.id,
                    action_type="widen_clear_width",
                    current_value=val,
                    target_value=target_width,
                    delta_description=desc,
                )
            )

    # 5. Max slope <= max_abs_slope_pct
    max_slope = profile.max_abs_slope_pct
    slope_pct = sim.slope_pct
    if slope_pct is None or slope_pct.value is None:
        requires_field_measurement = True
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="field_measurement",
                current_value=None,
                target_value=f"<= {max_slope:.2f} pct (field measurement required)",
                delta_description=(
                    "Simulated field-verification flag: slope_pct is unknown (null); "
                    f"measure longitudinal grade on site against limit <= {max_slope:.2f}%."
                ),
            )
        )
    else:
        val = slope_pct.value
        interval = slope_pct.uncertainty_interval
        crosses = interval is not None and interval[0] <= max_slope < interval[1]
        strictly_blocked = (
            interval[0] > max_slope if interval is not None else val > max_slope
        )
        if strictly_blocked or crosses:
            target_slope = round(min(val, max_slope), 4)
            sim.slope_pct = _make_simulated_measurement(
                value=target_slope,
                unit=MeasurementUnit.PERCENT,
                base_measurement=slope_pct,
                segment=sim,
            )
            if crosses and interval is not None:
                requires_field_measurement = True
                desc = (
                    f"Simulated hypothetical slope regrading/verification: slope "
                    f"{val:.2f}% with interval [{interval[0]:.2f}, {interval[1]:.2f}]% "
                    f"crosses limit {max_slope:.2f}%; target <= {target_slope:.2f}% "
                    "(requires field measurement)."
                )
            else:
                desc = (
                    f"Simulated hypothetical slope regrading: longitudinal slope "
                    f"{val:.2f}% -> {target_slope:.2f}% (meets limit <= {max_slope:.2f}%)."
                )
            actions.append(
                RemediationAction(
                    segment_id=sim.id,
                    action_type="regrade_slope",
                    current_value=val,
                    target_value=target_slope,
                    delta_description=desc,
                )
            )

    # 6. Max step <= max_step_m
    max_step = profile.max_step_m
    step_m = sim.step_m
    if step_m is None or step_m.value is None:
        requires_field_measurement = True
        actions.append(
            RemediationAction(
                segment_id=sim.id,
                action_type="field_measurement",
                current_value=None,
                target_value=f"<= {max_step:.3f} m (field measurement required)",
                delta_description=(
                    "Simulated field-verification flag: step_m is unknown (null); "
                    f"measure curb/step height on site against limit <= {max_step:.3f} m."
                ),
            )
        )
    else:
        val = step_m.value
        interval = step_m.uncertainty_interval
        crosses = interval is not None and interval[0] <= max_step < interval[1]
        strictly_blocked = (
            interval[0] > max_step if interval is not None else val > max_step
        )
        if strictly_blocked or crosses:
            # If value itself already equals/falls below limit but uncertainty exceeds it,
            # simulate a flush curb ramp (0.0 m) so the physical step is unambiguously compliant.
            target_step = 0.0 if (crosses and val <= max_step) else round(max_step, 4)
            sim.step_m = _make_simulated_measurement(
                value=target_step,
                unit=MeasurementUnit.METERS,
                base_measurement=step_m,
                segment=sim,
            )
            if crosses and interval is not None:
                requires_field_measurement = True
                desc = (
                    f"Simulated hypothetical flush curb ramp modification: step "
                    f"{val:.3f} m with interval [{interval[0]:.3f}, {interval[1]:.3f}] m "
                    f"crosses limit {max_step:.3f} m; target {target_step:.3f} m <= "
                    f"{max_step:.3f} m (requires field measurement)."
                )
            else:
                desc = (
                    f"Simulated hypothetical curb ramp installation: step height "
                    f"{val:.3f} m -> {target_step:.3f} m (meets limit <= {max_step:.3f} m)."
                )
            actions.append(
                RemediationAction(
                    segment_id=sim.id,
                    action_type="curb_ramp_step",
                    current_value=val,
                    target_value=target_step,
                    delta_description=desc,
                )
            )

    # 7. Network connectivity requirement (when enabled by profile)
    if profile.require_network and profile.minimum_network_rating is not None:
        min_net = profile.minimum_network_rating
        net_m = sim.network_rating_0_100
        if net_m is None or net_m.value is None:
            requires_field_measurement = True
            actions.append(
                RemediationAction(
                    segment_id=sim.id,
                    action_type="field_measurement",
                    current_value=None,
                    target_value=f">= {min_net:.1f} rating_0_100 (field survey required)",
                    delta_description=(
                        "Simulated field-verification flag: network_rating_0_100 is "
                        f"unknown (null); conduct calibrated RF survey against required "
                        f">= {min_net:.1f}."
                    ),
                )
            )
        else:
            val = net_m.value
            interval = net_m.uncertainty_interval
            crosses = interval is not None and interval[0] < min_net <= interval[1]
            strictly_blocked = (
                interval[1] < min_net if interval is not None else val < min_net
            )
            if strictly_blocked or crosses:
                target_net = round(max(val, min_net), 2)
                sim.network_rating_0_100 = _make_simulated_measurement(
                    value=target_net,
                    unit=MeasurementUnit.RATING_0_100,
                    base_measurement=net_m,
                    segment=sim,
                )
                if crosses and interval is not None:
                    requires_field_measurement = True
                    desc = (
                        f"Simulated hypothetical network coverage upgrade/verification: "
                        f"rating {val:.1f} with interval [{interval[0]:.1f}, "
                        f"{interval[1]:.1f}] crosses required {min_net:.1f}; target "
                        f">= {target_net:.1f} (requires RF survey)."
                    )
                else:
                    desc = (
                        f"Simulated hypothetical network coverage upgrade: rating "
                        f"{val:.1f} -> {target_net:.1f} (meets required >= {min_net:.1f})."
                    )
                actions.append(
                    RemediationAction(
                        segment_id=sim.id,
                        action_type="upgrade_network_coverage",
                        current_value=val,
                        target_value=target_net,
                        delta_description=desc,
                    )
                )

    projected = evaluate_segment(sim, profile, evidence_by_id=evidence_by_id)

    # 8. Soft-score coverage gate (< 0.60 yields null score, disallowed in strict routing)
    if projected.score_0_100 is None:
        requires_field_measurement = True
        if projected.coverage_0_1 < MIN_SCORE_COVERAGE:
            actions.append(
                RemediationAction(
                    segment_id=sim.id,
                    action_type="field_measurement",
                    current_value=projected.coverage_0_1,
                    target_value=MIN_SCORE_COVERAGE,
                    delta_description=(
                        f"Simulated field-verification flag: soft-score coverage "
                        f"{projected.coverage_0_1:.2f} < {MIN_SCORE_COVERAGE:.2f} "
                        "(score_0_100 remains null); survey missing soft criteria "
                        "before strict routing."
                    ),
                )
            )

    plan = SegmentRemediationPlan(
        segment_id=segment.id,
        profile_id=profile.id,
        original_status=original.status,
        projected_status=projected.status,
        original_score=original.score_0_100,
        projected_score=projected.score_0_100,
        actions=actions,
        requires_field_measurement=requires_field_measurement,
    )
    return plan, sim


def plan_segment_remediation(
    segment: Segment,
    profile: RobotProfile,
    *,
    evidence_by_id: Mapping[str, Evidence] | None = None,
) -> SegmentRemediationPlan:
    """Plan simulated minimal hypothetical engineering fixes for a single Segment.

    Never mutates the input segment. Unknown attributes remain null and are
    flagged with ``requires_field_measurement=True``.
    """
    plan, _ = _simulate_segment_remediation(
        segment, profile, evidence_by_id=evidence_by_id
    )
    return plan


def _build_corridor_disclaimer(
    dataset: PedestrianNetworkDataset,
    profile: RobotProfile,
    segment_plans: list[SegmentRemediationPlan],
) -> str:
    parts = [
        "Simulated what-if infrastructure intervention analysis only; projected statuses, "
        "scores, and routes represent hypothetical engineering scenarios and are NOT "
        "field-verified construction designs, legal approvals, or operational safety guarantees."
    ]
    if dataset.is_synthetic:
        parts.append(
            "Underlying network dataset is explicitly synthetic (non-real geometry/evidence)."
        )
    if profile.source_type == ProfileSourceType.HYPOTHETICAL:
        parts.append(
            f"Robot profile '{profile.id}' uses hypothetical demo limits, not verified "
            "manufacturer specifications."
        )
    if any(plan.requires_field_measurement for plan in segment_plans):
        parts.append(
            "Segments flagged with requires_field_measurement=True have missing or "
            "threshold-crossing measurements; missing values are never fabricated and "
            "unverified segments remain excluded from strict routing."
        )
    return " ".join(parts)


def simulate_corridor_interventions(
    dataset: PedestrianNetworkDataset,
    start_node: str,
    end_node: str,
    profile: RobotProfile,
    target_segment_ids: list[str] | None = None,
) -> CorridorImprovementReport:
    """Simulate corridor interventions on a dataset copy and compare routes.

    If ``target_segment_ids`` is None, targets all segments that are not currently
    strictly routable (status != COMPATIBLE or score_0_100 is None). Never mutates
    the input dataset or its segments.
    """
    seg_by_id = {seg.id: seg for seg in dataset.segments}
    if target_segment_ids is not None:
        unique_targets = list(dict.fromkeys(target_segment_ids))
        missing = [sid for sid in unique_targets if sid not in seg_by_id]
        if missing:
            raise ValueError(
                f"Unknown segment ID(s) in target_segment_ids: {missing}"
            )
    else:
        unique_targets = None

    baseline_assessments = evaluate_dataset_segments(dataset, profile)
    baseline_route = plan_route(
        dataset,
        start_node=start_node,
        end_node=end_node,
        profile=profile,
        assessments=baseline_assessments,
    )

    if unique_targets is None:
        target_ids = [
            seg.id
            for seg in dataset.segments
            if baseline_assessments[seg.id].status != AssessmentStatus.COMPATIBLE
            or baseline_assessments[seg.id].score_0_100 is None
        ]
    else:
        target_ids = unique_targets

    target_set = set(target_ids)
    evidence_by_id = {ev.id: ev for ev in dataset.evidence}

    plans_by_id: dict[str, SegmentRemediationPlan] = {}
    simulated_segments: list[Segment] = []

    for seg in dataset.segments:
        if seg.id in target_set:
            plan, sim_seg = _simulate_segment_remediation(
                seg, profile, evidence_by_id=evidence_by_id
            )
            plans_by_id[seg.id] = plan
            simulated_segments.append(sim_seg)
        else:
            simulated_segments.append(seg.model_copy(deep=True))

    segment_plans = [plans_by_id[sid] for sid in target_ids]
    unlocked_segments = [
        plan.segment_id
        for plan in segment_plans
        if (
            plan.original_status != AssessmentStatus.COMPATIBLE
            or plan.original_score is None
        )
        and plan.projected_status == AssessmentStatus.COMPATIBLE
        and plan.projected_score is not None
    ]

    simulated_dataset = PedestrianNetworkDataset(
        dataset_id=dataset.dataset_id,
        name=dataset.name,
        description=dataset.description,
        dataset_mode=dataset.dataset_mode,
        is_synthetic=dataset.is_synthetic,
        attribution=dataset.attribution,
        license_id=dataset.license_id,
        created_at=dataset.created_at,
        nodes=[node.model_copy(deep=True) for node in dataset.nodes],
        evidence=[ev.model_copy(deep=True) for ev in dataset.evidence],
        segments=simulated_segments,
    )

    remediated_route = plan_route(
        simulated_dataset,
        start_node=start_node,
        end_node=end_node,
        profile=profile,
    )

    length_reduction_m: float | None = None
    cost_reduction: float | None = None
    if (
        baseline_route.status == RouteStatus.FOUND
        and remediated_route.status == RouteStatus.FOUND
        and baseline_route.length_m is not None
        and remediated_route.length_m is not None
        and baseline_route.cost is not None
        and remediated_route.cost is not None
    ):
        length_reduction_m = round(
            baseline_route.length_m - remediated_route.length_m, 4
        )
        cost_reduction = round(baseline_route.cost - remediated_route.cost, 4)

    disclaimer = _build_corridor_disclaimer(dataset, profile, segment_plans)

    return CorridorImprovementReport(
        start_node=start_node,
        end_node=end_node,
        profile_id=profile.id,
        baseline_route=baseline_route,
        remediated_route=remediated_route,
        segment_plans=segment_plans,
        unlocked_segments=unlocked_segments,
        length_reduction_m=length_reduction_m,
        cost_reduction=cost_reduction,
        disclaimer=disclaimer,
    )
