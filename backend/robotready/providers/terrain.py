"""Terrain observation adapter enforcing physical scale boundaries (M6).

Enforces MASTER_PLAN.md Module 3 rule:
  "regional raster elevation cannot establish curb height or short-segment slopes."
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from robotready.models import (
    Evidence,
    EvidenceStatus,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    Segment,
    SourceType,
)

MIN_REGIONAL_DEM_SEGMENT_LENGTH_M = 30.0
MAX_REGIONAL_DEM_RESOLUTION_M = 1.0


class TerrainObservation(BaseModel):
    """Typed terrain/slope/step observation with method and spatial resolution."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1)
    slope_pct: float | None = Field(default=None, ge=0.0)
    step_m: float | None = Field(default=None, ge=0.0)
    uncertainty_interval_slope: tuple[float, float] | None = None
    uncertainty_interval_step: tuple[float, float] | None = None
    source_method: Literal[
        "calibrated_inclinometer",
        "terrestrial_lidar",
        "regional_raster_dem",
    ]
    spatial_resolution_m: float = Field(gt=0.0)
    evidence: Evidence

    @model_validator(mode="after")
    def _validate_at_least_one_metric(self) -> "TerrainObservation":
        if self.slope_pct is None and self.step_m is None:
            raise ValueError(
                "TerrainObservation must provide at least one of slope_pct or step_m"
            )
        return self


def apply_terrain_observation(segment: Segment, obs: TerrainObservation) -> Segment:
    """Attach a validated terrain observation to a Segment without mixing provenance."""
    if obs.segment_id != segment.id:
        raise ValueError(
            f"TerrainObservation segment_id '{obs.segment_id}' does not match '{segment.id}'"
        )

    if (
        segment.source_type == SourceType.SYNTHETIC
        and obs.evidence.source_type != SourceType.SYNTHETIC
    ):
        raise ValueError(
            "Cannot attach non-synthetic terrain evidence to a synthetic segment"
        )

    if obs.source_method == "regional_raster_dem":
        if obs.step_m is not None:
            raise ValueError(
                "Regional raster DEM cannot establish curb height (step_m must be null)"
            )
        if obs.spatial_resolution_m > MAX_REGIONAL_DEM_RESOLUTION_M:
            raise ValueError(
                f"Regional raster DEM resolution {obs.spatial_resolution_m} m > {MAX_REGIONAL_DEM_RESOLUTION_M} m cannot establish sidewalk slope"
            )
        if segment.length_m < MIN_REGIONAL_DEM_SEGMENT_LENGTH_M:
            raise ValueError(
                f"Regional raster DEM cannot establish short-segment slope (< {MIN_REGIONAL_DEM_SEGMENT_LENGTH_M} m)"
            )

    method = (
        MeasurementMethod.CALIBRATED_METRIC
        if obs.source_method in ("calibrated_inclinometer", "terrestrial_lidar")
        else MeasurementMethod.QUALITATIVE_CLASSIFICATION
    )
    status = (
        EvidenceStatus.OBSERVED
        if obs.source_method in ("calibrated_inclinometer", "terrestrial_lidar")
        else EvidenceStatus.ESTIMATED
    )

    updates: dict[str, object] = {}
    if obs.slope_pct is not None:
        updates["slope_pct"] = Measurement(
            value=obs.slope_pct,
            unit=MeasurementUnit.PERCENT,
            evidence_ids=[obs.evidence.id],
            uncertainty_interval=obs.uncertainty_interval_slope,
            method=method,
            status=status,
        )
    if obs.step_m is not None:
        updates["step_m"] = Measurement(
            value=obs.step_m,
            unit=MeasurementUnit.METERS,
            evidence_ids=[obs.evidence.id],
            uncertainty_interval=obs.uncertainty_interval_step,
            method=method,
            status=status,
        )

    new_refs = list(segment.evidence_refs)
    if obs.evidence.id not in new_refs:
        new_refs.append(obs.evidence.id)
    updates["evidence_refs"] = new_refs

    return segment.model_copy(update=updates)
