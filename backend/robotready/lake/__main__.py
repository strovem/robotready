"""Local operations. Optional explicit loopback VLM for semantic review only."""
import argparse
import json
import os
from time import perf_counter
from pathlib import Path

from .inventory import inventory
from . import sidewalks


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices="names preflight discover scan run status review rematch sidewalks sidewalk-review semantic priorities candidates backup retry relocate".split())
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--home", type=Path, default=os.getenv("ROBOTREADY_LAKE"))
    p.add_argument("--metadata", type=Path, help="Private sidecar directory bound by source_root")
    p.add_argument("--filename-order", choices=["lat-lon", "lon-lat"],
                   help="Opt in to filename coordinates with an explicit axis order")
    p.add_argument("--overlays", action="store_true", help="Save permitted model overlay thumbnails")
    p.add_argument("--panorama", action="store_true", help="Full 2:1 equirectangular source only")
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--region", default="osm_city_eskisehir")
    p.add_argument("--mode", choices=["off", "apache", "research"], default="off")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--retries", type=int, default=1)
    p.add_argument("--image", type=int)
    p.add_argument("--segment")
    p.add_argument("--yaw", type=int)
    p.add_argument("--finding", choices=sidewalks.DECISIONS)
    p.add_argument("--cue", choices=["clear_view", "obstacle"])
    p.add_argument("--neighbors", type=int, default=5)
    p.add_argument("--novelty", type=float, default=0.12)
    p.add_argument("--local-vlm", metavar="MODEL", help="Send thumbnails to trusted loopback server")
    p.add_argument("--vlm-revision")
    p.add_argument("--vlm-port", type=int, default=8080)
    p.add_argument("--retry-semantic", action="store_true")
    a = p.parse_args()
    if a.limit < 1 or not 1 <= a.workers <= 8 or not 1 <= a.batch <= 128 or not 0 <= a.retries <= 5:
        p.error("Check limit, workers (1–8), batch (1–128), retries (0–5)")
    if a.action == "names":
        from robotready.providers.geo import atlas
        from .filenames import report
        from .inventory import EXTENSIONS, files
        try:
            paths = (path for path in files(a.source) if path.suffix.lower() in EXTENSIONS)
            result = report(paths, atlas.catalog(), a.limit, a.filename_order)
        except OSError:
            p.error("Input unavailable")
        print(json.dumps(result))
        return
    if a.action == "preflight":
        if a.limit > 100:
            p.error("Preflight accepts at most 100 images")
        from .preflight import preflight
        try:
            root = a.source.resolve(strict=True)
            metadata = a.metadata.resolve(strict=True) if a.metadata else root
            report = preflight(root, metadata, a.region, a.limit, a.panorama, a.filename_order)
        except OSError:
            report = dict(version=1, decision="blocked", issues=["input_unavailable"])
        print(json.dumps(report))
        raise SystemExit({"sample_ready": 0, "review": 1, "blocked": 2}[report["decision"]])
    root = a.source.resolve(strict=True)
    metadata = a.metadata.resolve(strict=True) if a.metadata else root
    if a.action == "discover":
        print(json.dumps(inventory(root, limit=a.limit, metadata=metadata, filename_order=a.filename_order), ensure_ascii=False))
        return
    if not a.home:
        p.error("Supply --home or ROBOTREADY_LAKE")
    from .store import backup, setup, writer
    from .worker import scan, configuration, run
    from .spatial import Region, rematch, review
    home = a.home.resolve()
    if home == metadata or home in metadata.parents or metadata in home.parents:
        p.error("Metadata and output must be separate directories")
    start = perf_counter()
    if a.action == "relocate":
        import sqlite3
        from .relocate import relocate
        try:
            report = relocate(home, root, metadata)
        except (PermissionError, ValueError, OSError, sqlite3.Error) as exc:
            p.error(str(exc))
        report["seconds"] = round(perf_counter() - start, 4)
        print(json.dumps(report, ensure_ascii=False))
        return
    config = configuration(root, a.region, a.mode, metadata, a.device, a.panorama, a.filename_order, a.overlays)
    setup(root, home)
    report = {}
    with writer(home, config) as db:
        if a.action == "scan":
            report = scan(db, root, a.limit, a.batch, metadata, a.filename_order)
        elif a.action == "run":
            report["attempts"] = run(db, home, config, a.limit, a.batch, a.workers, a.retries)
        elif a.action == "sidewalks":
            from robotready.providers.geo import atlas
            report["indexed"] = sidewalks.populate(db, a.limit, a.batch, home / "PAUSE") if a.mode == "research" else 0
            sidewalks.ensure_index(db)
            report["camera_records"] = sidewalks.coverage(db, atlas.catalog()[a.region]["bbox"])
        elif a.action == "sidewalk-review":
            if not a.image or not a.finding:
                p.error("Supply --image ID and --finding")
            try:
                report.update(sidewalks.annotate(db, a.image, a.yaw, a.finding))
            except ValueError as exc:
                p.error(str(exc))
        elif a.action == "semantic":
            from .semantic import enrich
            from robotready.providers.vision.reasoner import LocalChat
            if a.local_vlm and not a.vlm_revision:
                p.error("Supply --vlm-revision for the local model")
            provider = LocalChat(a.local_vlm, a.vlm_revision, a.vlm_port) if a.local_vlm else None
            report.update(enrich(db, home, config, a.limit, a.neighbors, a.novelty, provider,
                                 retry=a.retry_semantic))
        elif a.action == "priorities":
            from .semantic import review_page
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='semantic_runs'").fetchone():
                p.error("Run semantic first")
            report.update(review_page(db, a.image or 1, min(100, a.limit)))
        elif a.action == "retry":
            with db:
                db.execute("""UPDATE images SET state='pending',attempts=0 WHERE id IN
                    (SELECT id FROM images WHERE state='failed' AND attempts>0 LIMIT ?)""", (a.limit,))
        elif a.action == "backup":
            backup(db, home / "backup.sqlite")
        elif a.action == "rematch":
            area = Region(a.region, panorama=a.panorama)
            try:
                report.update(rematch(db, area, a.image or 1, a.limit, a.batch, home / "PAUSE"))
            finally:
                area.index.db.close()
        elif a.action == "review":
            if not a.segment or not a.image:
                p.error("--image ID --segment ID (or clear) required")
            review(db, a.image, None if a.segment == "clear" else a.segment, a.cue)
        elif a.action == "candidates":
            for row in db.execute("""SELECT image,path,status,segment,candidates FROM matches JOIN images
                ON image=id WHERE image>=? ORDER BY image LIMIT ?""", (a.image or 1, a.limit)):
                print(json.dumps(dict(row)))
        report.update(states=dict(db.execute("SELECT state,count(*) FROM images GROUP BY state")),
                      associations=dict(db.execute("SELECT status,count(*) FROM matches GROUP BY status")),
                      unique_results=db.execute("SELECT count(*) FROM results").fetchone()[0],
                      seconds=round(perf_counter()-start, 4))
        with db:
            db.execute("INSERT INTO events(action,detail) VALUES (?,?)",
                       (a.action, json.dumps(report["states"])))
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
