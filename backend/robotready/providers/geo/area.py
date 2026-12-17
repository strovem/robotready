"""Read-only WGS84 envelope queries on an immutable dataset snapshot."""
import sqlite3
from robotready.models import PedestrianNetworkDataset
from .geometry import validate_wgs84_lon_lat


class AreaIndex:
    def __init__(self, dataset: PedestrianNetworkDataset):
        self.dataset = dataset
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute("CREATE VIRTUAL TABLE bounds USING rtree(id, west, east, south, north)")
        self.bounds = []
        for i, seg in enumerate(dataset.segments):
            x, y = zip(*seg.geometry.coordinates)
            self.bounds.append((i, min(x), max(x), min(y), max(y)))
        self.db.executemany("INSERT INTO bounds VALUES (?,?,?,?,?)", self.bounds)
        self.db.commit()

    def select(self, west, south, east, north, limit):
        validate_wgs84_lon_lat(west, south)
        validate_wgs84_lon_lat(east, north)
        if west >= east or south >= north:
            raise ValueError("Expected west < east and south < north in WGS84")
        rows = self.db.execute(
            "SELECT id FROM bounds WHERE east>=? AND west<=? AND north>=? AND south<=? ORDER BY id",
            (west, east, south, north))
        for (idx,) in rows:
            # RTree bounds use outward-rounded floats.
            _, x0, x1, y0, y1 = self.bounds[idx]
            if x0 <= east and x1 >= west and y0 <= north and y1 >= south:
                yield self.dataset.segments[idx]
                limit -= 1
                if not limit:
                    break
