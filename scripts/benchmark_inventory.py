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


def main(count):
    start = perf_counter()
    db, info = build(names(count), "lat-lon")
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
        if sys.platform == "linux":
            import resource
            stats["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(json.dumps(stats))
    finally:
        db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--count", type=int, choices=[1000, 10000, 179686, 1000000], default=179686)
    main(p.parse_args().count)
