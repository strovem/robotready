"""Generated names only. No images, directory traversal or user data."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from robotready.lake.coverage import build, viewport, neighbors
from robotready.lake.sample_plan import DEFAULT_SEED


def names(count):
    for i in range(count):
        yield Path(f"{39.75+(i//500)*.0001:.7f}_{30.47+(i%500)*.00012:.7f}_202605.jpg")


def write_synthetic_streets(folder: Path):
    """Deterministic 20-scale street cells covering single, multiple, none, and missing strata."""
    # Omit 20-609-794 / 20-610-794 so rows within 25 m of lat 39.7500 hit missing neighbor cells.
    cells = ["20-609-795", "20-610-795"]
    (folder / "index.json").write_text(json.dumps(dict(version=1, cells=cells, source_sha256="0" * 64)))
    lines = [
        ["100-0", 1, "Synthetic Single", [[39.7550, 30.4700], [39.7550, 30.5300]]],
        ["200-0", 1, "Synthetic Multi A", [[39.7570, 30.4700], [39.7570, 30.5300]]],
        ["201-0", 0, "Synthetic Multi B", [[39.7572, 30.4700], [39.7572, 30.5300]]],
    ]
    for cell in cells:
        (folder / (cell + ".json")).write_text(json.dumps(lines))
    return folder


def main(count, streets=None, sample_budget=None, sample_seed=DEFAULT_SEED, synthetic_streets=False):
    start = perf_counter()
    db, info = build(names(count), "lat-lon", streets=streets,
                     sample_budget=sample_budget, sample_seed=sample_seed)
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
                     neighbor_mean_ms=round((end-detail)*10, 3),
                     street_fixture="synthetic" if synthetic_streets else ("regional" if streets else None))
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
        if sample_budget is not None:
            plan = info["sample"]
            assert plan["selected"] == min(sample_budget, count)
            s_start = perf_counter()
            s_points = viewport(db, 25, 35, 46, 43, sampled_only=True)
            s_end = perf_counter()
            assert sum(p["locations"] for p in s_points) == plan["selected"]
            stats["sample_budget"] = plan["budget"]
            stats["sample_selected"] = plan["selected"]
            stats["sample_candidate_cells"] = plan["candidate_cells"]
            stats["sample_selected_cells"] = plan["selected_cells"]
            stats["sample_overview_ms"] = round((s_end - s_start) * 1000, 2)
            stats["sample_empty_strata"] = plan["empty_strata"]
            stats["sample_strata"] = {
                k: {"candidates": v["candidates"], "selected": v["selected"]}
                for k, v in plan["strata"].items()
            }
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
    p.add_argument("--synthetic-streets", action="store_true",
                   help="Use temporary synthetic street cells when no regional pack is installed")
    p.add_argument("--sample", type=int, default=None, help="Stratified sample budget (1–1000)")
    p.add_argument("--sample-seed", default=DEFAULT_SEED, help="Deterministic seed for --sample")
    args = p.parse_args()
    if args.streets and args.synthetic_streets:
        p.error("Choose either --streets or --synthetic-streets")
    if args.synthetic_streets:
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_synthetic_streets(Path(tmp))
            main(args.count, folder, args.sample, args.sample_seed, synthetic_streets=True)
    else:
        main(args.count, args.streets.resolve() if args.streets else None,
             args.sample, args.sample_seed, synthetic_streets=False)
