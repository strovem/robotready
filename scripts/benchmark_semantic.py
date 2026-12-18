"""Nine licensed Commons thumbnails. No private files, downloads or VLM server."""
import json
import sys
import tempfile
from pathlib import Path
from time import perf_counter

from benchmark_lake import fixtures, setup, worker, writer
from robotready.lake.semantic import enrich


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root, home = Path(tmp)/"raw", Path(tmp)/"lake"
        root.mkdir()
        fixtures(root, 9)
        setup(root, home)
        cfg = worker.configuration(root, "osm_city_eskisehir", "research")
        with writer(home, cfg) as db:
            worker.scan(db, root, 9, 3)
            def timed(label, fn):
                start = perf_counter()
                report = fn()
                print(json.dumps(dict(stage=label, seconds=round(perf_counter()-start, 5), result=report)),
                      flush=True)
            timed("cold_cpu", lambda: worker.run(db, home, cfg, 9, 3, 1, 0))
            assert db.execute("SELECT count(*) FROM results").fetchone()[0] == 9
            timed("resume", lambda: worker.run(db, home, cfg, 9, 3, 1, 0))
            timed("without_reuse", lambda: enrich(db, home, cfg, 9, reuse=False))
            timed("with_reuse", lambda: enrich(db, home, cfg, 9))
            timed("resume_semantic", lambda: enrich(db, home, cfg, 9))
            print(json.dumps(dict(matches=dict(db.execute("SELECT status,count(*) FROM matches GROUP BY status")))))
        print(json.dumps(dict(lake_bytes=sum(f.stat().st_size for f in home.rglob("*") if f.is_file()))))
        if sys.platform == "linux":
            import resource
            print(json.dumps(dict(peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))


if __name__ == "__main__":
    main()
