"""Canonical typed domain models for RobotReady (Data Contract v0.1).

All models enforce strict schema validation, explicit uncertainty/unknown
semantics (unknown is null, never zero), unit/range bounds, and provenance
preservation so synthetic/test and real data remain visibly distinct.
"""

from __future__ import annotations

import math
from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NonEmptyStr = Field(min_length=1)


def _validate_non_blank(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace-only")
    return stripped


def _validate_finite(value: float, field_name: str) -> float:
    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be a finite number")
    return value


def _validate_wgs84_lon_lat(lon: float, lat: float) -> tuple[float, float]:
    _validate_finite(lon, "longitude")
    _validate_finite(lat, "latitude")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"longitude {lon} out of WGS84 bounds [-180, 180]")
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"latitude {lat} out of WGS84 bounds [-90, 90]")
    return (lon, lat)


class SourceType(str, Enum):
    SYNTHETIC = "synthetic"
    OSM = "osm"
    LICENSED_IMAGERY = "licensed_imagery"
    USER_IMAGE = "user_image"
    MANUAL = "manual"
    OTHER = "other"


class EvidenceStatus(str, Enum):
    OBSERVED = "observed"
    ESTIMATED = "estimated"
    UNKNOWN = "unknown"


class MeasurementUnit(str, Enum):
    METERS = "m"
    PERCENT = "pct"
    RATING_0_100 = "rating_0_100"
    DIMENSIONLESS = "dimensionless"


class MeasurementMethod(str, Enum):
    CALIBRATED_METRIC = "calibrated_metric"
    QUALITATIVE_CLASSIFICATION = "qualitative_classification"
    TAG_DERIVED = "tag_derived"
    SYNTHETIC_SPECIFICATION = "synthetic_specification"
    UNMEASURED = "unmeasured"


class ProfileSourceType(str, Enum):
    HYPOTHETICAL = "hypothetical"
    DOCUMENTED = "documented"


class AssessmentStatus(str, Enum):
    COMPATIBLE = "compatible"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


class RouteMode(str, Enum):
    STRICT = "strict"
    EXPLORATION_UNVERIFIED = "exploration_unverified"


class RouteStatus(str, Enum):
    FOUND = "found"
    NO_PATH = "no_path"
    INVALID_INPUT = "invalid_input"


class DatasetMode(str, Enum):
    SYNTHETIC = "synthetic"
    IMPORTED = "imported"
    MIXED = "mixed"


class Evidence(BaseModel):
    """Provenance record for an observation, estimate, or synthetic datum."""

    model_config = ConfigDict(extra="forbid")

    id: str = NonEmptyStr
    source_type: SourceType
    source_reference: str = NonEmptyStr
    license_id: str = NonEmptyStr
    observed_at: datetime | None = None
    ingested_at: datetime
    method: str = NonEmptyStr
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_basis: str | None = None
    status: EvidenceStatus
    notes: str | None = None

    @field_validator("id", "source_reference", "license_id", "method")
    @classmethod
    def _strip_required_strings(cls, value: str, info) -> str:
        return _validate_non_blank(value, info.field_name)

    @field_validator("confidence")
    @classmethod
    def _check_confidence_finite(cls, value: float | None) -> float | None:
        if value is not None:
            _validate_finite(value, "confidence")
        return value

    @model_validator(mode="after")
    def _validate_confidence_basis(self) -> "Evidence":
        if self.confidence is not None:
            if self.confidence_basis is None or not self.confidence_basis.strip():
                raise ValueError(
                    "confidence_basis must be provided when confidence is set"
                )
            self.confidence_basis = self.confidence_basis.strip()
        return self


