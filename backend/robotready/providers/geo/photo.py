"""Nearby mapped lines for a camera position. No assignment or physical claims."""
from math import cos, hypot, radians, degrees
from .geometry import EARTH_RADIUS_M, validate_wgs84_lon_lat


def local_search(lon: float, lat: float, radius: float):
    lon, lat = validate_wgs84_lon_lat(lon, lat)
    if not 1 <= radius <= 100 or not 35 <= lat <= 43 or not 25 <= lon <= 46:
        raise ValueError("Expected a Türkiye pilot location and 1–100 m search radius")
    # Local tangent-plane approximation for short distances within Turkish city packs.
    scale = cos(radians(lat))
    dy = degrees(radius / EARTH_RADIUS_M) * 1.01
    dx = dy / scale

    def xy(point):
        return (radians(point[0]-lon)*EARTH_RADIUS_M*scale,
                radians(point[1]-lat)*EARTH_RADIUS_M)

    def distance(a, b):
        x, y = xy(a)
        bx, by = xy(b)
        u, v = bx-x, by-y
        length2 = u*u + v*v
        t = min(1, max(0, -(x*u + y*v)/length2)) if length2 else 0
        return hypot(x+t*u, y+t*v)

    return (lon-dx, lat-dy, lon+dx, lat+dy), distance


def nearby(index, lon: float, lat: float, radius: float = 25):
    bounds, distance = local_search(lon, lat, radius)
    hits = []
    for seg in index.select(*bounds, 5000):
        coords = seg.geometry.coordinates
        d = min(distance(a, b) for a, b in zip(coords, coords[1:]))
        if d <= radius:
            hits.append((d, seg.id))
    hits.sort()
    return dict(radius_m=radius, count=len(hits), assigned=False,
                candidates=[dict(segment_id=s, distance_m=round(d, 1)) for d, s in hits[:10]])


def gps_position(raw: bytes):
    """Read only the camera location. Do not expose any other EXIF fields."""
    from io import BytesIO
    from PIL import Image
    from robotready.providers.vision.base import validate_image_bytes

    validate_image_bytes(raw)
    with Image.open(BytesIO(raw)) as im:
        gps = im.getexif().get_ifd(34853)
    if not gps:
        return None

    def decimal(key, pos, neg, limit):
        ref = gps.get(key-1)
        d, m, s = map(float, gps.get(key, ()))
        if ref not in (pos, neg) or not (0 <= d <= limit and 0 <= m < 60 and 0 <= s < 60):
            raise ValueError("Invalid camera position")
        return (1 if ref == pos else -1) * (d + m/60 + s/3600)

    return validate_wgs84_lon_lat(decimal(4, "E", "W", 180), decimal(2, "N", "S", 90))
