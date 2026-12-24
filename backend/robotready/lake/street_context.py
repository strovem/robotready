"""Private camera context from optional display cells. Never write to the pedestrian graph."""
from collections import defaultdict
import json
from math import floor
from pathlib import Path
import re

from .pose import Pose
from robotready.providers.geo.photo import local_search

RADIUS = 25
SCALE = 20


def read(path, limit):
    if path.resolve() != path or not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Missing or unsafe street cell")
    return json.loads(path.read_text(encoding="utf8"))


def runs(path):
    rows = read(path, 8_000_000)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Invalid street cell")
    for row in rows:
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("Invalid street entry")
        key, level, name, points = row
        if type(level) is not int or level not in range(5) or not isinstance(points, list):
            raise ValueError("Invalid street entry")
        # Detail cells mix footways, steps, tracks and service roads. Never guess which.
        if level not in (0, 1):
            continue
        if not re.fullmatch(r"[0-9]+-[0-9]+", key) or not isinstance(name, str) or not 2 <= len(points) <= 48:
            raise ValueError("Invalid street run")
        coords = [(lon, lat) for lat, lon in points if 35 <= lat <= 43 and 25 <= lon <= 46]
        if len(coords) != len(points):
            raise ValueError("Invalid street coordinates")
        xs, ys = zip(*coords)
        yield key.split("-")[0], name[:90], coords, (min(xs), min(ys), max(xs), max(ys))


def lookup(folder: Path, cameras: dict):
    """Scan each touched detail cell once. Keep distinct OSM ways across split runs."""
    manifest = read(folder / "index.json", 1_000_000)
    if not isinstance(manifest, dict) or manifest.get("version") != 1 or not manifest.get("cells"):
        raise ValueError("Regional street pack unavailable")
    cells = set(manifest["cells"])
    tasks = defaultdict(list)
    missing = set()
    best = defaultdict(dict)
    for key, raw in cameras.items():
        pose = Pose.model_validate_json(raw)
        if pose.lon is None:
            missing.add(key)
            continue
        bounds, distance = local_search(pose.lon, pose.lat, RADIUS)
        w, s, e, n = bounds
        for x in range(floor(w*SCALE), floor(e*SCALE)+1):
            for y in range(floor(s*SCALE), floor(n*SCALE)+1):
                tasks[f"{SCALE}-{x}-{y}"].append((key, bounds, distance))

    for cell, queries in tasks.items():
        try:
            if cell not in cells:
                raise ValueError("Unknown coverage")
            for way, name, coords, (left, bottom, right, top) in runs(folder / (cell + ".json")):
                for key, (w, s, e, n), distance in queries:
                    if right < w or left > e or top < s or bottom > n:
                        continue
                    d = min(distance(a, b) for a, b in zip(coords, coords[1:]))
                    if d <= RADIUS and (way not in best[key] or d < best[key][way][0]):
                        best[key][way] = (d, name, coords)
        except (OSError, ValueError, TypeError):
            missing.update(key for key, _, _ in queries)

    output = {}
    for key, raw in cameras.items():
        ways = sorted(best[key].items(), key=lambda pair: (pair[1][0], pair[0]))
        items = [dict(way=way, name=name, distance_m=round(d, 1),
                      line=[[lat, lon] for lon, lat in coords])
                 for way, (d, name, coords) in ways[:5]]
        output[(key, raw)] = dict(radius_m=RADIUS, source_sha256=manifest.get("source_sha256"),
                                  incomplete=key in missing, count=len(ways),
                                  candidates=items, assigned=False, routing_evidence=False)
    return output
