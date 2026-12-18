"""Build display-only street cells from a regional, node-before-way OSM extract."""
from collections import Counter, defaultdict
from hashlib import file_digest
import argparse
import json
from math import floor
from pathlib import Path

MAJOR = {"motorway", "trunk", "primary", "secondary", "tertiary"}
LOCAL = {"unclassified", "residential", "living_street", "pedestrian", "road"}
DETAIL = {"track", "service", "path", "steps", "footway", "cycleway", "bridleway"}


def runs(coords):
    """Missing references break paths. Short runs bound duplication across borders."""
    part = []
    for point in coords:
        if point is None:
            if len(part) >= 2:
                yield part
            part = []
        elif not part or point != part[-1]:
            part.append(point)
            if len(part) == 48:
                yield part
                part = [point]
    if len(part) >= 2:
        yield part


def cells(points, scale):
    """Include both sides of cell boundaries, even if no vertex lies in the cell."""
    result = set()
    for (a, b), (c, d) in zip(points, points[1:]):
        left, right = sorted([floor(b * scale), floor(d * scale)])
        bottom, top = sorted([floor(a * scale), floor(c * scale)])
        for x in range(left, right + 1):
            for y in range(bottom, top + 1):
                result.add(f"{scale}-{x}-{y}")
    return result


def extract(objects):
    nodes, tiles, counts = {}, defaultdict(list), Counter()
    for obj in objects:
        if obj.is_node():
            lat, lon = obj.location.lat, obj.location.lon
            if not (35 <= lat <= 43 and 25 <= lon <= 46):
                raise ValueError("Expected a regional Türkiye extract")
            nodes[obj.id] = (round(lat, 6), round(lon, 6))
            if obj.tags.get("place") in {"town", "village", "neighbourhood", "suburb", "quarter"}:
                name = obj.tags.get("name", "")[:70]
                if name:
                    for scale in (8, 20):
                        key = f"{scale}-{floor(lon * scale)}-{floor(lat * scale)}"
                        tiles[key].append([f"n{obj.id}", 4, name, [nodes[obj.id]]])
            continue
        if not obj.is_way() or obj.tags.get("area") == "yes":
            continue
        kind = obj.tags.get("highway", "").removesuffix("_link")
        if kind in MAJOR:
            level = 0
        elif kind in LOCAL:
            level = 1
        elif kind in DETAIL:
            level = 2
        elif obj.tags.get("waterway") in {"river", "canal"} and "tunnel" not in obj.tags:
            level = 3
        else:
            continue
        name = obj.tags.get("name", "")[:90] if level != 2 else ""
        for i, points in enumerate(runs(nodes.get(n.ref) for n in obj.nodes)):
            if not i and level < 3:
                counts[level] += 1
            # A run can touch multiple cells. Stable keys prevent double painting.
            entry = [f"{obj.id}-{i}", level, name, points]
            for scale in (2, 8, 20)[level if level < 3 else 0:]:
                for key in cells(points, scale):
                    tiles[key].append(entry)
    return tiles, counts


def build(pbf, output):
    import osmium
    if output.exists():
        raise FileExistsError(f"Choose an empty destination (new folder): {output}")
    tiles, counts = extract(osmium.FileProcessor(str(pbf)))
    if not counts:
        raise ValueError("No complete street arcs found")
    with pbf.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    output.mkdir(parents=True)
    for key, data in tiles.items():
        (output / (key + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    manifest = dict(version=1, cells=sorted(tiles), ways=sum(counts.values()),
                    source_sha256=digest, attribution="© OpenStreetMap contributors, ODbL 1.0",
                    license="https://www.openstreetmap.org/copyright")
    (output / "index.json").write_text(json.dumps(manifest), encoding="utf8")
    print(digest, len(tiles), "cells", counts, sum(counts.values()), "ways")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pbf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.pbf, args.output)
