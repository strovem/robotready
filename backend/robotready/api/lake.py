"""Opt-in private camera layer. Only explicit annotation sessions can append notes."""
import base64
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Request
from robotready.lake.inventory import digest, permissions
from robotready.lake import sidewalks, street_notes
from robotready.lake.pose import Pose
from robotready.lake.replay import replay
from robotready.lake.spatial import reasons, summary
from robotready.providers.geo import atlas


def guard(request):
    if (not request.client or request.client.host not in ("127.0.0.1", "::1")
            or request.url.hostname not in ("localhost", "127.0.0.1", "::1")
            or request.headers.get("x-robotready-local") != "1"
            or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or any(k in request.headers for k in ("forwarded", "x-forwarded-for", "cf-connecting-ip"))):
        raise HTTPException(404)


def register(app, home: Path, get_profile, street_context=None, notes=False):
    @app.get("/v1/lake")
    def read(request: Request, region: str, segment: str | None = None, image: int | None = None,
             layer: Literal["cameras", "sidewalks"] = "cameras", review_report: bool = False,
             overlay: Literal["real", "detector"] | None = None,
             profile_id: str | None = None, yaw: int | None = None, west: float = 25, east: float = 46, south: float = 35, north: float = 43):
        guard(request)
        if region not in atlas.catalog() or not -180 <= west < east <= 180 or not -90 <= south < north <= 90:
            raise HTTPException(422)
        path = home / "index.sqlite"
        try:
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
                db.row_factory = sqlite3.Row
                if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                    raise HTTPException(409)
                cfg = json.loads(db.execute("SELECT document FROM config").fetchone()[0])
                pipeline = cfg["pipeline"]
                if (region != pipeline["region"] or pipeline["network"] != digest(atlas.ROOT/(region+".json"))
                        or permissions(Path(cfg["source"]), Path(cfg["metadata"])).model_dump() != cfg["rights"]):
                    raise HTTPException(409)
                if review_report:
                    if not notes or not street_context or pipeline["mode"] != "surface":
                        raise HTTPException(404)
                    if not cfg["rights"]["previews"] or not cfg["rights"]["inference"]:
                        raise HTTPException(409)
                    from robotready.lake import street_report
                    return street_report.build(db, home, cfg["hash"], street_context)
                if segment:
                    data = summary(db, segment)
                    return replay(data, get_profile(profile_id)) if profile_id is not None else data
                if image is not None:
                    row = db.execute("""SELECT sha,pose,candidates,segment,status,observation FROM images
                        JOIN matches ON image=id JOIN results USING(sha) WHERE id=? AND state='done'""",
                        (image,)).fetchone()
                    if not row:
                        raise HTTPException(404)
                    sha = row["sha"]
                    obs = json.loads(row["observation"])
                    advisory = None
                    if db.execute("SELECT 1 FROM sqlite_master WHERE name='semantic_runs'").fetchone():
                        cached = db.execute("""SELECT status,checks,near FROM semantic
                            JOIN semantic_runs USING(version) WHERE active=1 AND sha=?""", (sha,)).fetchone()
                        if cached:
                            advisory = dict(status=cached[0], checks=json.loads(cached[1] or "[]"),
                                            possible_duplicate=bool(cached[2]))
                    angles = [item["yaw"] for item in obs.get("views", [])]
                    suffix = ""
                    if yaw is not None:
                        if yaw not in angles:
                            raise HTTPException(422, "Unknown panorama angle")
                        obs = obs["views"][angles.index(yaw)]
                        suffix = f"-{yaw}"
                    layers = []
                    if pipeline.get("overlays") and cfg["rights"]["previews"] and (not angles or yaw is not None):
                        layers = [] if pipeline["mode"] == "surface" else ["detector"]
                        if pipeline["mode"] in ("research", "surface"):
                            layers.append("real")
                    if overlay:
                        if overlay not in layers:
                            raise HTTPException(404)
                        suffix += "-" + overlay
                    preview = None
                    if cfg["rights"]["previews"] and re.fullmatch("[0-9a-f]{64}", sha):
                        file = home / "thumbnails" / sha[:2] / (sha+suffix+".jpg")
                        if file.resolve() == file and file.is_file() and file.stat().st_size <= 256000:
                            preview = base64.b64encode(file.read_bytes()).decode()
                    candidates = json.loads(row["candidates"])
                    pose = Pose.model_validate_json(row["pose"])
                    flags = reasons(pose, candidates, atlas.catalog()[region]["bbox"], bool(angles))
                    context = (street_context or {}).get((image, row["pose"]))
                    extra = {"streets": context} if context else {}
                    if notes and context and angles and pipeline["mode"] == "surface":
                        key = street_notes.version(image, sha, row["pose"], cfg["hash"], context)
                        extra["annotation"] = dict(version=key, notes=street_notes.read(home, key))
                    return dict(id=image, **extra, sidewalk_cues=sidewalks.details(db, image, sha),
                                layers=layers, advisory=advisory, angles=angles, yaw=yaw,
                                preview=preview, status=row["status"], segment=row["segment"],
                                candidates=candidates, pose=pose.model_dump(mode="json"), review_reasons=flags,
                                obstacles=obs["obstacles"], surfaces=obs["surfaces"],
                                models=[dict(id=m["model_id"], revision=m["model_revision"], inferred_at=m.get("inferred_at"),
                                             classes=m["detected_classes"], boxes=m["boxes"],
                                             note=m["uncertainty_note"]) for m in obs["models"]],
                                routing_evidence=False)
                # Apply spatial and association filters before truncating the viewport.
                select = """SELECT i.id,i.sha,i.pose,m.status FROM locations l
                    CROSS JOIN images i ON i.id=l.id CROSS JOIN matches m ON m.image=i.id
                    WHERE l.east>=? AND l.west<=? AND l.north>=? AND l.south<=?
                    AND i.state='done' AND json_extract(i.pose,'$.lat') BETWEEN ? AND ?
                    AND json_extract(i.pose,'$.lon') BETWEEN ? AND ?"""
                incomplete = False
                if layer == "sidewalks":
                    w, s, e, n = atlas.catalog()[region]["bbox"]
                    west, south, east, north = max(west, w), max(south, s), min(east, e), min(north, n)
                    select += " AND m.segment IS NULL AND m.status IN ('ambiguous','unmatched')"
                params = (west, east, south, north, south, north, west, east)
                if layer == "sidewalks":
                    if not sidewalks.available(db):
                        return dict(points=[], truncated=False, routing_evidence=False,
                                    manual_only=pipeline["mode"] not in ("research", "surface"),
                                    needs_backfill=pipeline["mode"] in ("research", "surface"))
                    subquery = "SELECT 1 FROM sidewalk_index_v1 v WHERE v.image=i.id AND v.sha=i.sha"
                    if pipeline["mode"] in ("research", "surface"):
                        incomplete = bool(db.execute(select + " AND NOT EXISTS (" + subquery + ") LIMIT 1",
                                                     params).fetchone())
                    select += " AND EXISTS (" + subquery + " AND v.active=1)"
                rows = db.execute(select + " LIMIT 101", params).fetchall()
                points = []
                keys = {}
                for row in rows[:100]:
                    pose = json.loads(row["pose"])
                    point = dict(id=row["id"], lat=pose["lat"], lon=pose["lon"], status=row["status"])
                    context = (street_context or {}).get((row["id"], row["pose"]))
                    if context:
                        point["street_count"] = None if context["incomplete"] else context["count"]
                        if notes:
                            key = street_notes.version(row["id"], row["sha"], row["pose"], cfg["hash"], context)
                            keys[key] = point
                    points.append(point)
                if keys:
                    counts = street_notes.progress(home, keys)
                    for key, point in keys.items():
                        point["reviewed_views"] = counts.get(key, 0)
                result = dict(points=points, truncated=len(rows)>100)
                if notes and street_context:
                    result["review_available"] = True
                if layer == "sidewalks":
                    result.update(needs_backfill=incomplete, routing_evidence=False, manual_only=pipeline["mode"] not in ("research", "surface"))
                return result
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, OverflowError):
            raise HTTPException(503, "Local index unavailable") from None


    if notes and street_context:
        @app.post("/v1/lake/street-notes", include_in_schema=False)
        def append_note(request: Request, region: str, note: street_notes.StreetNote):
            guard(request)
            if request.headers.get("origin") != str(request.base_url).rstrip("/"):
                raise HTTPException(403)
            # Recheck the current rights, view and original thumbnail on every save.
            view = read(request, region, image=note.image, yaw=note.yaw)
            if not view.get("annotation") or not view["preview"]:
                raise HTTPException(409)
            try:
                return street_notes.save(home, note, view["annotation"]["version"], view["streets"])
            except street_notes.Conflict:
                raise HTTPException(409, "Refresh the camera view") from None
            except ValueError:
                raise HTTPException(422, "Invalid selection") from None
            except (sqlite3.Error, OSError):
                raise HTTPException(503, "Review unavailable") from None