class Measurement(BaseModel):
    """Typed measurement with unit, provenance references, and uncertainty."""

    model_config = ConfigDict(extra="forbid")

    value: float | None = None
    unit: MeasurementUnit
    evidence_ids: list[str] = Field(min_length=1)
    uncertainty_interval: tuple[float, float] | None = None
    method: MeasurementMethod
    status: EvidenceStatus

    @field_validator("evidence_ids")
    @classmethod
    def _validate_evidence_ids(cls, ids: list[str]) -> list[str]:
        cleaned = [_validate_non_blank(eid, "evidence_ids[]") for eid in ids]
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("evidence_ids must not contain duplicates")
        return cleaned

    @field_validator("value")
    @classmethod
    def _check_value_finite(cls, value: float | None) -> float | None:
        if value is not None:
            _validate_finite(value, "value")
        return value

    @field_validator("uncertainty_interval")
    @classmethod
    def _check_interval_finite(
        cls, interval: tuple[float, float] | None
    ) -> tuple[float, float] | None:
        if interval is not None:
            low, high = interval
            _validate_finite(low, "uncertainty_interval[0]")
            _validate_finite(high, "uncertainty_interval[1]")
            if low > high:
                raise ValueError(
                    f"uncertainty_interval lower bound ({low}) must be <= upper bound ({high})"
                )
        return interval

    @staticmethod
    def _validate_unit_bounds(val: float, unit: MeasurementUnit, label: str) -> None:
        if unit == MeasurementUnit.RATING_0_100 and not (0.0 <= val <= 100.0):
            raise ValueError(
                f"{label}={val} out of valid range [0, 100] for unit {unit.value}"
            )
        if unit in (MeasurementUnit.METERS, MeasurementUnit.PERCENT) and val < 0.0:
            raise ValueError(
                f"{label}={val} must be >= 0 for unit {unit.value}"
            )

    @model_validator(mode="after")
    def _validate_measurement_semantics(self) -> "Measurement":
        if self.status == EvidenceStatus.UNKNOWN and self.value is not None:
            raise ValueError(
                "Measurement with status='unknown' must have value=None (unknown is null, not zero)"
            )
        if self.value is None and self.status != EvidenceStatus.UNKNOWN:
            raise ValueError(
                "Measurement with value=None must have status='unknown'"
            )
        if self.value is not None:
            self._validate_unit_bounds(self.value, self.unit, "value")
        if self.uncertainty_interval is not None:
            low, high = self.uncertainty_interval
            self._validate_unit_bounds(low, self.unit, "uncertainty_interval[0]")
            self._validate_unit_bounds(high, self.unit, "uncertainty_interval[1]")
            if self.value is not None and not (low <= self.value <= high):
                raise ValueError(
                    f"value ({self.value}) must lie within uncertainty_interval [{low}, {high}]"
                )
        return self


