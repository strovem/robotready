"""Linux/macOS offline benchmark. No user data accepted."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from robotready.lake import worker
from robotready.lake.inventory import digest
from robotready.lake.store import writer, setup
from robotready.lake.spatial import summary


def fixtures(root, count):
    real = count == 9
    (root / "rights.json").write_text(json.dumps(dict(
        source="web/src/atlas/commons/CREDITS.md" if real else "synthetic",
        license="CC BY-SA 4.0 and CC0 per credits" if real else "generated",
        authorization="local research", local_processing=True, inference=real, previews=True)))
    with (root / "coordinates.jsonl").open("w") as stream:
        if real:
            for rec in json.loads((ROOT / "data/manifests/eskisehir_photos.json").read_text()):
                name = str(rec["page"]) + ".jpg"
                shutil.copyfile(ROOT / "web/src/atlas/commons" / name, root / name)
                assert digest(root / name) == rec["sha256"]
                print(json.dumps(dict(path=name, lat=rec["lat"], lon=rec["lon"])), file=stream)
        else:
            for i in range(count):
                name = f"{i}.png"
                Image.new("RGB", (80, 60), i).save(root / name)
                print(json.dumps(dict(path=name, lat=39.7777717 + i%50*0.00001,
                                      lon=30.5149659, accuracy_m=6, heading=90)), file=stream)


def main(count):
    with tempfile.TemporaryDirectory() as tmp:
        root, home = Path(tmp)/"source", Path(tmp)/"lake"
        root.mkdir()
        fixtures(root, count)
        setup(root, home)
        mode = "research" if count == 9 else "off"
        cfg = worker.configuration(root, "osm_city_eskisehir", mode)
        start = perf_counter()
        with writer(home, cfg) as db:
            info = worker.scan(db, root, count, 32)
            assert info["counts"]["located"] == count
        scanned = perf_counter()
        if count >= 1000:
            child = subprocess.run([sys.executable, __file__, "--interrupt", tmp])
            assert child.returncode == 37
        with writer(home, cfg) as db:
            completed = db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0]
            if count >= 1000:
                assert completed == 32
            assert worker.run(db, home, cfg, count, 32, 2, 0) == count-completed
            end = perf_counter()
            assert db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0] == count
            matches = dict(db.execute("SELECT status,count(*) FROM matches GROUP BY status"))
            db.execute("UPDATE matches SET segment='query_fixture' WHERE image<=25")
            t = perf_counter()
            for _ in range(100):
                summary(db, "query_fixture")
            latency = (perf_counter()-t)*10
            db.rollback()
            timings = {}
            if count == 9:
                for row in db.execute("SELECT observation FROM results"):
                    for model in json.loads(row[0])["models"]:
                        timings.setdefault(model["provider_name"], []).append(model["inference_time_ms"])
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(json.dumps(dict(images=count, mode=mode, scan_s=scanned-start, work_s=end-scanned,
              completed_before_crash=completed, associations=matches, images_min=count*60/(end-start),
              parent_peak_MiB=rss/(1024**2 if sys.platform=="darwin" else 1024),
              derived_bytes=sum(p.stat().st_size for p in home.rglob("*") if p.is_file()),
              query_mean_ms=latency, model_mean_ms={k:sum(v)/len(v) for k,v in timings.items()})))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, choices=[9,100,1000,10000,100000], default=100)
    parser.add_argument("--interrupt", type=Path)
    args = parser.parse_args()
    if args.interrupt:
        base = args.interrupt
        home = base / "lake"
        cfg = worker.configuration(base / "source", "osm_city_eskisehir", "off")
        with writer(home, cfg) as db:
            worker.run(db, home, cfg, 32, 32, 2, 0)
            worker.process = lambda *args: os._exit(37)
            worker.run(db, home, cfg, 32, 32, 1, 0)
    else:
        main(args.count)
