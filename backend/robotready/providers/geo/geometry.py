"""Geodesic metric calculations and CRS validation for WGS84 GeoJSON inputs.

All distance calculations operate in metres using the spherical haversine
formula (mean Earth radius 6,371,008.8 m) rather than degree arithmetic.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

EARTH_RADIUS_M = 6_371_008.8

ACCEPTED_WGS84_CRS_NAMES = {
    "EPSG:4326",
    "OGC:CRS84",
    "URN:OGC:DEF:CRS:OGC:1.3:CRS84",
    "URN:OGC:DEF:CRS:EPSG::4326",
    "WGS84",
}


def validate_crs_is_wgs84(geojson_obj: Mapping[str, Any]) -> None:
    """Reject GeoJSON objects declaring an explicit non-WGS84 CRS."""
    crs = geojson_obj.get("crs")
    if crs is None:
        return
    if not isinstance(crs, Mapping):
        raise ValueError("Invalid GeoJSON 'crs' object")
    props = crs.get("properties")
    if not isinstance(props, Mapping) or "name" not in props:
        raise ValueError("GeoJSON 'crs' must specify properties.name")
    crs_name = str(props["name"]).strip().upper()
    if crs_name not in ACCEPTED_WGS84_CRS_NAMES:
        raise ValueError(
            f"Unsupported CRS '{props['name']}'. RobotReady requires WGS84 (EPSG:4326 / CRS84) longitude, latitude coordinates."
        )


def validate_wgs84_lon_lat(lon: float, lat: float) -> tuple[float, float]:
    """Validate finite WGS84 longitude, latitude bounds."""
    lon_f = float(lon)
    lat_f = float(lat)
    if not (math.isfinite(lon_f) and math.isfinite(lat_f)):
        raise ValueError("Coordinates must be finite numbers")
    if not (-180.0 <= lon_f <= 180.0):
        raise ValueError(f"Longitude {lon_f} out of WGS84 bounds [-180, 180]")
    if not (-90.0 <= lat_f <= 90.0):
        raise ValueError(f"Latitude {lat_f} out of WGS84 bounds [-90, 90]")
    return (lon_f, lat_f)


def haversine_distance_m(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """Compute great-circle distance in metres between two WGS84 [lon, lat] points."""
    lon1, lat1 = validate_wgs84_lon_lat(p1[0], p1[1])
    lon2, lat2 = validate_wgs84_lon_lat(p2[0], p2[1])

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lam / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_M * c


def wgs84_linestring_length_m(coordinates: Sequence[Sequence[float]]) -> float:
    """Compute total geodesic length in metres along a WGS84 LineString."""
    if len(coordinates) < 2:
        raise ValueError("LineString must contain at least 2 coordinates")

    points: list[tuple[float, float]] = []
    for coord in coordinates:
        if len(coord) < 2:
            raise ValueError("Each coordinate must contain at least [lon, lat]")
        points.append(validate_wgs84_lon_lat(coord[0], coord[1]))

    total_m = sum(haversine_distance_m(a, b) for a, b in zip(points, points[1:]))
    if total_m <= 0.0:
        raise ValueError("LineString geodesic length must be > 0 metres")
    return round(total_m, 2)
