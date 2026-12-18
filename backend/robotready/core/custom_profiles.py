"""Custom robot profile creation and live OSM micro-bbox import validation.

Provides strict Pydantic request schemas and deterministic helpers for:
- Validating user-defined hypothetical or documented robot profiles while
  protecting reserved default profile IDs and forwarding optional extended
  chassis/energy parameters (`length_m`, `turning_radius_m`, `ground_clearance_m`,
  `battery_wh`, `payload_category`, `require_surface_rating`).
- Validating tiny policy-compliant OpenStreetMap WGS84 bounding-box imports
  (<= 0.005 degrees per side) and converting fetched OSM 0.6 JSON payloads
  into `PedestrianNetworkDataset` instances preserving `ODbL-1.0` attribution,
  `is_synthetic=False`, junction topology (`split_edges=True`), and `null` unknowns.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

import robotready.providers.geo.osm_importer as osm_importer
from robotready.models import (
    Mobility,
    PedestrianNetworkDataset,
    ProfileSourceType,
    RobotProfile,
)
from robotready.providers.geo.geometry import validate_wgs84_lon_lat
from robotready.providers.geo.osm_importer import (
    MAX_BBOX_SPAN_DEG,
    OSMProviderUnavailableError,
    fetch_osm_bbox as _default_fetch_osm_bbox,
    import_osm_json_elements as _default_import_osm_json_elements,
)

__all__ = [
    "RESERVED_DEFAULT_PROFILE_IDS",
    "RESERVED_DATASET_IDS",
    "MAX_BBOX_SPAN_DEG",
    "OSMProviderUnavailableError",
    "CustomProfileCreateRequest",
    "OSMBboxImportRequest",
    "import_osm_bbox_to_dataset",
]

RESERVED_DEFAULT_PROFILE_IDS = frozenset({"narrow_robot_v1", "wider_robot_v1"})
RESERVED_DATASET_IDS = frozenset(
    {
        "synthetic_urban_grid_v0_1",
        "geojson_sample_micro_v1",
        "osm_sultanahmet_pedestrian_v1",
    }
)

fetch_osm_bbox = _default_fetch_osm_bbox
import_osm_json_elements = _default_import_osm_json_elements


def _require_non_blank(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace-only")
    return stripped


def _require_finite(value: float, field_name: str) -> float:
    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be a finite number")
    return value


class CustomProfileCreateRequest(BaseModel):
    """Validated payload for creating a custom robot profile."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str | None = None
    width_m: float = Field(gt=0.0)
    length_m: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    turning_radius_m: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    ground_clearance_m: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    battery_wh: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    mobility: Mobility | None = None
    payload_category: str | None = Field(default=None, min_length=1, max_length=100)
    clearance_margin_m: float = Field(ge=0.0)
    max_abs_slope_pct: float = Field(ge=0.0)
    max_step_m: float = Field(ge=0.0)
    require_network: bool = False
    minimum_network_rating: float | None = Field(default=None, ge=0.0, le=100.0)
    require_surface_rating: bool = False
    minimum_surface_rating: float = Field(default=40.0, ge=0.0, le=100.0)
    incompatible_surfaces: list[str] = Field(default_factory=list)
    source_type: ProfileSourceType = ProfileSourceType.HYPOTHETICAL
    provenance: str = Field(
        default="User-defined custom profile via RobotReady API/UI (hypothetical unless vendor-verified)",
        min_length=1,
    )
    profile_version: str = Field(default="0.1.0-custom", min_length=1)

    @field_validator("id", "name", "provenance", "profile_version")
    @classmethod
    def _strip_required_text(cls, value: str, info) -> str:
        stripped = _require_non_blank(value, info.field_name)
        if info.field_name == "id" and stripped in RESERVED_DEFAULT_PROFILE_IDS:
            raise ValueError(
                f"Profile id '{stripped}' is reserved for a built-in default profile"
            )
        return stripped

    @field_validator("description", "payload_category")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator(
        "width_m",
        "clearance_margin_m",
        "max_abs_slope_pct",
        "max_step_m",
        "minimum_surface_rating",
    )
    @classmethod
    def _check_finite_numeric(cls, value: float, info) -> float:
        return _require_finite(value, info.field_name)

    @field_validator("incompatible_surfaces")
    @classmethod
    def _normalize_surfaces(cls, surfaces: list[str]) -> list[str]:
        return [
            _require_non_blank(surface, "incompatible_surfaces[]").lower()
            for surface in surfaces
        ]

    @model_validator(mode="after")
    def _validate_network_requirement(self) -> "CustomProfileCreateRequest":
        if self.require_network and self.minimum_network_rating is None:
            raise ValueError(
                "minimum_network_rating must be provided when require_network=True"
            )
        if self.minimum_network_rating is not None:
            _require_finite(self.minimum_network_rating, "minimum_network_rating")
        return self

    def to_robot_profile(self) -> RobotProfile:
        """Convert this validated request into a canonical `RobotProfile`."""
        return RobotProfile(
            id=self.id,
            name=self.name,
            description=self.description,
            width_m=self.width_m,
            length_m=self.length_m,
            turning_radius_m=self.turning_radius_m,
            ground_clearance_m=self.ground_clearance_m,
            battery_wh=self.battery_wh,
            mobility=self.mobility, payload_category=self.payload_category,
            clearance_margin_m=self.clearance_margin_m,
            max_abs_slope_pct=self.max_abs_slope_pct,
            max_step_m=self.max_step_m,
            require_network=self.require_network,
            minimum_network_rating=self.minimum_network_rating,
            require_surface_rating=self.require_surface_rating,
            minimum_surface_rating=self.minimum_surface_rating,
            incompatible_surfaces=list(self.incompatible_surfaces),
            source_type=self.source_type,
            provenance=self.provenance,
            profile_version=self.profile_version,
        )


