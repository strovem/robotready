"""Permitted GeoJSON pedestrian network importer (Milestone M2).

Maps GeoJSON LineString FeatureCollections into validated RobotReady datasets
without fabricating missing sidewalks, widths, slopes, steps, or ratings.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from robotready.models import (
    DatasetMode,
    Evidence,
    EvidenceStatus,
    GeoJSONLineString,
    GraphNode,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    PedestrianNetworkDataset,
    Segment,
    SourceType,
)
from robotready.providers.geo.geometry import (
    validate_crs_is_wgs84,
    validate_wgs84_lon_lat,
    wgs84_linestring_length_m,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_GEOJSON_SAMPLE_PATH = (
    REPO_ROOT / "data" / "geo_samples" / "sample_pedestrian_micro_network.geojson"
)

_NUM_UNIT_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*([a-zA-Z%]*)\s*$")


def parse_metric_length_m(raw: Any) -> float | None:
    """Parse an explicit metric length (e.g., 1.8, '1.8 m', '150 cm') or return None."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if val >= 0.0 else None
    match = _NUM_UNIT_RE.match(str(raw))
    if not match:
        return None
    val = float(match.group(1))
    unit = match.group(2).lower()
    if unit in ("", "m", "meter", "meters", "metre", "metres"):
        return val if val >= 0.0 else None
    if unit == "cm":
        return round(val / 100.0, 4) if val >= 0.0 else None
    if unit == "mm":
        return round(val / 1000.0, 4) if val >= 0.0 else None
    return None


def parse_abs_slope_pct(raw: Any) -> float | None:
    """Parse an explicit slope percentage (e.g., 3.5, '3.5%') or return None."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return abs(float(raw))
    match = _NUM_UNIT_RE.match(str(raw))
    if not match:
        return None
    val = abs(float(match.group(1)))
    unit = match.group(2).lower()
    if unit in ("", "%", "pct", "percent"):
        return val
    return None


def parse_rating_0_100(raw: Any) -> float | None:
    """Parse an explicit [0, 100] rating or return None."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return val if 0.0 <= val <= 100.0 else None


def _derive_pedestrian_allowed(props: Mapping[str, Any]) -> bool | None:
    explicit = props.get("pedestrian_allowed")
    if isinstance(explicit, bool):
        return explicit

    foot = str(props.get("foot", "")).strip().lower()
    access = str(props.get("access", "")).strip().lower()
    if foot in ("no", "private", "discouraged") or access in ("no", "private"):
        return False
    if foot in ("yes", "designated", "permissive"):
        return True

    highway = str(props.get("highway", "")).strip().lower()
    if highway in ("footway", "pedestrian", "path", "steps", "living_street"):
        return True

    sidewalk = str(props.get("sidewalk", "")).strip().lower()
    if sidewalk in ("both", "left", "right", "yes", "separate"):
        return True

    # Do NOT assume an ordinary road centreline has a mapped sidewalk
    return None


def _make_measurement(
    value: float | None,
    unit: MeasurementUnit,
    evidence_id: str,
    method: MeasurementMethod = MeasurementMethod.TAG_DERIVED,
    status: EvidenceStatus = EvidenceStatus.ESTIMATED,
) -> Measurement | None:
    if value is None:
        return None
    return Measurement(
        value=value,
        unit=unit,
        evidence_ids=[evidence_id],
        uncertainty_interval=None,
        method=method,
        status=status,
    )


