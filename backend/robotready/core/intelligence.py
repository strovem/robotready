"""Conservative reconciliation of segment observations, independent of inference."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from robotready.models import Evidence, EvidenceStatus, Measurement, RobotProfile, Segment
from .calibration import analyze_weight_sensitivity
from .score import DEFAULT_SOFT_WEIGHTS, evaluate_segment

Feature = Literal["width_m", "slope_pct", "step_m", "network_rating_0_100",
                  "surface_rating_0_100", "crossing_rating_0_100", "obstacle_rating_0_100"]


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    feature: Feature
    evidence: Evidence
    measurement: Measurement


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    observations: list[Observation] = Field(default_factory=list, max_length=64)
    weights: dict[str, float] = Field(default_factory=lambda: DEFAULT_SOFT_WEIGHTS.copy())


def quality(m, sources):
    if not m or m.value is None:
        return "unknown"
    refs = [sources[i] for i in m.evidence_ids]
    if any(e.source_type == "synthetic" for e in refs):
        return "simulated"
    if m.method == "tag_derived" or any(e.source_type == "osm" for e in refs):
        return "imported"
    if (m.method == "calibrated_metric" and m.status == "observed"
            and all(e.status == "observed" and e.observed_at for e in refs)):
        return "reported_calibrated"
    return "estimate"


def review(segment: Segment, profile: RobotProfile, evidence: list[Evidence], request: Review):
    from typing import get_args
    if (request.weights.keys() != DEFAULT_SOFT_WEIGHTS.keys()
            or any(not 0 <= w <= 10000 for w in request.weights.values())
            or sum(request.weights.values()) == 0):
        raise ValueError("Provide all six nonnegative weights, at least one positive")
    refs = {e.id: e for e in evidence}
    baseline = evaluate_segment(segment, profile, evidence_by_id=refs)
    fields = get_args(Feature)
    groups = {k: [getattr(segment, k)] for k in fields}
    for obs in request.observations:
        e, m = obs.evidence, obs.measurement
        if e.id in refs or m.evidence_ids != [e.id] or e.status != m.status:
            raise ValueError("Each new observation requires a unique matching evidence record")
        if (segment.source_type == "synthetic") != (e.source_type == "synthetic"):
            raise ValueError("Cannot mix synthetic and real evidence")
        if m.method == "synthetic_specification" and e.source_type != "synthetic":
            raise ValueError("Synthetic measurement requires synthetic evidence")
        if obs.feature in ("width_m", "slope_pct", "step_m") and (
            m.method == "qualitative_classification" or e.source_type in ("user_image", "licensed_imagery")
        ):
            raise ValueError("Image cues cannot supply metric constraints")
        Segment.model_validate({**segment.model_dump(), obs.feature: m})
        groups[obs.feature].append(m)
        refs[e.id] = e

    fused = segment.model_copy(deep=True)
    conflicts, missing, details = [], [], {}
    for key, items in groups.items():
        known = [m for m in items if m and m.value is not None]
        details[key] = [{"quality": quality(m, refs), "measurement": m} for m in items if m]
        if not known:
            missing.append(key)
            continue
        if len(known) == 1:
            setattr(fused, key, known[0])
            continue
        ranges = [m.uncertainty_interval or (m.value, m.value) for m in known]
        lows, highs = zip(*ranges)
        if max(lows) > min(highs):
            conflicts.append(key)
            setattr(fused, key, None)
            continue
        # Preserve full envelope. Agreement is not evidence of independence.
        if not items[0] or items[0].value is None:
            known.sort(key=lambda m: m.evidence_ids)
        ids = sorted({i for m in known for i in m.evidence_ids})
        setattr(fused, key, known[0].model_copy(update={
            "uncertainty_interval": (min(lows), max(highs)), "evidence_ids": ids,
            "status": EvidenceStatus.ESTIMATED,
        }))
    fused.evidence_refs = sorted(segment.all_measurement_evidence_ids() | {o.evidence.id for o in request.observations})
    assessment = evaluate_segment(fused, profile, evidence_by_id=refs, weights=request.weights)
    decision = assessment.status.value
    if baseline.status == "blocked" or decision == "blocked":
        decision = "blocked"
    elif conflicts:
        decision = "unknown"
    return dict(segment_id=segment.id, profile_id=profile.id, policy=request.weights,
                baseline=baseline, assessment=assessment, decision=decision,
                sources=[refs[i] for i in fused.evidence_refs], inputs=details,
                conflicts=conflicts, missing=missing,
                recommendations=[f"Reconcile {k}" for k in conflicts] + [f"Measure {k}" for k in missing],
                baseline_sensitivity=analyze_weight_sensitivity(segment, profile),
                scope="Modelled review only. Source claims are not independently certified.")