def register_inventory(app, inventory):
    from fastapi import Response, Query
    from robotready.lake.coverage import neighbors, viewport

    @app.get("/v1/local/coverage", include_in_schema=False)
    def coverage(request: Request, response: Response, west: float = -180, south: float = -90,
                 east: float = 180, north: float = 90, point: int | None = Query(None, ge=1, le=2**63-1),
                 version: int | None = None, radius: int = Query(35, ge=1, le=150),
                 street: Literal["all", "single", "multiple", "none", "missing"] = "all",
                 sampled: bool = False):
        guard(request)
        response.headers["Cache-Control"] = "private, no-store"
        if not -180 <= west < east <= 180 or not -90 <= south < north <= 90:
            raise HTTPException(422)
        with inventory.lock:
            if point is not None:
                if version != inventory.version:
                    raise HTTPException(409, "Snapshot changed")
                try:
                    return neighbors(inventory.db, point, radius)
                except KeyError:
                    raise HTTPException(404) from None
            if street != "all" and "streets" not in inventory.info:
                raise HTTPException(409, "Street audit disabled")
            if sampled and "sample" not in inventory.info:
                raise HTTPException(409, "Sample plan disabled")
            return dict(**inventory.info, version=inventory.version, failed=inventory.failed,
                        interval=inventory.interval,
                        points=viewport(inventory.db, west, south, east, north, street, sampled))
