"""Generated names only. No images, directory traversal or user data."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from robotready.lake.coverage import build, viewport, neighbors


def names(count):
    for i in range(count):
        yield Path(f"{39.75+(i//500)*.0001:.7f}_{30.47+(i%500)*.00012:.7f}_202605.jpg")


def main(count, streets=None):
    start = perf_counter()
    db, info = build(names(count), "lat-lon", streets=streets)
    try:
        built = perf_counter()
        assert info["unique"] == count
        points = viewport(db, 25, 35, 46, 43)
        shown = perf_counter()
        assert sum(p["files"] for p in points) == count and len(points) <= 400
        local = viewport(db, 30.47, 39.75, 30.471, 39.751)
        detail = perf_counter()
        for i in range(1, 101):
            neighbors(db, i, 35)
        end = perf_counter()
        stats = dict(names=count, build_s=round(built-start, 3), overview_ms=round((shown-built)*1000, 2),
                     detail_ms=round((detail-shown)*1000, 2), detail_points=len(local),
                     neighbor_mean_ms=round((end-detail)*10, 3))
        if streets:
            from robotready.lake.pose import Pose
            from robotready.lake.street_context import lookup
            sample = db.execute("SELECT id,lon,lat,street FROM points WHERE (id-1)%?=0 LIMIT 100",
                                (max(1, count//100),)).fetchall()
            cameras = {i: Pose(lon=x, lat=y).model_dump_json() for i, x, y, _ in sample}
            expected = lookup(streets, cameras)
            for i, _, _, group in sample:
                r = expected[i, cameras[i]]
                assert group == ("missing" if r["incomplete"] else
                                 ("none", "single", "multiple")[min(2, r["count"])])
            stats["synthetic_street_counts"] = {
                k: v["count"] for k, v in info["streets"]["groups"].items()}
            stats["reference_checks"] = len(sample)
            assert sum(stats["synthetic_street_counts"].values()) == count
        if sys.platform == "linux":
            import resource
            stats["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(json.dumps(stats))
    finally:
        db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--count", type=int, choices=[1000, 10000, 41527, 179686, 1000000], default=179686)
    p.add_argument("--streets", type=Path, help="Offline street cell folder with index.json")
    args = p.parse_args()
    main(args.count, args.streets.resolve() if args.streets else None)
