"""Policy-compliant independent OpenStreetMap pedestrian data importer (M2).

- Queries only tiny bounding boxes (<= 0.005 degrees per side; no bulk download).
- Never scrapes Google Maps / Street View / Earth.
- Never assumes a road centreline has a mapped sidewalk (`pedestrian_allowed=None`
  unless explicit foot/sidewalk or pedestrian highway tag is present).
- Retains ODbL-1.0 attribution and leaves unmeasured width/slope/step as None.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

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
from robotready.providers.geo.geojson_importer import (
    parse_abs_slope_pct,
    parse_metric_length_m,
)
from robotready.providers.geo.geometry import (
    validate_wgs84_lon_lat,
    wgs84_linestring_length_m,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OSM_RAW_PATH = REPO_ROOT / "data" / "osm" / "sultanahmet_micro_osm.json"
DEFAULT_OSM_DATASET_PATH = (
    REPO_ROOT / "data" / "osm" / "sultanahmet_pedestrian_dataset.json"
)

MAX_BBOX_SPAN_DEG = 0.005
DEFAULT_SULTANAHMET_BBOX = (28.9775, 41.0078, 28.9785, 41.0086)

RESTRICTED_ACCESS = {"no", "private", "permit", "customers", "use_sidepath"}

EXPLICIT_PEDESTRIAN_HIGHWAYS = {
    "footway",
    "pedestrian",
    "path",
    "living_street",
    "steps",
}
MOTOR_ONLY_HIGHWAYS = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
}


class OSMProviderUnavailableError(RuntimeError):
    """Raised when the public OSM API cannot be reached or returns an error."""


def fetch_osm_bbox(
    min_lon: float,
    min_lat: float,
    max_lon: float,
    max_lat: float,
    *,
    timeout_s: float = 10.0,
    base_url: str = "https://api.openstreetmap.org/api/0.6/map.json",
) -> dict[str, Any]:
    """Fetch a small policy-compliant OSM 0.6 JSON bounding box."""
    validate_wgs84_lon_lat(min_lon, min_lat)
    validate_wgs84_lon_lat(max_lon, max_lat)
    if min_lon >= max_lon or min_lat >= max_lat:
        raise ValueError("Invalid bounding box: min must be strictly less than max")
    if (max_lon - min_lon) > MAX_BBOX_SPAN_DEG or (max_lat - min_lat) > MAX_BBOX_SPAN_DEG:
        raise ValueError(
            f"Bounding box exceeds policy limit of {MAX_BBOX_SPAN_DEG} degrees per side"
        )

    bbox_str = f"{min_lon},{min_lat},{max_lon},{max_lat}"
    headers = {
        "User-Agent": "RobotReady-ResearchPrototype/0.1 (ODbL micro-area test)"
    }
    try:
        response = httpx.get(
            base_url,
            params={"bbox": bbox_str},
            headers=headers,
            timeout=timeout_s,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OSMProviderUnavailableError(
            f"Unable to fetch OSM data from '{base_url}': {exc}"
        ) from exc

    if not isinstance(payload, dict) or "elements" not in payload:
        raise OSMProviderUnavailableError("OSM API response missing 'elements' array")
    return payload


def has_unmapped_sidewalk_tag(tags: Mapping[str, Any]) -> bool:
    """Return True when a road carries an unmapped sidewalk=* tag without foot prohibition."""
    foot = str(tags.get("foot", "")).strip().lower()
    access = str(tags.get("access", "")).strip().lower()
    if foot in RESTRICTED_ACCESS or access in RESTRICTED_ACCESS:
        return False

    sidewalk = str(tags.get("sidewalk", "")).strip().lower()
    side_vals = [
        str(tags.get(key, "")).strip().lower()
        for key in ("sidewalk:both", "sidewalk:left", "sidewalk:right")
    ]
    if sidewalk == "separate" or "separate" in side_vals:
        return False
    if sidewalk in ("both", "left", "right", "yes"):
        return True
    return any(val in ("yes", "designated", "permissive") for val in side_vals)


def is_pedestrian_or_sidewalk_candidate_way(tags: Mapping[str, Any]) -> bool:
    """Return True for explicit pedestrian ways or roads carrying unmapped sidewalk=* tags."""
    highway = str(tags.get("highway", "")).strip().lower()
    area = str(tags.get("area", "")).strip().lower()
    if not highway or area == "yes":
        return False
    if highway in EXPLICIT_PEDESTRIAN_HIGHWAYS:
        return True
    if highway == "cycleway":
        foot = str(tags.get("foot", "")).strip().lower()
        access = str(tags.get("access", "")).strip().lower()
        return foot in {"designated", "yes", "permissive"} and access not in RESTRICTED_ACCESS
    if highway in MOTOR_ONLY_HIGHWAYS:
        return False
    return has_unmapped_sidewalk_tag(tags)


def _osm_pedestrian_allowed(tags: Mapping[str, Any]) -> tuple[bool | None, str | None]:
    foot = str(tags.get("foot", "")).strip().lower()
    access = str(tags.get("access", "")).strip().lower()
    if foot in RESTRICTED_ACCESS or access in RESTRICTED_ACCESS:
        return False, None
    if foot in ("yes", "designated", "permissive"):
        return True, None

    highway = str(tags.get("highway", "")).strip().lower()
    if highway in EXPLICIT_PEDESTRIAN_HIGHWAYS:
        return True, None

    sidewalk = str(tags.get("sidewalk", "")).strip().lower()
    side_vals = [
        str(tags.get(key, "")).strip().lower()
        for key in ("sidewalk:both", "sidewalk:left", "sidewalk:right")
    ]
    if sidewalk == "separate" or "separate" in side_vals:
        return (
            None,
            "OSM sidewalk=separate indicates sidewalk is mapped as a separate footway; carriageway passability unverified.",
        )

    if has_unmapped_sidewalk_tag(tags):
        return (
            None,
            "OSM road with sidewalk tag (not separately mapped); included as unknown candidate segment requiring verification.",
        )

    return (
        None,
        "OSM road centreline without mapped sidewalk/foot tags; pedestrian passability unknown.",
    )


def _osm_hard_obstruction(tags: Mapping[str, Any]) -> bool | None:
    barrier = str(tags.get("barrier", "")).strip().lower()
    if barrier in ("wall", "fence", "bollard", "chain", "gate"):
        # Presence of a barrier on a way is flagged when impassable; bollards may still require inspection.
        if barrier in ("wall", "fence"):
            return True
        return None
    if str(tags.get("construction", "")).strip():
        return True
    highway = str(tags.get("highway", "")).strip().lower()
    if highway == "construction":
        return True
    if highway in EXPLICIT_PEDESTRIAN_HIGHWAYS:
        # Assume no hard total obstruction flag only if not marked under construction; wait: unknown unless observed!
        return None
    return None


def import_osm_json_elements(
    osm_payload: Mapping[str, Any],
    *,
    split_edges: bool = False,
    pedestrian_only: bool = False,
    dataset_id: str = "osm_sultanahmet_pedestrian_v1",
    name: str = "Imported OSM Pedestrian Micro-Area (Sultanahmet)",
    source_reference: str = "https://api.openstreetmap.org/api/0.6/map.json?bbox=28.9775,41.0078,28.9785,41.0086",
    ingested_at: datetime | None = None,
) -> PedestrianNetworkDataset:
    """Convert raw OSM 0.6 JSON elements into a validated PedestrianNetworkDataset."""
    elements = osm_payload.get("elements")
    if not isinstance(elements, list):
        raise ValueError("OSM payload must contain an 'elements' list")

    raw_nodes: dict[int, tuple[float, float]] = {}
    raw_ways: list[Mapping[str, Any]] = []
    for elem in elements:
        if not isinstance(elem, Mapping):
            continue
        etype = elem.get("type")
        if etype == "node" and "id" in elem and "lon" in elem and "lat" in elem:
            raw_nodes[int(elem["id"])] = validate_wgs84_lon_lat(
                elem["lon"], elem["lat"]
            )
        elif etype == "way" and "id" in elem:
            raw_ways.append(elem)

    now = ingested_at or datetime.now(timezone.utc)
    ev_tag_id = f"EV_{dataset_id.upper()}_TAGS"
    ev_unmeasured_id = f"EV_{dataset_id.upper()}_UNMEASURED"
    evidence = [
        Evidence(
            id=ev_tag_id,
            source_type=SourceType.OSM,
            source_reference=source_reference,
            license_id="ODbL-1.0",
            observed_at=None,
            ingested_at=now,
            method="osm_0_6_tag_import",
            confidence=None,
            confidence_basis=None,
            status=EvidenceStatus.ESTIMATED,
            notes="Derived from OpenStreetMap tags; missing physical attributes are never invented.",
        ),
        Evidence(
            id=ev_unmeasured_id,
            source_type=SourceType.OSM,
            source_reference=source_reference,
            license_id="ODbL-1.0",
            observed_at=None,
            ingested_at=now,
            method="unmeasured_osm_tag_absence",
            confidence=None,
            confidence_basis=None,
            status=EvidenceStatus.UNKNOWN,
            notes="Physical metric attributes absent in OSM tags remain null (unknown).",
        ),
    ]

    nodes_used: dict[str, GraphNode] = {}
    segments: list[Segment] = []

    def _register_node(osm_node_id: int) -> str:
        nid = f"OSM_N_{osm_node_id}"
        if nid not in nodes_used:
            nodes_used[nid] = GraphNode(id=nid, coordinates=raw_nodes[osm_node_id])
        return nid

    node_tags = {int(e["id"]): e["tags"] for e in elements if isinstance(e, Mapping)
                 and e.get("type") == "node" and "id" in e and isinstance(e.get("tags"), Mapping)}
    for way in raw_ways:
        tags = way.get("tags") or {}
        if not isinstance(tags, Mapping) or "highway" not in tags:
            continue
        highway = str(tags["highway"]).strip().lower()
        if highway in MOTOR_ONLY_HIGHWAYS:
            continue
        if pedestrian_only and not is_pedestrian_or_sidewalk_candidate_way(tags):
            continue

        way_node_ids = [int(nid) for nid in way.get("nodes", [])]
        if not split_edges and any(nid not in raw_nodes for nid in way_node_ids):
            # Do not invent a straight connection across an incomplete extract.
            continue
        if len(way_node_ids) < 2:
            continue

        way_id = int(way["id"])
        ped_allowed, road_note = _osm_pedestrian_allowed(tags)
        hard_obs = _osm_hard_obstruction(tags)

        surface_raw = tags.get("surface")
        surface_type = str(surface_raw).strip().lower() if surface_raw else None
        # Retain the material in infrastructure_tags, but a paved staircase is
        # still stairs for the profile's categorical incompatibility check.
        if highway == "steps":
            surface_type = "stairs"

        if highway in EXPLICIT_PEDESTRIAN_HIGHWAYS:
            width_val = parse_metric_length_m(tags.get("width"))
        else:
            sidewalk_widths = [
                parsed
                for key in (
                    "sidewalk:width",
                    "sidewalk:both:width",
                    "sidewalk:left:width",
                    "sidewalk:right:width",
                )
                if (parsed := parse_metric_length_m(tags.get(key))) is not None
                and parsed > 0.0
            ]
            width_val = min(sidewalk_widths) if sidewalk_widths else None
        if width_val is not None and width_val <= 0.0:
            width_val = None
        slope_val = parse_abs_slope_pct(tags.get("incline"))
        step_val = parse_metric_length_m(
            tags.get("kerb:height") or tags.get("step:height")
        )

        oneway = str(tags.get("oneway:foot", "")).strip().lower()
        if oneway == "-1":
            way_node_ids.reverse()
        directed = oneway in ("yes", "1", "true", "-1")

        # Split closed rings at midpoint so segments never form invalid self-loops
        if way_node_ids[0] == way_node_ids[-1]:
            if len(way_node_ids) < 3:
                continue
            mid = len(way_node_ids) // 2
            chunks = [
                (f"OSM_W_{way_id}_a", way_node_ids[: mid + 1]),
                (f"OSM_W_{way_id}_b", way_node_ids[mid:]),
            ]
        else:
            chunks = [(f"OSM_W_{way_id}", way_node_ids)]

        if split_edges:
            chunks = [(f"OSM_W_{way_id}_{i}", [a, b])
                      for i, (a, b) in enumerate(zip(way_node_ids, way_node_ids[1:]))
                      if a in raw_nodes and b in raw_nodes]
        for seg_id, chunk_nids in chunks:
            if chunk_nids[0] == chunk_nids[-1]:
                continue
            coords = [raw_nodes[nid] for nid in chunk_nids]
            if len(set(coords)) < 2:
                continue
            length_m = wgs84_linestring_length_m(coords)
            from_id = _register_node(chunk_nids[0])
            to_id = _register_node(chunk_nids[-1])
            seg_ev_refs = [ev_tag_id, ev_unmeasured_id]
            notes_parts = [f"OSM highway={highway}"]
            chunk_access = ped_allowed
            chunk_obstruction = hard_obs
            endpoint_tags = {}
            for nid in chunk_nids:
                attrs = node_tags.get(nid, {})
                # Restrictions belong to incident edges only. The public routing
                # scenario has no owner, customer or permit credentials.
                if any(str(attrs.get(k, "")).strip().lower() in RESTRICTED_ACCESS for k in ("access", "foot")):
                    chunk_access = False
                if _osm_hard_obstruction(attrs) is True:
                    chunk_obstruction = True
                for key in ("crossing", "kerb", "barrier", "tactile_paving", "access", "foot"):
                    if key in attrs:
                        endpoint_tags[f"node:{nid}:{key}"] = str(attrs[key])
                        notes_parts.append(f"node {nid} {key}={attrs[key]}")
            if road_note:
                notes_parts.append(road_note)

            segments.append(
                Segment(
                    id=seg_id,
                    name=str(tags["name"]).strip() if tags.get("name") else None,
                    from_node=from_id,
                    to_node=to_id,
                    geometry=GeoJSONLineString(coordinates=coords),
                    length_m=length_m,
                    directed=directed,
                    direction_uncertain=oneway not in ("yes", "1", "true", "-1", "no", "0", "false"),
                    infrastructure_tags={**endpoint_tags, **{k: str(tags[k]) for k in (
                        "highway", "footway", "sidewalk", "sidewalk:both",
                        "sidewalk:left", "sidewalk:right", "sidewalk:width",
                        "sidewalk:both:width", "sidewalk:left:width",
                        "sidewalk:right:width", "crossing", "kerb", "surface",
                        "smoothness", "step_count", "barrier", "oneway:foot",
                        "lit", "tactile_paving", "access", "foot", "bicycle", "segregated",
                    ) if k in tags}},
                    pedestrian_allowed=chunk_access,
                    hard_blocked_obstruction=chunk_obstruction,
                    surface_type=surface_type,
                    width_m=(
                        Measurement(
                            value=width_val,
                            unit=MeasurementUnit.METERS,
                            evidence_ids=[ev_tag_id],
                            method=MeasurementMethod.TAG_DERIVED,
                            status=EvidenceStatus.ESTIMATED,
                        )
                        if width_val is not None
                        else None
                    ),
                    slope_pct=(
                        Measurement(
                            value=slope_val,
                            unit=MeasurementUnit.PERCENT,
                            evidence_ids=[ev_tag_id],
                            method=MeasurementMethod.TAG_DERIVED,
                            status=EvidenceStatus.ESTIMATED,
                        )
                        if slope_val is not None
                        else None
                    ),
                    step_m=(
                        Measurement(
                            value=step_val,
                            unit=MeasurementUnit.METERS,
                            evidence_ids=[ev_tag_id],
                            method=MeasurementMethod.TAG_DERIVED,
                            status=EvidenceStatus.ESTIMATED,
                        )
                        if step_val is not None
                        else None
                    ),
                    surface_rating_0_100=None,
                    obstacle_rating_0_100=None,
                    crossing_rating_0_100=None,
                    network_rating_0_100=None,
                    evidence_refs=seg_ev_refs,
                    source_type=SourceType.OSM,
                    notes="; ".join(notes_parts),
                )
            )

    if not segments:
        raise ValueError("OSM payload contained zero valid pedestrian/road highway ways")

    return PedestrianNetworkDataset(
        dataset_id=dataset_id,
        name=name,
        description=(
            "Imported from OpenStreetMap. Missing width, slope, "
            "step, obstruction, and unmapped road sidewalk fields remain explicitly null (unknown)."
        ),
        dataset_mode=DatasetMode.IMPORTED,
        is_synthetic=False,
        attribution="© OpenStreetMap contributors (ODbL-1.0)",
        license_id="ODbL-1.0",
        created_at=now,
        nodes=list(nodes_used.values()),
        evidence=evidence,
        segments=segments,
    )


def load_imported_osm_dataset(
    path: Path | str | None = None,
) -> PedestrianNetworkDataset | None:
    """Load the cached local ODbL OSM micro-area dataset if present on disk."""
    dataset_path = Path(path) if path is not None else DEFAULT_OSM_DATASET_PATH
    if not dataset_path.exists():
        return None
    return PedestrianNetworkDataset.model_validate_json(
        dataset_path.read_text(encoding="utf-8")
    )


def fetch_and_store_sultanahmet_micro_osm() -> PedestrianNetworkDataset:
    """Fetch tiny Sultanahmet OSM micro-area and store raw + converted JSON locally."""
    min_lon, min_lat, max_lon, max_lat = DEFAULT_SULTANAHMET_BBOX
    raw_payload = fetch_osm_bbox(min_lon, min_lat, max_lon, max_lat)
    DEFAULT_OSM_RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_OSM_RAW_PATH.write_text(
        json.dumps(raw_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    dataset = import_osm_json_elements(
        raw_payload,
        dataset_id="osm_sultanahmet_pedestrian_v1",
        name="Sultanahmet Pedestrian Micro-Area (OSM ODbL-1.0)",
        source_reference=(
            f"https://api.openstreetmap.org/api/0.6/map.json?bbox="
            f"{min_lon},{min_lat},{max_lon},{max_lat}"
        ),
    )
    DEFAULT_OSM_DATASET_PATH.write_text(
        dataset.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return dataset
