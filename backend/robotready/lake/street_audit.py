"""Offline street proximity for distinct filename coordinates. Never assign a way."""
from collections import defaultdict
from functools import lru_cache
from math import floor
import re

from robotready.providers.geo.photo import local_search
from .street_context import RADIUS, SCALE, read, runs

GROUPS = ("single", "multiple", "none", "missing")
BINS = 50  # 0.001 degree bins inside a 0.05 degree display cell


def bins(left, right, tile):
    # Clip long segments to this tile's bins. Include boundaries conservatively.
    return range(max(tile * BINS, floor(left * SCALE * BINS)),
                 min((tile + 1) * BINS, floor(right * SCALE * BINS)) + 1)


def load_grid(folder, cells, x, y):
    cell = f"{SCALE}-{x}-{y}"
    if cell not in cells:
        return None
    grid = defaultdict(list)
    entries = 0
    try:
        for way, _, coords, _ in runs(folder / (cell + ".json")):
            for a, b in zip(coords, coords[1:]):
                xs = bins(min(a[0], b[0]), max(a[0], b[0]), x)
                ys = bins(min(a[1], b[1]), max(a[1], b[1]), y)
                entries += len(xs) * len(ys)
                if entries > 250_000:
                    return None  # Treat an oversized index as incomplete, never truncate.
                segment = way, a, b
                for i in xs:
                    for j in ys:
                        grid[i, j].append(segment)
    except (OSError, TypeError, ValueError, RecursionError):
        return None
    return grid


def category(lon, lat, grid_for):
    (w, s, e, n), distance = local_search(lon, lat, RADIUS)
    found = set()
    for x in range(floor(w*SCALE), floor(e*SCALE)+1):
        for y in range(floor(s*SCALE), floor(n*SCALE)+1):
            grid = grid_for(x, y)
            # Missing data takes precedence even after two ways have been found.
            if grid is None:
                return "missing"
            if len(found) >= 2:
                continue
            for i in bins(w, e, x):
                for j in bins(s, n, y):
                    for way, a, b in grid.get((i, j), ()):
                        if way not in found and distance(a, b) <= RADIUS:
                            found.add(way)
                            if len(found) >= 2:
                                break
    return "multiple" if len(found) >= 2 else "single" if found else "none"


class StreetPackError(ValueError):
    """No usable local manifest."""


def audit(db, folder, stop=None):
    try:
        manifest = read(folder / "index.json", 1_000_000)
    except (OSError, ValueError, RecursionError) as error:
        raise StreetPackError("Unreadable street manifest") from error
    if (not isinstance(manifest, dict) or manifest.get("version") != 1
            or not isinstance(manifest.get("cells"), list) or not manifest["cells"]
            or not all(isinstance(key, str) for key in manifest["cells"])):
        raise StreetPackError("Regional street pack unavailable")
    digest = manifest.get("source_sha256")
    if digest is not None and (not isinstance(digest, str) or not re.fullmatch("[a-fA-F0-9]{64}", digest)):
        raise StreetPackError("Invalid source digest")
    cells = set(manifest["cells"])

    @lru_cache(maxsize=6)
    def grid_for(x, y):
        return load_grid(folder, cells, x, y)

    def results():
        # Spatial order bounds disk reads even when the archive is randomly ordered.
        rows = db.execute("""SELECT id,lon,lat FROM points
            ORDER BY CAST(lon*? AS INTEGER),CAST(lat*? AS INTEGER),id""", (SCALE, SCALE))
        for key, lon, lat in rows:
            if stop and stop.is_set():
                raise InterruptedError
            yield category(lon, lat, grid_for), key

    try:
        # Materialize results separately so the streaming SELECT sees immutable points.
        with db:
            db.execute("CREATE TEMP TABLE audit(kind TEXT, id INTEGER PRIMARY KEY)")
            db.executemany("INSERT INTO audit VALUES(?,?)", results())
            db.execute("UPDATE points SET street=(SELECT kind FROM audit WHERE audit.id=points.id)")
            db.execute("DROP TABLE audit")
    finally:
        grid_for.cache_clear()
    groups = {key: dict(count=0, bounds=None) for key in GROUPS}
    for key, count, *bounds in db.execute("""SELECT street,count(*),min(lon),min(lat),max(lon),max(lat)
                                           FROM points GROUP BY street"""):
        groups[key] = dict(count=count, bounds=bounds)
    return dict(radius_m=RADIUS, groups=groups, source_sha256=digest,
                assigned=False, routing_evidence=False)
