"""Time the local catalog on a consistent SQLite snapshot without changing the source."""
import argparse
import json
import os
import sqlite3
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter


def benchmark(source: Path):
    with TemporaryDirectory() as directory:
        os.environ.update(ROBOTREADY_PUBLIC_DEMO="0", ROBOTREADY_DB_PATH=":memory:",
                          ROBOTREADY_MODEL_DIR=str(Path(directory) / "empty"))
        from fastapi.testclient import TestClient
        from robotready.api.app import create_app
        from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore

        snapshot = Path(directory) / "copy.sqlite"
        reader = sqlite3.connect(source.resolve().as_uri()+"?mode=ro", uri=True)
        writer = sqlite3.connect(snapshot)
        try:
            reader.backup(writer)
        finally:
            reader.close()
            writer.close()
        store = RobotReadySQLiteStore(snapshot)
        timings = {}
        try:
            with TestClient(create_app(store=store)) as client:
                for endpoint in ("/v1/datasets", "/health"):
                    values = []
                    for _ in range(11):
                        start = perf_counter()
                        response = client.get(endpoint)
                        values.append(round((perf_counter()-start)*1000, 3))
                        response.raise_for_status()
                    timings[endpoint] = dict(first_ms=values[0], warm_median_ms=median(values[1:]),
                                            warm_ms=values[1:])
        finally:
            store.close()
        return timings


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    print(json.dumps(benchmark(parser.parse_args().database), indent=2))
