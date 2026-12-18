"""Measure the private viewport API with synthetic camera metadata only, no image I/O."""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from robotready.lake.store import setup, writer
from robotready.lake.worker import configuration

REGION = "osm_city_eskisehir"
BOXES = {
    "dense": (30.50, 39.77, 30.53, 39.79),
    "sparse": (30.500001, 39.770001, 30.500099, 39.770099),
    "empty": (30.51, 39.75, 30.52, 39.76),
}


def seed(db, count):
    """Insert just the three tables used by the viewport, in fixed-size batches."""
    for offset in range(0, count, 1000):
        points = [(i+1, 30.50 + (i % 1000)*0.00002, 39.77 + (i // 1000)*0.000015)
                  for i in range(offset, offset+1000)]
        with db:
            db.executemany("""INSERT INTO images(id,path,metadata,pose,state)
                VALUES (?,?,'{}',?,'done')""",
                ((i, str(i), json.dumps(dict(lon=x, lat=y))) for i, x, y in points))
            db.executemany("INSERT INTO locations VALUES (?,?,?,?,?)",
                           ((i,x,x,y,y) for i,x,y in points))
            db.executemany("INSERT INTO matches(image,status) VALUES (?,'ambiguous')",
                           ((i,) for i,_,_ in points))


def measure(client, bounds, expected):
    params = dict(region=REGION, **dict(zip(("west","south","east","north"), bounds)))
    durations = []
    for _ in range(50):
        start = perf_counter()
        response = client.get("/v1/lake", params=params, headers={"x-robotready-local":"1"})
        response.raise_for_status()
        data = response.json()
        durations.append((perf_counter()-start)*1000)
        if len(data["points"]) != min(expected, 100) or data["truncated"] != (expected > 100):
            raise RuntimeError("Viewport count or truncation mismatch")
        for point in data["points"]:
            if not (bounds[0] <= point["lon"] <= bounds[2] and bounds[1] <= point["lat"] <= bounds[3]):
                raise RuntimeError("Point outside requested bounds")
    return dict(median_ms=round(median(durations), 3), p95_ms=round(sorted(durations)[47], 3),
                returned=len(data["points"]), truncated=data["truncated"])


def main(count):
    with TemporaryDirectory() as tmp:
        root, home = Path(tmp)/"generated", Path(tmp)/"index"
        root.mkdir()
        (root / "rights.json").write_text(json.dumps(dict(source="synthetic grid",
            license="owned", authorization="test only", local_processing=True)))
        setup(root, home)
        cfg = configuration(root, REGION, "off")
        with writer(home, cfg) as db:
            seed(db, count)
        env = dict(ROBOTREADY_LAKE=str(home), ROBOTREADY_LOCAL_PREVIEW="1",
                   ROBOTREADY_PUBLIC_DEMO="0", ROBOTREADY_DB_PATH=":memory:")
        with patch.dict(os.environ, env):
            from robotready.api.app import create_app
            with TestClient(create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 4444)) as client:
                expected = dict(dense=count, sparse=24, empty=0)
                results = {k:measure(client, b, expected[k]) for k,b in BOXES.items()}
        print(json.dumps(dict(synthetic_metadata_only=count, requests_per_box=50, boxes=results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, choices=(10000, 100000, 1000000), default=10000)
    main(parser.parse_args().count)
