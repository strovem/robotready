"""Temporary, filename-only spatial inventory. Never open source files or infer pose."""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from math import atan2, cos, degrees, radians, sin
import secrets
import sqlite3
from threading import Event, Lock, Thread

from robotready.providers.geo.geometry import haversine_distance_m
from .filenames import ORDERS, parse
from .inventory import EXTENSIONS, files
from . import sample_plan


def pilot_coverage(db, packs, street_groups=None):
    """Count distinct camera coordinates inside inclusive rectangles, never route matches."""
    db.execute("CREATE TEMP TABLE hits(id INTEGER PRIMARY KEY, n INTEGER)")
    regions = []
    for key, pack in sorted(packs.items()):
        w, s, e, n = pack["bbox"]
        db.execute("INSERT INTO hits SELECT p.id,1" + WINDOW +
                   " ON CONFLICT(id) DO UPDATE SET n=n+1", dict(w=w,s=s,e=e,n=n))
        regions.append(dict(id=key, name=pack["name"] + " · " + pack.get("region", "Merkez"),
                            count=db.execute("SELECT changes()").fetchone()[0]))
    inside, overlap = db.execute("SELECT count(*),count(*) FILTER(WHERE n>1) FROM hits").fetchone()
    with db:
        db.execute("UPDATE points SET pilot=1 WHERE id IN (SELECT id FROM hits)")
    db.execute("""CREATE TEMP TABLE gaps AS
        SELECT CAST(lon*100 AS INTEGER) x, CAST(lat*100 AS INTEGER) y, count(*) amount
        FROM points LEFT JOIN hits USING(id) WHERE hits.id IS NULL GROUP BY 1,2""")
    outside = db.execute("SELECT coalesce(sum(amount),0) FROM gaps").fetchone()[0]
    row = db.execute("SELECT x,y,amount FROM gaps ORDER BY amount DESC,x,y LIMIT 1").fetchone()
    if street_groups is not None:
        for group in street_groups.values():
            group["outside"] = 0
        for key, amount in db.execute("""SELECT street,count(*) FROM points
                LEFT JOIN hits USING(id) WHERE hits.id IS NULL GROUP BY street"""):
            street_groups[key]["outside"] = amount
    db.executescript("DROP TABLE gaps; DROP TABLE hits;")
    target = None
    if row:
        x, y, count = row
        target = dict(count=count, bounds=[x/100, y/100, (x+1)/100, (y+1)/100])
    return dict(inside=inside, outside=outside, overlap=overlap, regions=regions, target=target)


def build(paths, order, stop=None, *, streets=None, sample_budget=None,
          sample_seed=sample_plan.DEFAULT_SEED):
    if order not in ORDERS:
        raise ValueError("Explicit axis order required")
    if sample_budget is not None:
        if streets is None:
            raise ValueError("Street audit required for stratified sampling")
        sample_plan.validate_options(sample_budget, sample_seed)
    # Empty SQLite filename creates a private temporary database removed on close.
    db = sqlite3.connect("", check_same_thread=False)
    counts = Counter(images=0, accepted=0)
    try:
        db.executescript("""
            PRAGMA cache_size=-8192;
            PRAGMA temp_store=FILE;
            CREATE TABLE points(id INTEGER PRIMARY KEY, lon REAL, lat REAL, copies INTEGER, street TEXT,
                                pilot INTEGER NOT NULL DEFAULT 0, sampled INTEGER NOT NULL DEFAULT 0,
                                UNIQUE(lon,lat));
            CREATE VIRTUAL TABLE spatial USING rtree(id,w,e,s,n);
        """)

        def positions():
            for path in paths:
                if stop and stop.is_set():
                    raise InterruptedError
                if path.suffix.lower() not in EXTENSIONS:
                    continue
                counts["images"] += 1
                pose, reason = parse(path.stem, order)
                if pose is None:
                    counts[reason] += 1
                    continue
                counts["accepted"] += 1
                yield pose.lon, pose.lat

        with db:
            db.executemany("""INSERT INTO points(lon,lat,copies) VALUES(?,?,1)
                ON CONFLICT(lon,lat) DO UPDATE SET copies=copies+1""", positions())
            db.execute("INSERT INTO spatial SELECT id,lon,lon,lat,lat FROM points")
        unique, *bounds = db.execute("SELECT count(*),min(lon),min(lat),max(lon),max(lat) FROM points").fetchone()
        from robotready.providers.geo.atlas import catalog
        extra = {}
        if streets is not None:
            from .street_audit import audit
            extra["streets"] = audit(db, streets, stop)
        pilots = pilot_coverage(db, catalog(), extra.get("streets", {}).get("groups"))
        if sample_budget is not None:
            extra["sample"] = sample_plan.select(db, sample_budget, sample_seed, stop)
        db.execute("PRAGMA query_only=ON")
        return db, dict(**extra, pilots=pilots, counts=dict(counts), unique=unique, repeated=counts["accepted"]-unique,
                        bounds=bounds if unique else None, order=order, pixels_read=False,
                        scanned_at=datetime.now(timezone.utc).isoformat())
    except BaseException:
        db.close()
        raise