class GeoJSONLineString(BaseModel):
    """WGS84 GeoJSON LineString using [longitude, latitude] coordinate order."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["LineString"] = "LineString"
    coordinates: list[tuple[float, float]] = Field(min_length=2)

    @field_validator("coordinates")
    @classmethod
    def _validate_coordinates(
        cls, coords: list[tuple[float, float]]
    ) -> list[tuple[float, float]]:
        validated = [_validate_wgs84_lon_lat(lon, lat) for lon, lat in coords]
        if len(set(validated)) < 2:
            raise ValueError(
                "LineString must contain at least two distinct WGS84 coordinates"
            )
        return validated


class Segment(BaseModel):
    """Pedestrian network edge with geometry, evidence refs, and nullable attributes."""

    model_config = ConfigDict(extra="forbid")

    id: str = NonEmptyStr
    name: str | None = None
    from_node: str = NonEmptyStr
    to_node: str = NonEmptyStr
    geometry: GeoJSONLineString
    length_m: float = Field(gt=0.0)
    directed: bool
    direction_uncertain: bool = False
    pedestrian_allowed: bool | None = None
    hard_blocked_obstruction: bool | None = None
    surface_type: str | None = None
    infrastructure_tags: dict[str, str] = Field(default_factory=dict)
    width_m: Measurement | None = None
    slope_pct: Measurement | None = None
    step_m: Measurement | None = None
    surface_rating_0_100: Measurement | None = None
    obstacle_rating_0_100: Measurement | None = None
    crossing_rating_0_100: Measurement | None = None
    network_rating_0_100: Measurement | None = None
    evidence_refs: list[str] = Field(min_length=1)
    source_type: SourceType
    notes: str | None = None

    @field_validator("id", "from_node", "to_node")
    @classmethod
    def _strip_ids(cls, value: str, info) -> str:
        return _validate_non_blank(value, info.field_name)

    @field_validator("length_m")
    @classmethod
    def _check_length_finite(cls, value: float) -> float:
        return _validate_finite(value, "length_m")

    @field_validator("evidence_refs")
    @classmethod
    def _validate_evidence_refs(cls, refs: list[str]) -> list[str]:
        cleaned = [_validate_non_blank(ref, "evidence_refs[]") for ref in refs]
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("evidence_refs must not contain duplicates")
        return cleaned

    @model_validator(mode="after")
    def _validate_segment_fields(self) -> "Segment":
        if self.from_node == self.to_node:
            raise ValueError(
                f"Segment '{self.id}' cannot form a self-loop (from_node == to_node == '{self.from_node}')"
            )

        if self.width_m is not None:
            if self.width_m.unit != MeasurementUnit.METERS:
                raise ValueError("width_m must use unit='m'")
            if self.width_m.value is not None and self.width_m.value <= 0.0:
                raise ValueError("width_m.value must be > 0 when known")

        if self.step_m is not None and self.step_m.unit != MeasurementUnit.METERS:
            raise ValueError("step_m must use unit='m'")

        if self.slope_pct is not None and self.slope_pct.unit != MeasurementUnit.PERCENT:
            raise ValueError("slope_pct must use unit='pct'")

        rating_fields = {
            "surface_rating_0_100": self.surface_rating_0_100,
            "obstacle_rating_0_100": self.obstacle_rating_0_100,
            "crossing_rating_0_100": self.crossing_rating_0_100,
            "network_rating_0_100": self.network_rating_0_100,
        }
        for field_name, measurement in rating_fields.items():
            if (
                measurement is not None
                and measurement.unit != MeasurementUnit.RATING_0_100
            ):
                raise ValueError(f"{field_name} must use unit='rating_0_100'")

        return self

    def all_measurement_evidence_ids(self) -> set[str]:
        """Collect all evidence IDs referenced by segment or any attached measurements."""
        ids = set(self.evidence_refs)
        measurements = (
            self.width_m,
            self.slope_pct,
            self.step_m,
            self.surface_rating_0_100,
            self.obstacle_rating_0_100,
            self.crossing_rating_0_100,
            self.network_rating_0_100,
        )
        for m in measurements:
            if m is not None:
                ids.update(m.evidence_ids)
        return ids


Mobility = Literal["wheeled", "quadruped", "tracked", "custom"]


class RobotProfile(BaseModel):
    """Ground robot physical and connectivity profile for modelled evaluation."""

    model_config = ConfigDict(extra="forbid")

    id: str = NonEmptyStr
    name: str = NonEmptyStr
    description: str | None = None
    width_m: float = Field(gt=0.0)
    height_m: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    length_m: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    turning_radius_m: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    ground_clearance_m: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    battery_wh: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    mobility: Mobility | None = None
    payload_category: str | None = Field(default=None, min_length=1, max_length=100)
    clearance_margin_m: float = Field(ge=0.0)
    max_abs_slope_pct: float = Field(ge=0.0)
    max_step_m: float = Field(ge=0.0)
    require_network: bool
    minimum_network_rating: float | None = Field(default=None, ge=0.0, le=100.0)
    require_surface_rating: bool = False
    minimum_surface_rating: float = Field(default=40.0, ge=0.0, le=100.0)
    incompatible_surfaces: list[str] = Field(default_factory=list)
    source_type: ProfileSourceType
    provenance: str = NonEmptyStr
    profile_version: str = Field(default="0.1.0", min_length=1)

    @field_validator("id", "name", "provenance", "profile_version")
    @classmethod
    def _strip_text(cls, value: str, info) -> str:
        return _validate_non_blank(value, info.field_name)

    @field_validator(
        "width_m",
        "clearance_margin_m",
        "max_abs_slope_pct",
        "max_step_m",
        "minimum_surface_rating",
    )
    @classmethod
    def _check_numeric_finite(cls, value: float, info) -> float:
        return _validate_finite(value, info.field_name)

    @field_validator("incompatible_surfaces")
    @classmethod
    def _normalize_surfaces(cls, surfaces: list[str]) -> list[str]:
        return [_validate_non_blank(s, "incompatible_surfaces[]").lower() for s in surfaces]

    @model_validator(mode="after")
    def _validate_network_requirement(self) -> "RobotProfile":
        if self.require_network and self.minimum_network_rating is None:
            raise ValueError(
                "minimum_network_rating must be provided when require_network=True"
            )
        if self.minimum_network_rating is not None:
            _validate_finite(self.minimum_network_rating, "minimum_network_rating")
        return self

    @property
    def required_clear_width_m(self) -> float:
        """Total clear width required including left and right safety clearance margins."""
        return round(self.width_m + 2.0 * self.clearance_margin_m, 6)


class CriterionIssue(BaseModel):
    """Explainable check finding for a single hard or soft criterion."""

    model_config = ConfigDict(extra="forbid")

    criterion: str = NonEmptyStr
    status: AssessmentStatus
    is_hard_check: bool = True
    reason: str = NonEmptyStr
    evidence_ids: list[str] = Field(default_factory=list)
    uncertainty_note: str | None = None


class ScoreResult(BaseModel):
    """Deterministic segment evaluation result against a specific robot profile."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = NonEmptyStr
    profile_id: str = NonEmptyStr
    status: AssessmentStatus
    issues: list[CriterionIssue] = Field(default_factory=list)
    criterion_scores: dict[str, float | None] = Field(default_factory=dict)
    score_0_100: float | None = Field(default=None, ge=0.0, le=100.0)
    coverage_0_1: float = Field(ge=0.0, le=1.0)
    is_partial_coverage: bool = False
    hard_checks_complete: bool
    uncertainty_exposed: bool = False
    rule_version: str = NonEmptyStr
    source_types: list[SourceType] = Field(min_length=1)
    evaluated_at: datetime

    @model_validator(mode="after")
    def _validate_score_contract(self) -> "ScoreResult":
        if self.coverage_0_1 < 0.60 and self.score_0_100 is not None:
            raise ValueError(
                "score_0_100 must be null when coverage_0_1 < 0.60"
            )
        if self.status == AssessmentStatus.COMPATIBLE and not self.hard_checks_complete:
            raise ValueError(
                "compatible status requires hard_checks_complete=True"
            )
        return self


