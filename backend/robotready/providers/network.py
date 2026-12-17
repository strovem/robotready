"""Connectivity observation adapter for RobotReady (Milestone M6).

Rejects unreferenced or fabricated cellular measurements; requires an explicit
Evidence record and [0, 100] rating with optional uncertainty interval.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from robotready.models import (
    Evidence,
    EvidenceStatus,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    Segment,
    SourceType,
)


class ConnectivityObservation(BaseModel):
    """Typed network connectivity observation with provenance."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1)
    network_rating_0_100: float = Field(ge=0.0, le=100.0)
    uncertainty_interval: tuple[float, float] | None = None
    measurement_method: Literal[
        "calibrated_rf_survey",
        "manual_field_probe",
        "synthetic_specification",
    ]
    evidence: Evidence


def apply_connectivity_observation(
    segment: Segment, obs: ConnectivityObservation
) -> Segment:
    """Attach a validated connectivity observation to a Segment."""
    if obs.segment_id != segment.id:
        raise ValueError(
            f"ConnectivityObservation segment_id '{obs.segment_id}' does not match '{segment.id}'"
        )

    if (
        segment.source_type == SourceType.SYNTHETIC
        and obs.evidence.source_type != SourceType.SYNTHETIC
    ):
        raise ValueError(
            "Cannot attach non-synthetic connectivity evidence to a synthetic segment"
        )

    method = (
        MeasurementMethod.SYNTHETIC_SPECIFICATION
        if obs.measurement_method == "synthetic_specification"
        else MeasurementMethod.CALIBRATED_METRIC
        if obs.measurement_method == "calibrated_rf_survey"
        else MeasurementMethod.QUALITATIVE_CLASSIFICATION
    )
    status = (
        EvidenceStatus.OBSERVED
        if obs.measurement_method == "calibrated_rf_survey"
        else EvidenceStatus.ESTIMATED
    )

    measurement = Measurement(
        value=obs.network_rating_0_100,
        unit=MeasurementUnit.RATING_0_100,
        evidence_ids=[obs.evidence.id],
        uncertainty_interval=obs.uncertainty_interval,
        method=method,
        status=status,
    )

    new_refs = list(segment.evidence_refs)
    if obs.evidence.id not in new_refs:
        new_refs.append(obs.evidence.id)

    return segment.model_copy(
        update={
            "network_rating_0_100": measurement,
            "evidence_refs": new_refs,
        }
    )