def import_geojson_pedestrian_network(
    geojson_data: Mapping[str, Any],
    *,
    dataset_id: str = "geojson_imported_micro_v1",
    name: str = "Imported Permitted GeoJSON Pedestrian Network",
    description: str = "Imported GeoJSON LineString pedestrian sample; unmapped fields remain null.",
    source_type: SourceType = SourceType.MANUAL,
    source_reference: str = "local://geojson-import",
    license_id: str = "CC0-1.0",
    attribution: str = "Permitted local GeoJSON sample",
    dataset_mode: DatasetMode = DatasetMode.IMPORTED,
    is_synthetic: bool = False,
    ingested_at: datetime | None = None,
) -> PedestrianNetworkDataset:
    """Validate and convert a WGS84 GeoJSON FeatureCollection into PedestrianNetworkDataset."""
    if geojson_data.get("type") != "FeatureCollection":
        raise ValueError("GeoJSON input must be a FeatureCollection")
    validate_crs_is_wgs84(geojson_data)

    features = geojson_data.get("features")
    if not isinstance(features, list) or not features:
        raise ValueError("GeoJSON FeatureCollection must contain at least one feature")

    now = ingested_at or datetime.now(timezone.utc)
    evidence_id = f"EV_{dataset_id.upper()}_IMPORT"
    evidence_records = [
        Evidence(
            id=evidence_id,
            source_type=source_type,
            source_reference=source_reference,
            license_id=license_id,
            observed_at=None,
            ingested_at=now,
            method="geojson_feature_import",
            confidence=None,
            confidence_basis=None,
            status=EvidenceStatus.ESTIMATED,
            notes="Imported from WGS84 GeoJSON properties; unmapped measurements preserved as null.",
        )
    ]

    nodes_by_id: dict[str, GraphNode] = {}
    segments: list[Segment] = []

    def _get_or_add_node(lon: float, lat: float) -> str:
        lon_v, lat_v = validate_wgs84_lon_lat(lon, lat)
        node_id = f"GJ_{lon_v:.6f}_{lat_v:.6f}"
        if node_id not in nodes_by_id:
            nodes_by_id[node_id] = GraphNode(id=node_id, coordinates=(lon_v, lat_v))
        return node_id

    for idx, feat in enumerate(features, start=1):
        if not isinstance(feat, Mapping):
            raise ValueError(f"Feature #{idx} must be a JSON object")
        geom = feat.get("geometry")
        if not isinstance(geom, Mapping) or geom.get("type") != "LineString":
            raise ValueError(f"Feature #{idx} geometry must be a LineString")
        raw_coords = geom.get("coordinates")
        if not isinstance(raw_coords, list) or len(raw_coords) < 2:
            raise ValueError(f"Feature #{idx} LineString requires >= 2 coordinates")

        if any(not isinstance(c, (list, tuple)) or len(c) < 2 or
               any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in c[:2])
               for c in raw_coords):
            raise ValueError(f"Feature #{idx} requires numeric longitude and latitude pairs")
        coords = [validate_wgs84_lon_lat(c[0], c[1]) for c in raw_coords]
        props = feat.get("properties") or {}
        if not isinstance(props, Mapping):
            raise ValueError(f"Feature #{idx} properties must be an object")

        base_id = str(feat.get("id") or props.get("id") or f"GJ_SEG_{idx}").strip()
        for flag in ("directed", "directed_verified"):
            if props.get(flag) is not None and not isinstance(props[flag], bool):
                raise ValueError(f"{flag} must be a JSON boolean")
        directed = props.get("directed") is True
        pedestrian_allowed = _derive_pedestrian_allowed(props)
        hard_blocked = (
            props.get("hard_blocked_obstruction")
            if isinstance(props.get("hard_blocked_obstruction"), bool)
            else None
        )
        surface_raw = props.get("surface_type") or props.get("surface")
        surface_type = str(surface_raw).strip().lower() if surface_raw else None
        if surface_type is None and str(props.get("highway", "")).strip().lower() == "steps":
            surface_type = "stairs"

        width_val = parse_metric_length_m(props.get("width_m", props.get("width")))
        if width_val is not None and width_val <= 0.0:
            width_val = None
        slope_val = parse_abs_slope_pct(props.get("slope_pct", props.get("incline")))
        step_val = parse_metric_length_m(props.get("step_m", props.get("kerb_height_m")))

        surf_r = parse_rating_0_100(props.get("surface_rating_0_100"))
        obst_r = parse_rating_0_100(props.get("obstacle_rating_0_100"))
        cros_r = parse_rating_0_100(props.get("crossing_rating_0_100"))
        net_r = parse_rating_0_100(props.get("network_rating_0_100"))

        parts: list[tuple[str, list[tuple[float, float]]]]
        if coords[0] == coords[-1] and len(coords) >= 3:
            mid = len(coords) // 2
            parts = [
                (f"{base_id}_a", coords[: mid + 1]),
                (f"{base_id}_b", coords[mid:]),
            ]
        else:
            parts = [(base_id, coords)]

        for seg_id, seg_coords in parts:
            from_id = _get_or_add_node(seg_coords[0][0], seg_coords[0][1])
            to_id = _get_or_add_node(seg_coords[-1][0], seg_coords[-1][1])
            if from_id == to_id:
                continue
            length_m = wgs84_linestring_length_m(seg_coords)
            segments.append(
                Segment(
                    id=seg_id,
                    name=str(props["name"]).strip() if props.get("name") else None,
                    from_node=from_id,
                    to_node=to_id,
                    geometry=GeoJSONLineString(coordinates=seg_coords),
                    length_m=length_m,
                    directed=directed,
                    direction_uncertain=not bool(props.get("directed_verified", False)),
                    pedestrian_allowed=pedestrian_allowed,
                    hard_blocked_obstruction=hard_blocked,
                    surface_type=surface_type,
                    width_m=_make_measurement(
                        width_val, MeasurementUnit.METERS, evidence_id
                    ),
                    slope_pct=_make_measurement(
                        slope_val, MeasurementUnit.PERCENT, evidence_id
                    ),
                    step_m=_make_measurement(
                        step_val, MeasurementUnit.METERS, evidence_id
                    ),
                    surface_rating_0_100=_make_measurement(
                        surf_r, MeasurementUnit.RATING_0_100, evidence_id
                    ),
                    obstacle_rating_0_100=_make_measurement(
                        obst_r, MeasurementUnit.RATING_0_100, evidence_id
                    ),
                    crossing_rating_0_100=_make_measurement(
                        cros_r, MeasurementUnit.RATING_0_100, evidence_id
                    ),
                    network_rating_0_100=_make_measurement(
                        net_r, MeasurementUnit.RATING_0_100, evidence_id
                    ),
                    evidence_refs=[evidence_id],
                    source_type=source_type,
                    notes=str(props["notes"]) if props.get("notes") else None,
                )
            )

    if not segments:
        raise ValueError("GeoJSON import produced zero valid non-loop segments")

    return PedestrianNetworkDataset(
        dataset_id=dataset_id,
        name=name,
        description=description,
        dataset_mode=dataset_mode,
        is_synthetic=is_synthetic,
        attribution=attribution,
        license_id=license_id,
        created_at=now,
        nodes=list(nodes_by_id.values()),
        evidence=evidence_records,
        segments=segments,
    )


def load_sample_geojson_dataset(
    path: Path | str | None = None,
) -> PedestrianNetworkDataset:
    """Load the local permitted GeoJSON sample dataset."""
    sample_path = Path(path) if path is not None else DEFAULT_GEOJSON_SAMPLE_PATH
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    return import_geojson_pedestrian_network(
        payload,
        dataset_id="geojson_sample_micro_v1",
        name="RobotReady Permitted GeoJSON Micro-Sample",
        description=(
            "Small local permitted GeoJSON sample demonstrating explicit sidewalk tags "
            "vs road centrelines without mapped sidewalks (unknown fields stay null)."
        ),
        source_type=SourceType.MANUAL,
        source_reference="local://data/geo_samples/sample_pedestrian_micro_network.geojson",
        license_id="CC0-1.0",
        attribution="RobotReady Project — Local GeoJSON Import Sample (CC0-1.0)",
        dataset_mode=DatasetMode.IMPORTED,
        is_synthetic=False,
    )
