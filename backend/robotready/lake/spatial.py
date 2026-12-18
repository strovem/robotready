"""Conservative association of a camera with a mapped edge, never a clearance check."""
import json
from collections import defaultdict
from datetime import datetime, timezone
from math import atan2, cos, degrees, radians

from robotready.providers.geo import atlas, photo
from robotready.providers.geo.area import AreaIndex


class Region:
    def __init__(self, key):
        dataset = atlas.load_city(key)
        self.index = AreaIndex(dataset)
        self.edges = {}
        neighbours = defaultdict(set)
        for edge in dataset.segments:
            if edge.id in self.edges or edge.length_m <= 0 or edge.from_node == edge.to_node:
                raise ValueError("Invalid regional topology")
            self.edges[edge.id] = edge
            neighbours[edge.from_node].add(edge.to_node)
            neighbours[edge.to_node].add(edge.from_node)
        self.junctions = {node for node, links in neighbours.items() if len(links) >= 3}

    def associate(self, pose):
        if pose.lon is None or not (25 <= pose.lon <= 46 and 35 <= pose.lat <= 43):
            return "unmatched", None, []
        accuracy = pose.accuracy_m
        radius = min(100, max(25, (accuracy or 0)*2))
        found = photo.nearby(self.index, pose.lon, pose.lat, radius)
        candidates = found["candidates"]
        if not candidates:
            return "unmatched", None, []
        for item in candidates:
            edge = self.edges[item["segment_id"]]
            a, b = edge.geometry.coordinates[0], edge.geometry.coordinates[-1]
            angle = degrees(atan2((b[0]-a[0])*cos(radians(pose.lat)), b[1]-a[1]))
            delta = None if pose.heading is None else abs((pose.heading-angle+90) % 180-90)
            tags = edge.infrastructure_tags
            side = tags.get("sidewalk")
            item.update(angle_deg=delta, junction=bool({edge.from_node, edge.to_node} & self.junctions),
                        side_conflict=bool(pose.side and side in ("left", "right") and pose.side != side),
                        centerline=tags.get("highway") not in ("footway", "path", "pedestrian", "steps"))
        # Do not let view direction override a plausible parallel street.
        best = candidates[0]
        if (accuracy is None or accuracy > 10 or best["distance_m"] > accuracy + 2
                or best["junction"] or best["centerline"] or best["side_conflict"]
                or best["angle_deg"] is None or best["angle_deg"] > 35
                or abs(pose.pitch or 0) > 55
                or (len(candidates) > 1 and candidates[1]["distance_m"] <= best["distance_m"] + 2*accuracy + 1)):
            return "ambiguous", None, candidates
        return "candidate", best["segment_id"], candidates


def review(db, image, segment, cue):
    row = db.execute("SELECT candidates FROM matches WHERE image=?", (image,)).fetchone()
    if not row or (segment and not any(c["segment_id"] == segment for c in json.loads(row[0]))):
        raise ValueError("Choose a listed candidate or clear")
    with db:
        db.execute("UPDATE matches SET segment=?,status=?,reviewed=? WHERE image=?",
                   (segment, "manual" if segment else "unmatched", cue if segment else None, image))
        db.execute("INSERT INTO events(action,detail) VALUES ('review',?)",
                   (json.dumps([image, segment, cue]),))


def summary(db, segment):
    """Bounded recency sample. Count distinct photos, separate review conflict from AI."""
    rows = db.execute("""SELECT i.id,i.sha,i.pose,m.status,m.reviewed,r.observation
        FROM matches m JOIN images i ON i.id=m.image JOIN results r ON r.sha=i.sha
        WHERE m.segment=? AND i.state='done' ORDER BY m.image DESC LIMIT 21""", (segment,)).fetchall()
    items, seen, notes = [], set(), set()
    now = datetime.now(timezone.utc)
    for row in rows[:20]:
        captured = json.loads(row["pose"])["captured"]
        age = (now - datetime.fromisoformat(captured)).days if captured else None
        if row["reviewed"]:
            notes.add(row["reviewed"])
        if row["sha"] in seen:
            continue
        seen.add(row["sha"])
        obs = json.loads(row["observation"])
        items.append(dict(id=row["id"], association=row["status"], cue=row["reviewed"],
                          age_days=age, stale=None if age is None else age > 365 or age < 0,
                          models=[m["model_id"] for m in obs["models"]],
                          surfaces=obs["surfaces"], obstacles=obs["obstacles"]))
    return dict(items=items, truncated=len(rows)>20, conflict={"obstacle", "clear_view"} <= notes,
                routing_evidence=False)