# R-tree bounds round outwards. Recheck exact doubles before clipping.
WINDOW = """ FROM spatial r CROSS JOIN points p ON p.id=r.id
    WHERE r.e>=:w AND r.w<=:e AND r.n>=:s AND r.s<=:n
    AND p.lon BETWEEN :w AND :e AND p.lat BETWEEN :s AND :n"""


def viewport(db, west, south, east, north, street="all", sampled_only=False):
    params = dict(w=west, s=south, e=east, n=north, street=street)
    window = WINDOW if street == "all" else WINDOW + " AND p.street=:street"
    if sampled_only:
        window += " AND p.sampled=1"
    rows = db.execute("SELECT p.id,p.lon,p.lat,p.copies,p.street,p.sampled" + window + " LIMIT 401", params).fetchall()
    if len(rows) <= 400:
        return [dict(id=i, lon=x, lat=y, files=count, locations=1,
                     **({"street": kind} if kind else {}),
                     **({"sampled": True} if sampled else {})) for i,x,y,count,kind,sampled in rows]
    # At most 17 x 13 cells including exact east and north boundary points.
    rows = db.execute("""SELECT min(p.id),avg(lon),avg(lat),sum(copies),count(*),
        min(lon), min(lat), max(lon), max(lat),min(street),min(p.sampled)""" + window + """
        GROUP BY CAST(16*(lon-:w)/(:e-:w) AS INTEGER),CAST(12*(lat-:s)/(:n-:s) AS INTEGER)""", params)
    return [dict(id=i if size == 1 else None, lon=x, lat=y, files=count, locations=size,
                 **({"bounds": bounds} if size > 1 else
                    {**({"street": kind} if kind else {}), **({"sampled": True} if sampled else {})}))
            for i,x,y,count,size,*bounds,kind,sampled in rows]


def neighbors(db, point, radius):
    """Spatial shortlist only. No inferred drive sequence, look direction or sidewalk side."""
    row = db.execute("SELECT lon,lat,copies FROM points WHERE id=?", (point,)).fetchone()
    if not row:
        raise KeyError(point)
    x,y,copies = row
    dy = radius / 110000
    dx = dy / cos(radians(y + dy))
    rows = db.execute("SELECT p.id,p.lon,p.lat,p.copies" + WINDOW + " AND p.id!=:id LIMIT 513",
                      dict(w=x-dx, e=x+dx, s=y-dy, n=y+dy, id=point)).fetchall()
    candidates = []
    for i,lon,lat,count in rows[:512]:
        distance = haversine_distance_m((x,y),(lon,lat))
        if distance > radius:
            continue
        a,b,d = radians(y), radians(lat), radians(lon-x)
        bearing = degrees(atan2(sin(d)*cos(b), cos(a)*sin(b)-sin(a)*cos(b)*cos(d))) % 360
        candidates.append(dict(id=i, lon=lon, lat=lat, files=count, distance_m=round(distance, 2),
                               bearing_deg=round(bearing, 1) % 360 if distance >= 1 else None))
    candidates.sort(key=lambda p: (p["distance_m"], p["id"]))
    return dict(files=copies, candidates=candidates[:8], dense=len(rows)>512,
                more=len(candidates)>8, heading=None, sequence=None, routing_evidence=False)


class Inventory:
    """Only publish completed snapshots. Readers never see a partially rebuilt index."""
    def __init__(self, root, order, interval, *, streets=None, sample_budget=None,
                 sample_seed=sample_plan.DEFAULT_SEED):
        self.streets = streets
        self.sample_budget, self.sample_seed = sample_budget, sample_seed
        self.root, self.order, self.interval = root, order, interval
        self.lock, self.stop = Lock(), Event()
        self.version, self.failed, self.db = secrets.randbits(40), False, None

    def refresh(self):
        db, info = build(files(self.root), self.order, self.stop, streets=self.streets,
                         sample_budget=self.sample_budget, sample_seed=self.sample_seed)
        with self.lock:
            if self.db is not None:
                self.db.close()
            self.db, self.info = db, info
            self.version += 1
            self.failed = False

    def _watch(self):
        while not self.stop.wait(self.interval):
            try:
                self.refresh()
            except (OSError, sqlite3.Error):
                with self.lock:
                    self.failed = True

    @contextmanager
    def running(self):
        self.refresh()
        thread = Thread(target=self._watch, daemon=True) if self.interval else None
        if thread:
            thread.start()
        try:
            yield self
        finally:
            self.stop.set()
            if thread:
                thread.join()
            with self.lock:
                self.db.close()
