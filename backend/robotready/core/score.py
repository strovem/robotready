"""Pure deterministic segment suitability evaluator (Milestone M1).

Implements DATA_CONTRACT.md v0.1 decision rules with zero AI, network, or
external API dependencies:
1. Evaluate all hard conditions against a specific RobotProfile without
   short-circuiting so all failing/unknown issues are preserved.
2. Treat threshold-crossing uncertainty intervals as UNKNOWN (do not pass).
3. Compute bounded monotonic soft criterion scores with configurable weights,
   normalizing only over known applicable weights and returning score=None
   when coverage < 0.60.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone

from robotready.models import (
    AssessmentStatus,
    CriterionIssue,
    Evidence,
    EvidenceStatus,
    Measurement,
    RobotProfile,
    ScoreResult,
    Segment,
    SourceType,
)

RULE_VERSION = "0.2.0-exp"
MIN_SCORE_COVERAGE = 0.60

DEFAULT_SOFT_WEIGHTS: dict[str, float] = {
    "width_suitability": 25.0,
    "surface_quality": 15.0,
    "slope_suitability": 15.0,
    "obstacle_rating": 20.0,
    "network_rating": 15.0,
    "crossing_rating": 10.0,
}


def width_suitability(width_m: float, required_width_m: float) -> float:
    """Bounded monotonic mapping [0, 100] for clear width relative to required width."""
    if required_width_m <= 0.0:
        raise ValueError("required_width_m must be > 0")
    if width_m < required_width_m:
        return round(50.0 * max(0.0, width_m / required_width_m), 2)
    extra_ratio = (width_m - required_width_m) / required_width_m
    return round(min(100.0, 60.0 + 40.0 * extra_ratio), 2)


def slope_suitability(slope_pct: float, max_slope_pct: float) -> float:
    """Bounded monotonic mapping [0, 100] for abs slope relative to robot limit."""
    abs_slope = abs(slope_pct)
    if max_slope_pct == 0.0:
        return 100.0 if abs_slope == 0.0 else 0.0
    if abs_slope <= max_slope_pct:
        return round(100.0 - 40.0 * (abs_slope / max_slope_pct), 2)
    excess_ratio = (abs_slope - max_slope_pct) / max_slope_pct
    return round(max(0.0, 50.0 * (1.0 - excess_ratio)), 2)


def _evidence_ids_for(measurement: Measurement | None, segment: Segment) -> list[str]:
    if measurement is not None and measurement.evidence_ids:
        return list(measurement.evidence_ids)
    return list(segment.evidence_refs)


def _check_lower_bound(
    criterion: str,
    measurement: Measurement | None,
    min_limit: float,
    unit_label: str,
    segment: Segment,
) -> tuple[AssessmentStatus, CriterionIssue | None, bool]:
    """Evaluate measurement >= min_limit with uncertainty-interval awareness."""
    ev_ids = _evidence_ids_for(measurement, segment)
    if measurement is None or measurement.value is None:
        return (
            AssessmentStatus.UNKNOWN,
            CriterionIssue(
                criterion=criterion,
                status=AssessmentStatus.UNKNOWN,
                is_hard_check=True,
                reason=f"Missing or unknown {criterion} measurement (cannot verify >= {min_limit:.3f} {unit_label}).",
                evidence_ids=ev_ids,
            ),
            False,
        )

    val = measurement.value
    if measurement.uncertainty_interval is not None:
        low, high = measurement.uncertainty_interval
        if high < min_limit:
            return (
                AssessmentStatus.BLOCKED,
                CriterionIssue(
                    criterion=criterion,
                    status=AssessmentStatus.BLOCKED,
                    is_hard_check=True,
                    reason=(
                        f"{criterion} interval [{low:.3f}, {high:.3f}] {unit_label} is strictly below "
                        f"required minimum {min_limit:.3f} {unit_label} (value={val:.3f})."
                    ),
                    evidence_ids=ev_ids,
                ),
                True,
            )
        if low < min_limit <= high:
            note = (
                f"Required minimum {min_limit:.3f} {unit_label} falls inside "
                f"uncertainty interval [{low:.3f}, {high:.3f}] {unit_label}; do not pass."
            )
            return (
                AssessmentStatus.UNKNOWN,
                CriterionIssue(
                    criterion=criterion,
                    status=AssessmentStatus.UNKNOWN,
                    is_hard_check=True,
                    reason=(
                        f"Uncertain {criterion}: value={val:.3f} {unit_label} with interval "
                        f"[{low:.3f}, {high:.3f}] crosses minimum {min_limit:.3f} {unit_label}."
                    ),
                    evidence_ids=ev_ids,
                    uncertainty_note=note,
                ),
                True,
            )
        # low >= min_limit and val >= min_limit
        return AssessmentStatus.COMPATIBLE, None, True

    if val < min_limit:
        return (
            AssessmentStatus.BLOCKED,
            CriterionIssue(
                criterion=criterion,
                status=AssessmentStatus.BLOCKED,
                is_hard_check=True,
                reason=f"{criterion}={val:.3f} {unit_label} < required minimum {min_limit:.3f} {unit_label}.",
                evidence_ids=ev_ids,
            ),
            False,
        )
    return AssessmentStatus.COMPATIBLE, None, False


def _check_upper_bound(
    criterion: str,
    measurement: Measurement | None,
    max_limit: float,
    unit_label: str,
    segment: Segment,
) -> tuple[AssessmentStatus, CriterionIssue | None, bool]:
    """Evaluate measurement <= max_limit with uncertainty-interval awareness."""
    ev_ids = _evidence_ids_for(measurement, segment)
    if measurement is None or measurement.value is None:
        return (
            AssessmentStatus.UNKNOWN,
            CriterionIssue(
                criterion=criterion,
                status=AssessmentStatus.UNKNOWN,
                is_hard_check=True,
                reason=f"Missing or unknown {criterion} measurement (cannot verify <= {max_limit:.3f} {unit_label}).",
                evidence_ids=ev_ids,
            ),
            False,
        )

    val = measurement.value
    if measurement.uncertainty_interval is not None:
        low, high = measurement.uncertainty_interval
        if low > max_limit:
            return (
                AssessmentStatus.BLOCKED,
                CriterionIssue(
                    criterion=criterion,
                    status=AssessmentStatus.BLOCKED,
                    is_hard_check=True,
                    reason=(
                        f"{criterion} interval [{low:.3f}, {high:.3f}] {unit_label} strictly exceeds "
                        f"robot limit {max_limit:.3f} {unit_label} (value={val:.3f})."
                    ),
                    evidence_ids=ev_ids,
                ),
                True,
            )
        if low <= max_limit < high:
            note = (
                f"Robot limit {max_limit:.3f} {unit_label} falls inside "
                f"uncertainty interval [{low:.3f}, {high:.3f}] {unit_label}; do not pass."
            )
            return (
                AssessmentStatus.UNKNOWN,
                CriterionIssue(
                    criterion=criterion,
                    status=AssessmentStatus.UNKNOWN,
                    is_hard_check=True,
                    reason=(
                        f"Uncertain {criterion}: value={val:.3f} {unit_label} with interval "
                        f"[{low:.3f}, {high:.3f}] crosses limit {max_limit:.3f} {unit_label}."
                    ),
                    evidence_ids=ev_ids,
                    uncertainty_note=note,
                ),
                True,
            )
        # high <= max_limit and val <= max_limit
        return AssessmentStatus.COMPATIBLE, None, True

    if val > max_limit:
        return (
            AssessmentStatus.BLOCKED,
            CriterionIssue(
                criterion=criterion,
                status=AssessmentStatus.BLOCKED,
                is_hard_check=True,
                reason=f"{criterion}={val:.3f} {unit_label} > robot limit {max_slope_or_step(max_limit, unit_label)}.",
                evidence_ids=ev_ids,
            ),
            False,
        )
    return AssessmentStatus.COMPATIBLE, None, False


def max_slope_or_step(limit: float, unit_label: str) -> str:
    return f"{limit:.3f} {unit_label}"


def _has_any_uncertainty(segment: Segment) -> bool:
    if segment.direction_uncertain:
        return True
    measurements = (
        segment.width_m,
        segment.slope_pct,
        segment.step_m,
        segment.surface_rating_0_100,
        segment.obstacle_rating_0_100,
        segment.crossing_rating_0_100,
        segment.network_rating_0_100,
    )
    for m in measurements:
        if m is not None:
            if m.uncertainty_interval is not None or m.status in (
                EvidenceStatus.ESTIMATED,
                EvidenceStatus.UNKNOWN,
            ):
                return True
    return False


def evaluate_segment(
    segment: Segment,
    profile: RobotProfile,
    *,
    weights: Mapping[str, float] | None = None,
    nonapplicable_criteria: Mapping[str, str] | None = None,
    evidence_by_id: Mapping[str, Evidence] | None = None,
    evaluated_at: datetime | None = None,
) -> ScoreResult:
    """Deterministically evaluate a Segment against a RobotProfile."""
    active_weights = dict(DEFAULT_SOFT_WEIGHTS if weights is None else weights)
    if not active_weights or any(w < 0.0 for w in active_weights.values()):
        raise ValueError("Soft scoring weights must be non-empty and >= 0")

    nonapplicable = dict(nonapplicable_criteria or {})
    unknown_nonapp = set(nonapplicable) - set(active_weights)
    if unknown_nonapp:
        raise ValueError(
            f"Unknown criteria in nonapplicable_criteria: {sorted(unknown_nonapp)}"
        )

    issues: list[CriterionIssue] = []
    hard_statuses: list[AssessmentStatus] = []
    uncertainty_exposed = _has_any_uncertainty(segment)

    # 1. Pedestrian access check
    if segment.pedestrian_allowed is False:
        hard_statuses.append(AssessmentStatus.BLOCKED)
        issues.append(
            CriterionIssue(
                criterion="pedestrian_access",
                status=AssessmentStatus.BLOCKED,
                is_hard_check=True,
                reason="Pedestrian access is explicitly prohibited on this segment.",
                evidence_ids=list(segment.evidence_refs),
            )
        )
    elif segment.pedestrian_allowed is None:
        hard_statuses.append(AssessmentStatus.UNKNOWN)
        issues.append(
            CriterionIssue(
                criterion="pedestrian_access",
                status=AssessmentStatus.UNKNOWN,
                is_hard_check=True,
                reason="Pedestrian access permission is unknown (null).",
                evidence_ids=list(segment.evidence_refs),
            )
        )
    else:
        hard_statuses.append(AssessmentStatus.COMPATIBLE)

    # 2. Hard obstruction check
    total_obstacle_block = (
        segment.obstacle_rating_0_100 is not None
        and segment.obstacle_rating_0_100.value == 0.0
        and (
            segment.obstacle_rating_0_100.uncertainty_interval is None
            or segment.obstacle_rating_0_100.uncertainty_interval[1] == 0.0
        )
    )
    if segment.hard_blocked_obstruction is True or (
        segment.hard_blocked_obstruction is False and total_obstacle_block
    ):
        hard_statuses.append(AssessmentStatus.BLOCKED)
        issues.append(
            CriterionIssue(
                criterion="hard_obstruction",
                status=AssessmentStatus.BLOCKED,
                is_hard_check=True,
                reason=(
                    "Observed hard obstruction prevents robot passage."
                    if segment.hard_blocked_obstruction is True
                    else "obstacle_rating_0_100=0.0 indicates complete impassable obstruction."
                ),
                evidence_ids=_evidence_ids_for(segment.obstacle_rating_0_100, segment),
            )
        )
    elif segment.hard_blocked_obstruction is None:
        hard_statuses.append(AssessmentStatus.UNKNOWN)
        issues.append(
            CriterionIssue(
                criterion="hard_obstruction",
                status=AssessmentStatus.UNKNOWN,
                is_hard_check=True,
                reason="Hard obstruction status is unknown (null).",
                evidence_ids=list(segment.evidence_refs),
            )
        )
    else:
        hard_statuses.append(AssessmentStatus.COMPATIBLE)

    # 3. Surface compatibility check
    if segment.surface_type is None or not segment.surface_type.strip():
        hard_statuses.append(AssessmentStatus.UNKNOWN)
        issues.append(
            CriterionIssue(
                criterion="surface_compatibility",
                status=AssessmentStatus.UNKNOWN,
                is_hard_check=True,
                reason="Surface type is unknown (null).",
                evidence_ids=_evidence_ids_for(segment.surface_rating_0_100, segment),
            )
        )
    elif segment.surface_type.strip().lower() in profile.incompatible_surfaces:
        hard_statuses.append(AssessmentStatus.BLOCKED)
        issues.append(
            CriterionIssue(
                criterion="surface_compatibility",
                status=AssessmentStatus.BLOCKED,
                is_hard_check=True,
                reason=(
                    f"Surface '{segment.surface_type}' is incompatible with profile "
                    f"'{profile.id}'."
                ),
                evidence_ids=_evidence_ids_for(segment.surface_rating_0_100, segment),
            )
        )
    else:
        hard_statuses.append(AssessmentStatus.COMPATIBLE)

    # 4. Clear width >= robot width + 2 * clearance
    st, issue, used_uncertainty = _check_lower_bound(
        criterion="clear_width",
        measurement=segment.width_m,
        min_limit=profile.required_clear_width_m,
        unit_label="m",
        segment=segment,
    )
    hard_statuses.append(st)
    if issue is not None:
        issues.append(issue)
    uncertainty_exposed = uncertainty_exposed or used_uncertainty

    # 5. Abs slope <= max_abs_slope_pct
    st, issue, used_uncertainty = _check_upper_bound(
        criterion="max_slope",
        measurement=segment.slope_pct,
        max_limit=profile.max_abs_slope_pct,
        unit_label="pct",
        segment=segment,
    )
    hard_statuses.append(st)
    if issue is not None:
        issues.append(issue)
    uncertainty_exposed = uncertainty_exposed or used_uncertainty

    # 6. Max step <= max_step_m
    st, issue, used_uncertainty = _check_upper_bound(
        criterion="max_step",
        measurement=segment.step_m,
        max_limit=profile.max_step_m,
        unit_label="m",
        segment=segment,
    )
    hard_statuses.append(st)
    if issue is not None:
        issues.append(issue)
    uncertainty_exposed = uncertainty_exposed or used_uncertainty

    # 7. Required network connectivity (only when profile.require_network is True)
    if profile.require_network and profile.minimum_network_rating is not None:
        st, issue, used_uncertainty = _check_lower_bound(
            criterion="network_requirement",
            measurement=segment.network_rating_0_100,
            min_limit=profile.minimum_network_rating,
            unit_label="rating_0_100",
            segment=segment,
        )
        hard_statuses.append(st)
        if issue is not None:
            issues.append(issue)
        uncertainty_exposed = uncertainty_exposed or used_uncertainty

    # Legacy profiles use surface quality for soft scoring and remediation only.
    if profile.require_surface_rating:
        st, issue, used_uncertainty = _check_lower_bound(
            criterion="surface_requirement",
            measurement=segment.surface_rating_0_100,
            min_limit=profile.minimum_surface_rating,
            unit_label="rating_0_100",
            segment=segment,
        )
        hard_statuses.append(st)
        if issue is not None:
            issues.append(issue)
        uncertainty_exposed = uncertainty_exposed or used_uncertainty

    # Aggregate hard check status
    if AssessmentStatus.BLOCKED in hard_statuses:
        overall_status = AssessmentStatus.BLOCKED
    elif AssessmentStatus.UNKNOWN in hard_statuses:
        overall_status = AssessmentStatus.UNKNOWN
    else:
        overall_status = AssessmentStatus.COMPATIBLE

    hard_checks_complete = AssessmentStatus.UNKNOWN not in hard_statuses

    # Compute soft criterion scores
    raw_soft_scores: dict[str, tuple[float | None, list[str]]] = {
        "width_suitability": (
            width_suitability(segment.width_m.value, profile.required_clear_width_m)
            if segment.width_m is not None and segment.width_m.value is not None
            else None,
            _evidence_ids_for(segment.width_m, segment),
        ),
        "surface_quality": (
            round(segment.surface_rating_0_100.value, 2)
            if segment.surface_rating_0_100 is not None
            and segment.surface_rating_0_100.value is not None
            else None,
            _evidence_ids_for(segment.surface_rating_0_100, segment),
        ),
        "slope_suitability": (
            slope_suitability(segment.slope_pct.value, profile.max_abs_slope_pct)
            if segment.slope_pct is not None and segment.slope_pct.value is not None
            else None,
            _evidence_ids_for(segment.slope_pct, segment),
        ),
        "obstacle_rating": (
            round(segment.obstacle_rating_0_100.value, 2)
            if segment.obstacle_rating_0_100 is not None
            and segment.obstacle_rating_0_100.value is not None
            else None,
            _evidence_ids_for(segment.obstacle_rating_0_100, segment),
        ),
        "network_rating": (
            round(segment.network_rating_0_100.value, 2)
            if segment.network_rating_0_100 is not None
            and segment.network_rating_0_100.value is not None
            else None,
            _evidence_ids_for(segment.network_rating_0_100, segment),
        ),
        "crossing_rating": (
            round(segment.crossing_rating_0_100.value, 2)
            if segment.crossing_rating_0_100 is not None
            and segment.crossing_rating_0_100.value is not None
            else None,
            _evidence_ids_for(segment.crossing_rating_0_100, segment),
        ),
    }

    criterion_scores: dict[str, float | None] = {}
    total_applicable_weight = 0.0
    known_weight = 0.0
    weighted_sum = 0.0

    for criterion, weight in active_weights.items():
        if criterion in nonapplicable:
            issues.append(
                CriterionIssue(
                    criterion=criterion,
                    status=AssessmentStatus.COMPATIBLE,
                    is_hard_check=False,
                    reason=f"Excluded as nonapplicable: {nonapplicable[criterion]}",
                    evidence_ids=list(segment.evidence_refs),
                )
            )
            continue

        total_applicable_weight += weight
        val, ev_ids = raw_soft_scores.get(criterion, (None, list(segment.evidence_refs)))
        criterion_scores[criterion] = val

        if val is not None:
            known_weight += weight
            weighted_sum += weight * val
        else:
            issues.append(
                CriterionIssue(
                    criterion=criterion,
                    status=AssessmentStatus.UNKNOWN,
                    is_hard_check=False,
                    reason=f"Missing soft criterion '{criterion}' (weight {weight:.1f}); excluded from score numerator.",
                    evidence_ids=ev_ids,
                )
            )

    coverage_0_1 = (
        round(known_weight / total_applicable_weight, 4)
        if total_applicable_weight > 0.0
        else 0.0
    )
    is_partial_coverage = 0.0 < coverage_0_1 < 1.0

    if coverage_0_1 < MIN_SCORE_COVERAGE or known_weight == 0.0:
        score_0_100: float | None = None
    else:
        score_0_100 = round(weighted_sum / known_weight, 2)

    source_type_set: list[SourceType] = [segment.source_type]
    if evidence_by_id:
        for ev_id in segment.all_measurement_evidence_ids():
            ev = evidence_by_id.get(ev_id)
            if ev is not None and ev.source_type not in source_type_set:
                source_type_set.append(ev.source_type)

    return ScoreResult(
        segment_id=segment.id,
        profile_id=profile.id,
        status=overall_status,
        issues=issues,
        criterion_scores=criterion_scores,
        score_0_100=score_0_100,
        coverage_0_1=coverage_0_1,
        is_partial_coverage=is_partial_coverage,
        hard_checks_complete=hard_checks_complete,
        uncertainty_exposed=uncertainty_exposed,
        rule_version=RULE_VERSION,
        source_types=source_type_set,
        evaluated_at=evaluated_at or datetime.now(timezone.utc),
    )