class OSMBboxImportRequest(BaseModel):
    """Validated policy-compliant micro-bbox OpenStreetMap import request."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float
    split_edges: bool = True

    @field_validator("dataset_id", "name")
    @classmethod
    def _strip_required_text(cls, value: str, info) -> str:
        stripped = _require_non_blank(value, info.field_name)
        if info.field_name == "dataset_id" and stripped in RESERVED_DATASET_IDS:
            raise ValueError(
                f"Dataset id '{stripped}' is reserved for a built-in dataset"
            )
        return stripped

    @model_validator(mode="after")
    def _validate_bbox_bounds_and_policy(self) -> "OSMBboxImportRequest":
        self.min_lon, self.min_lat = validate_wgs84_lon_lat(
            self.min_lon, self.min_lat
        )
        self.max_lon, self.max_lat = validate_wgs84_lon_lat(
            self.max_lon, self.max_lat
        )

        if self.min_lon >= self.max_lon or self.min_lat >= self.max_lat:
            raise ValueError(
                "Invalid bounding box: min_lon must be < max_lon and min_lat must be < max_lat"
            )

        if (
            (self.max_lon - self.min_lon) > MAX_BBOX_SPAN_DEG
            or (self.max_lat - self.min_lat) > MAX_BBOX_SPAN_DEG
        ):
            raise ValueError(
                f"Bounding box exceeds policy limit of {MAX_BBOX_SPAN_DEG} degrees per side"
            )

        return self


def import_osm_bbox_to_dataset(
    req: OSMBboxImportRequest,
    *,
    timeout_s: float = 10.0,
    base_url: str = "https://api.openstreetmap.org/api/0.6/map.json",
) -> PedestrianNetworkDataset:
    """Fetch a micro-bbox from OSM 0.6 API and convert into a PedestrianNetworkDataset."""
    fetch_fn = (
        fetch_osm_bbox
        if fetch_osm_bbox is not _default_fetch_osm_bbox
        else osm_importer.fetch_osm_bbox
    )
    import_fn = (
        import_osm_json_elements
        if import_osm_json_elements is not _default_import_osm_json_elements
        else osm_importer.import_osm_json_elements
    )

    raw_payload = fetch_fn(
        req.min_lon,
        req.min_lat,
        req.max_lon,
        req.max_lat,
        timeout_s=timeout_s,
        base_url=base_url,
    )
    source_reference = (
        f"{base_url}?bbox={req.min_lon},{req.min_lat},{req.max_lon},{req.max_lat}"
    )
    return import_fn(
        raw_payload,
        split_edges=req.split_edges,
        dataset_id=req.dataset_id,
        name=req.name,
        source_reference=source_reference,
    )
