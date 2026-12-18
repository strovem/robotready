"""Opt-in private camera layer. No raw paths, writes or externally supplied DB paths."""
import base64
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Request
from robotready.lake.inventory import digest, permissions
from robotready.lake.pose import Pose
from robotready.lake.replay import replay
from robotready.lake.spatial import reasons, summary
from robotready.providers.geo import atlas


def register(app, home: Path, get_profile):
    def guard(request):
        if (not request.client or request.client.host not in ("127.0.0.1", "::1")
                or request.url.hostname not in ("localhost", "127.0.0.1", "::1")
                or request.headers.get("x-robotready-local") != "1"
                or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
                or any(k in request.headers for k in ("forwarded", "x-forwarded-for", "cf-connecting-ip"))):
            raise HTTPException(404)

    @app.get("/v1/lake")
    def read(request: Request, region: str, segment: str | None = None, image: int | None = None,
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
                        layers = ["detector"]
                        if pipeline["mode"] == "research":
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
                    return dict(id=image, layers=layers, advisory=advisory, angles=angles, yaw=yaw, preview=preview, status=row["status"], segment=row["segment"],
                                candidates=candidates, pose=pose.model_dump(mode="json"), review_reasons=flags,
                                obstacles=obs["obstacles"], surfaces=obs["surfaces"],
                                models=[dict(id=m["model_id"], revision=m["model_revision"], inferred_at=m.get("inferred_at"),
                                             classes=m["detected_classes"], boxes=m["boxes"],
                                             note=m["uncertainty_note"]) for m in obs["models"]],
                                routing_evidence=False)
                # Drive the join from R-tree, never sort/materialize the entire viewport.
                rows = db.execute("""SELECT i.id,i.pose,m.status FROM locations l
                    CROSS JOIN images i ON i.id=l.id CROSS JOIN matches m ON m.image=i.id
                    WHERE l.east>=? AND l.west<=? AND l.north>=? AND l.south<=?
                    AND i.state='done' AND json_extract(i.pose,'$.lat') BETWEEN ? AND ?
                    AND json_extract(i.pose,'$.lon') BETWEEN ? AND ? LIMIT 101""",
                    (west, east, south, north, south, north, west, east)).fetchall()
                points = []
                for row in rows[:100]:
                    pose = json.loads(row["pose"])
                    points.append(dict(id=row["id"], lat=pose["lat"], lon=pose["lon"], status=row["status"]))
                return dict(points=points, truncated=len(rows)>100)
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, OverflowError):
            raise HTTPException(503, "Local index unavailable") from None
