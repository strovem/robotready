"""Ground-truth calibration and weight sensitivity analysis (Milestone M6).

Supports comparing deterministic model assessments against explicit field-survey
or benchmark ground-truth records, and quantifying soft-score sensitivity across
weight perturbations while verifying hard-constraint invariance.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from robotready.core.route import evaluate_dataset_segments
from robotready.core.score import DEFAULT_SOFT_WEIGHTS, evaluate_segment
from robotready.models import (
    AssessmentStatus,
    PedestrianNetworkDataset,
    RobotProfile,
    Segment,
)


class GroundTruthSegmentRecord(BaseModel):
    """Explicit survey or benchmark ground-truth record for a segment/profile pair."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    observed_passable: bool
    measured_width_m: float | None = Field(default=None, gt=0.0)
    measured_slope_pct: float | None = Field(default=None, ge=0.0)
    measured_step_m: float | None = Field(default=None, ge=0.0)
    evidence_id: str = Field(min_length=1)
    is_synthetic_benchmark: bool = True


class CalibrationMetrics(BaseModel):
    """Summary metrics comparing modelled predictions against ground-truth records."""

    model_config = ConfigDict(extra="forbid")

    sample_count: int = Field(ge=1)
    is_synthetic_benchmark: bool
    status_agreement_rate: float = Field(ge=0.0, le=1.0)
    false_compatible_count: int = Field(ge=0)
    conservative_exclusion_count: int = Field(ge=0)
    width_mae_m: float | None = Field(default=None, ge=0.0)
    slope_mae_pct: float | None = Field(default=None, ge=0.0)
    step_mae_m: float | None = Field(default=None, ge=0.0)
    disclaimer: str


def evaluate_calibration(
    dataset: PedestrianNetworkDataset,
    profile: RobotProfile,
    ground_truth_records: Sequence[GroundTruthSegmentRecord],
) -> CalibrationMetrics:
    """Compare deterministic Segment assessments against ground-truth records."""
    if not ground_truth_records:
        raise ValueError("ground_truth_records must not be empty")

    seg_by_id = {seg.id: seg for seg in dataset.segments}
    assessments = evaluate_dataset_segments(dataset, profile)

    agreements = 0
    false_compatible = 0
    conservative_exclusion = 0
    width_errs: list[float] = []
    slope_errs: list[float] = []
    step_errs: list[float] = []
    any_synthetic = dataset.is_synthetic or any(
        rec.is_synthetic_benchmark for rec in ground_truth_records
    )

    for rec in ground_truth_records:
        if rec.profile_id != profile.id:
            raise ValueError(
                f"GroundTruthSegmentRecord profile_id '{rec.profile_id}' does not match '{profile.id}'"
            )
        if rec.segment_id not in seg_by_id:
            raise ValueError(
                f"Unknown segment_id '{rec.segment_id}' in ground_truth_records"
            )

        seg = seg_by_id[rec.segment_id]
        res = assessments[rec.segment_id]
        model_passable = res.status == AssessmentStatus.COMPATIBLE

        if model_passable == rec.observed_passable:
            agreements += 1
        elif model_passable and not rec.observed_passable:
            false_compatible += 1
        else:
            conservative_exclusion += 1

        if (
            rec.measured_width_m is not None
            and seg.width_m is not None
            and seg.width_m.value is not None
        ):
            width_errs.append(abs(seg.width_m.value - rec.measured_width_m))

        if (
            rec.measured_slope_pct is not None
            and seg.slope_pct is not None
            and seg.slope_pct.value is not None
        ):
            slope_errs.append(abs(seg.slope_pct.value - rec.measured_slope_pct))

        if (
            rec.measured_step_m is not None
            and seg.step_m is not None
            and seg.step_m.value is not None
        ):
            step_errs.append(abs(seg.step_m.value - rec.measured_step_m))

    count = len(ground_truth_records)
    disclaimer = (
        "Synthetic benchmark calibration check only; does NOT constitute real-world field validation."
        if any_synthetic
        else "Empirical calibration summary against supplied ground-truth survey records; scope limited to sampled segments."
    )

    return CalibrationMetrics(
        sample_count=count,
        is_synthetic_benchmark=any_synthetic,
        status_agreement_rate=round(agreements / count, 4),
        false_compatible_count=false_compatible,
        conservative_exclusion_count=conservative_exclusion,
        width_mae_m=(
            round(sum(width_errs) / len(width_errs), 4) if width_errs else None
        ),
        slope_mae_pct=(
            round(sum(slope_errs) / len(slope_errs), 4) if slope_errs else None
        ),
        step_mae_m=(
            round(sum(step_errs) / len(step_errs), 4) if step_errs else None
        ),
        disclaimer=disclaimer,
    )


def analyze_weight_sensitivity(
    segment: Segment,
    profile: RobotProfile,
    weight_perturbation_pct: float = 0.20,
) -> dict[str, object]:
    """Perturb soft scoring weights by +/-pct and verify hard-status invariance."""
    if not (0.0 < weight_perturbation_pct < 1.0):
        raise ValueError("weight_perturbation_pct must lie in (0, 1)")

    baseline = evaluate_segment(segment, profile)
    if baseline.score_0_100 is None:
        return {
            "segment_id": segment.id,
            "profile_id": profile.id,
            "baseline_status": baseline.status.value,
            "baseline_score": None,
            "min_score": None,
            "max_score": None,
            "max_abs_delta": None,
            "hard_status_invariant": True,
            "per_criterion_deltas": {},
        }

    scores: list[float] = [baseline.score_0_100]
    hard_invariant = True
    per_criterion: dict[str, dict[str, float]] = {}

    for criterion, base_w in DEFAULT_SOFT_WEIGHTS.items():
        crit_scores: list[float] = []
        for factor in (1.0 - weight_perturbation_pct, 1.0 + weight_perturbation_pct):
            perturbed = dict(DEFAULT_SOFT_WEIGHTS)
            perturbed[criterion] = round(base_w * factor, 4)
            res = evaluate_segment(segment, profile, weights=perturbed)
            if res.status != baseline.status:
                hard_invariant = False
            if res.score_0_100 is not None:
                scores.append(res.score_0_100)
                crit_scores.append(res.score_0_100)
        if crit_scores:
            per_criterion[criterion] = {
                "min": min(crit_scores),
                "max": max(crit_scores),
                "max_delta": round(
                    max(abs(s - baseline.score_0_100) for s in crit_scores), 2
                ),
            }

    min_s = min(scores)
    max_s = max(scores)
    return {
        "segment_id": segment.id,
        "profile_id": profile.id,
        "baseline_status": baseline.status.value,
        "baseline_score": baseline.score_0_100,
        "min_score": min_s,
        "max_score": max_s,
        "max_abs_delta": round(max(abs(min_s - baseline.score_0_100), abs(max_s - baseline.score_0_100)), 2),
        "hard_status_invariant": hard_invariant,
        "per_criterion_deltas": per_criterion,
    }
