"""Conservative association of a camera with a mapped edge, never a clearance check."""
import json
from collections import defaultdict
from datetime import datetime, timezone
from math import atan2, cos, degrees, radians

from .pose import Pose
from .replay import scene
from robotready.providers.geo import atlas, photo
from robotready.providers.geo.area import AreaIndex
from robotready.providers.geo.geometry import EARTH_RADIUS_M


def inside(pose, bounds):
    w, s, e, n = bounds
    return pose.lon is not None and w <= pose.lon <= e and s <= pose.lat <= n


def reasons(pose, candidates, bounds, panorama=False):
    """Independent review flags, shared by the worker, preflight and private inspector."""
    if pose.lon is None:
        return ["missing_position"]
    if not inside(pose, bounds):
        return ["outside_pack"]
    if not candidates:
        return ["no_nearby_edge"]
    best = candidates[0]
    accuracy = pose.accuracy_m
    flags = ["panorama"] if panorama else []
    if accuracy is None:
        flags.append("missing_accuracy")
    else:
        if accuracy > 10:
            flags.append("low_accuracy")
        if best["distance_m"] > accuracy + 2:
            flags.append("too_far")
        # No clipped pack can rule out an unobserved competitor beyond its boundary.
        margin = best["distance_m"] + 2 * accuracy + 1
        w, s, e, n = bounds
        dy = min(pose.lat - s, n - pose.lat)
        dx = min(pose.lon - w, e - pose.lon) * cos(radians(pose.lat))
        if radians(min(dx, dy)) * EARTH_RADIUS_M <= margin:
            flags.append("near_boundary")
        if len(candidates) > 1 and candidates[1]["distance_m"] <= margin:
            flags.append("competing_edges")
    if best["angle_deg"] is None:
        flags.append("missing_heading")
    elif best["angle_deg"] > 35:
        flags.append("heading_mismatch")
    if abs(pose.pitch or 0) > 55:
        flags.append("steep_pitch")
    flags.extend(key for key in ("junction", "centerline", "side_conflict") if best[key])
    return flags


class Region:
    def __init__(self, key, panorama=False):
        bounds = atlas.catalog()[key]["bbox"]
        dataset = atlas.load_city(key)
        self._populate(dataset, bounds, panorama=panorama)

    @classmethod
    def from_dataset(cls, dataset, bounds, panorama=False):
        instance = cls.__new__(cls)
        instance._populate(dataset, bounds, panorama=panorama)
        return instance

    def _populate(self, dataset, bounds, panorama=False):
        self.panorama = panorama
        self.bounds = bounds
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
        if not inside(pose, self.bounds):
            return "unmatched", None, []
        accuracy = pose.accuracy_m
        # Largest eligible distance is accuracy + 2. Include its entire competition margin.
        radius = min(100, max(25, (accuracy or 0)*3 + 3.1))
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
        if reasons(pose, candidates, self.bounds, self.panorama):
            return "ambiguous", None, candidates
        return "candidate", candidates[0]["segment_id"], candidates


def rematch(db, region, start, limit, batch, pause):
    """Refresh automatic assignments in bounded transactions, retaining manual decisions."""
    seen = changed = 0
    cursor = start
    while seen < limit and not pause.exists():
        rows = db.execute("""SELECT image,pose,status,segment,candidates FROM matches
            JOIN images ON id=image WHERE image>=? AND state='done'
            AND status IN ('candidate','ambiguous') ORDER BY image LIMIT ?""",
            (cursor, min(batch, limit-seen))).fetchall()
        if not rows:
            return dict(examined=seen, changed=changed, next_image=None)
        with db:
            for row in rows:
                status, segment, candidates = region.associate(Pose.model_validate_json(row["pose"]))
                if (row["status"], row["segment"], json.loads(row["candidates"])) != (status, segment, candidates):
                    db.execute("UPDATE matches SET segment=?,status=?,candidates=? WHERE image=?",
                               (segment, status, json.dumps(candidates), row["image"]))
                    changed += 1
                cursor = row["image"] + 1
                seen += 1
    return dict(examined=seen, changed=changed, next_image=cursor)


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
                          **scene(obs)))
    return dict(items=items, truncated=len(rows)>20, conflict={"obstacle", "clear_view"} <= notes,
                routing_evidence=False)