class ExcludedSegmentSummary(BaseModel):
    """Summary of segments excluded from modelled route planning."""

    model_config = ConfigDict(extra="forbid")

    blocked_segment_ids: list[str] = Field(default_factory=list)
    unknown_segment_ids: list[str] = Field(default_factory=list)
    reasons_by_segment: dict[str, str] = Field(default_factory=dict)


class RouteResult(BaseModel):
    """Modelled graph routing output with exclusions and non-operational disclaimer."""

    model_config = ConfigDict(extra="forbid")

    start_node: str = NonEmptyStr
    end_node: str = NonEmptyStr
    profile_id: str = NonEmptyStr
    mode: RouteMode = RouteMode.STRICT
    status: RouteStatus
    segment_ids: list[str] = Field(default_factory=list)
    length_m: float | None = Field(default=None, ge=0.0)
    cost: float | None = Field(default=None, gt=0.0)
    warnings: list[str] = Field(default_factory=list)
    exclusion_summary: ExcludedSegmentSummary = Field(
        default_factory=ExcludedSegmentSummary
    )
    explanation: str | None = None
    scope_disclaimer: str = (
        "Modelled planning output only; not deployment-ready, a legal approval, or a safety guarantee."
    )
    rule_version: str = NonEmptyStr

    @model_validator(mode="after")
    def _validate_route_status_consistency(self) -> "RouteResult":
        if self.status == RouteStatus.FOUND:
            if not self.segment_ids:
                raise ValueError("segment_ids must be non-empty when status='found'")
            if self.length_m is None or self.length_m <= 0.0:
                raise ValueError("length_m must be > 0 when status='found'")
            if self.cost is None or self.cost <= 0.0:
                raise ValueError("cost must be > 0 when status='found'")
        else:
            if self.segment_ids:
                raise ValueError(
                    f"segment_ids must be empty when status='{self.status.value}'"
                )
        return self


class GraphNode(BaseModel):
    """Topologic pedestrian graph intersection/endpoint node."""

    model_config = ConfigDict(extra="forbid")

    id: str = NonEmptyStr
    coordinates: tuple[float, float]
    label: str | None = None

    @field_validator("id")
    @classmethod
    def _strip_node_id(cls, value: str) -> str:
        return _validate_non_blank(value, "id")

    @field_validator("coordinates")
    @classmethod
    def _validate_node_coords(
        cls, coords: tuple[float, float]
    ) -> tuple[float, float]:
        return _validate_wgs84_lon_lat(coords[0], coords[1])


class PedestrianNetworkDataset(BaseModel):
    """Self-contained dataset container enforcing referential integrity and provenance."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = NonEmptyStr
    name: str = NonEmptyStr
    description: str = NonEmptyStr
    dataset_mode: DatasetMode
    is_synthetic: bool
    attribution: str = NonEmptyStr
    license_id: str = NonEmptyStr
    created_at: datetime
    nodes: list[GraphNode] = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)
    segments: list[Segment] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_dataset_integrity(self) -> "PedestrianNetworkDataset":
        node_ids = [n.id for n in self.nodes]
        if len(set(node_ids)) != len(node_ids):
            raise ValueError("Dataset contains duplicate node IDs")
        node_id_set = set(node_ids)

        evidence_ids = [e.id for e in self.evidence]
        if len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError("Dataset contains duplicate evidence IDs")
        evidence_id_set = set(evidence_ids)

        segment_ids = [s.id for s in self.segments]
        if len(set(segment_ids)) != len(segment_ids):
            raise ValueError("Dataset contains duplicate segment IDs")

        for seg in self.segments:
            if seg.from_node not in node_id_set:
                raise ValueError(
                    f"Segment '{seg.id}' references unknown from_node '{seg.from_node}'"
                )
            if seg.to_node not in node_id_set:
                raise ValueError(
                    f"Segment '{seg.id}' references unknown to_node '{seg.to_node}'"
                )
            missing_ev = seg.all_measurement_evidence_ids() - evidence_id_set
            if missing_ev:
                raise ValueError(
                    f"Segment '{seg.id}' references unknown evidence IDs: {sorted(missing_ev)}"
                )

        if self.dataset_mode == DatasetMode.SYNTHETIC or self.is_synthetic:
            if not (self.dataset_mode == DatasetMode.SYNTHETIC and self.is_synthetic):
                raise ValueError(
                    "Synthetic datasets must set both dataset_mode='synthetic' and is_synthetic=True"
                )
            non_synthetic_ev = [
                e.id for e in self.evidence if e.source_type != SourceType.SYNTHETIC
            ]
            if non_synthetic_ev:
                raise ValueError(
                    f"Synthetic dataset cannot contain non-synthetic evidence: {non_synthetic_ev}"
                )
            non_synthetic_seg = [
                s.id for s in self.segments if s.source_type != SourceType.SYNTHETIC
            ]
            if non_synthetic_seg:
                raise ValueError(
                    f"Synthetic dataset cannot contain non-synthetic segments: {non_synthetic_seg}"
                )

        return self


class DatasetSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    name: str
    description: str
    dataset_mode: DatasetMode
    is_synthetic: bool
    attribution: str
    license_id: str
    node_count: int
    segment_count: int

    @classmethod
    def from_dataset(cls, dataset: PedestrianNetworkDataset) -> "DatasetSummary":
        return cls(
            dataset_id=dataset.dataset_id, name=dataset.name,
            description=dataset.description, dataset_mode=dataset.dataset_mode,
            is_synthetic=dataset.is_synthetic, attribution=dataset.attribution,
            license_id=dataset.license_id, node_count=len(dataset.nodes),
            segment_count=len(dataset.segments),
        )
