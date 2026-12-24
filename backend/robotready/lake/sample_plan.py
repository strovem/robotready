"""Deterministic, memory-bounded stratified geographic sample selector over filename inventories.

Selects unique location candidates across pilot membership and offline OSM street-audit groups
without opening images, sorting the full archive in memory, or feeding AI/routing queues.
"""
from hashlib import sha256
from heapq import heappush, heapreplace
import re

from .street_audit import GROUPS

SCHEMA = "sample-plan-v1"
METHOD = "stratified-grid-v1"
ALLOCATION_RULE = "equal_stratum_waterfill"
DEFAULT_SEED = "robotready-sample-v1"
DEFAULT_BUDGET = 1000
MAX_BUDGET = 1000
CELL_SCALE = 100  # 0.01 degree WGS84 cells; NOT equal-area square metres.
CELL_DEG = 1 / CELL_SCALE
ZONES = ("inside", "outside")
STRATA = tuple(f"{zone}:{group}" for zone in ZONES for group in GROUPS)
OSM_ATTRIBUTION = "© OpenStreetMap contributors · ODbL"
_SEED_RE = re.compile(r"[A-Za-z0-9._:-]{1,64}")


def validate_options(budget, seed):
    if not isinstance(budget, int) or isinstance(budget, bool) or not 1 <= budget <= MAX_BUDGET:
        raise ValueError(f"Budget must be an integer between 1 and {MAX_BUDGET}")
    if not isinstance(seed, str) or not _SEED_RE.fullmatch(seed):
        raise ValueError("Seed must be 1–64 ASCII characters matching [A-Za-z0-9._:-]")


def cell_index(value: float) -> int:
    """Floor(value * 100) matching SQLite CAST(v*100 AS INTEGER) - (v*100 < CAST(v*100 AS INTEGER))."""
    scaled = value * CELL_SCALE
    whole = int(scaled)
    return whole - 1 if scaled < whole else whole


def coord_id(lon: float, lat: float) -> str:
    """Stable coordinate identity independent of paths, formatting, row IDs, and PYTHONHASHSEED."""
    return f"{lat + 0.0!r},{lon + 0.0!r}"


def cell_rank(seed: str, stratum: str, cx: int, cy: int) -> bytes:
    return sha256(f"{METHOD}|{seed}|cell|{stratum}|{cx},{cy}".encode("utf-8")).digest()


def point_rank(seed: str, lon: float, lat: float) -> bytes:
    return sha256(f"{METHOD}|{seed}|pt|{coord_id(lon, lat)}".encode("utf-8")).digest()


class _MaxItem:
    """Invert comparison so Python's min-heap retains the k smallest keys."""
    __slots__ = ("key", "value")

    def __init__(self, key, value):
        self.key, self.value = key, value

    def __lt__(self, other):
        return self.key > other.key


def allocate_strata(counts: dict[str, int], budget: int) -> dict[str, int]:
    """Give every non-empty stratum an equal water-filled share and redistribute surplus."""
    quotas = {stratum: 0 for stratum in STRATA}
    remaining = min(budget, sum(counts.get(stratum, 0) for stratum in STRATA))
    while remaining > 0:
        active = [stratum for stratum in STRATA if quotas[stratum] < counts.get(stratum, 0)]
        if not active:
            break
        share = remaining // len(active)
        if share > 0:
            for stratum in active:
                add = min(share, counts[stratum] - quotas[stratum])
                quotas[stratum] += add
                remaining -= add
        else:
            ordered = sorted(
                active,
                key=lambda s: (quotas[s], -(counts[s] - quotas[s]), STRATA.index(s)),
            )
            for stratum in ordered[:remaining]:
                quotas[stratum] += 1
            remaining = 0
    return quotas


def allocate_cells(cells: list[tuple[bytes, int, int, int]], quota: int) -> list[tuple[int, int, int]]:
    """Round-robin water-fill across cells ordered by (rank, cx, cy) before exhausting any cell."""
    if quota <= 0 or not cells:
        return []
    taken = [0] * len(cells)
    remaining = quota
    while remaining > 0:
        active = [idx for idx, cell in enumerate(cells) if taken[idx] < cell[3]]
        if not active:
            break
        rounds = remaining // len(active)
        if rounds > 0:
            for idx in active:
                add = min(rounds, cells[idx][3] - taken[idx])
                taken[idx] += add
                remaining -= add
        else:
            for idx in active[:remaining]:
                taken[idx] += 1
            remaining = 0
    return [(cells[idx][1], cells[idx][2], taken[idx]) for idx in range(len(cells)) if taken[idx] > 0]


def select(db, budget: int = DEFAULT_BUDGET, seed: str = DEFAULT_SEED, stop=None,
           *, exclude_ids=None) -> dict:
    """Two-pass bounded selection marking points.sampled in the temporary coverage SQLite index."""
    validate_options(budget, seed)
    if db.execute("SELECT 1 FROM points WHERE street IS NULL LIMIT 1").fetchone():
        raise ValueError("Street audit required before stratified sampling")

    candidates = {stratum: 0 for stratum in STRATA}
    candidate_cells = {stratum: 0 for stratum in STRATA}
    cell_heaps: dict[str, list[_MaxItem]] = {stratum: [] for stratum in STRATA}
    excluding = exclude_ids is not None
    filter_sql = " WHERE id NOT IN (SELECT id FROM excluded_points)" if excluding else ""

    try:
        if excluding:
            db.execute("DROP TABLE IF EXISTS excluded_points")
            db.execute("CREATE TEMP TABLE excluded_points(id INTEGER PRIMARY KEY)")
            db.executemany(
                "INSERT OR IGNORE INTO excluded_points VALUES(?)",
                ((int(pid),) for pid in exclude_ids),
            )

        # Pass 1: aggregate by stratum and 0.01° cell in SQLite, keeping at most `budget` cells per stratum.
        rows = db.execute(f"""
            SELECT pilot, street,
                   CAST(lon*100 AS INTEGER) - (lon*100 < CAST(lon*100 AS INTEGER)) AS cx,
                   CAST(lat*100 AS INTEGER) - (lat*100 < CAST(lat*100 AS INTEGER)) AS cy,
                   COUNT(*) AS cnt
            FROM points{filter_sql}
            GROUP BY 1, 2, 3, 4
        """)
        for pilot, street, cx, cy, count in rows:
            if stop and stop.is_set():
                raise InterruptedError
            stratum = f"{'inside' if pilot else 'outside'}:{street}"
            if stratum not in candidates:
                raise ValueError(f"Unknown stratum: {stratum}")
            candidates[stratum] += count
            candidate_cells[stratum] += 1
            key = (cell_rank(seed, stratum, cx, cy), cx, cy)
            heap = cell_heaps[stratum]
            if len(heap) < budget:
                heappush(heap, _MaxItem(key, count))
            elif key < heap[0].key:
                heapreplace(heap, _MaxItem(key, count))

        unique_candidate_cells = db.execute(f"""
            SELECT COUNT(*) FROM (
                SELECT 1 FROM points{filter_sql}
                GROUP BY CAST(lon*100 AS INTEGER) - (lon*100 < CAST(lon*100 AS INTEGER)),
                         CAST(lat*100 AS INTEGER) - (lat*100 < CAST(lat*100 AS INTEGER))
            )
        """).fetchone()[0]

        stratum_quotas = allocate_strata(candidates, budget)
        cell_targets: dict[tuple[int, str, int, int], int] = {}
        selected_cells = {stratum: 0 for stratum in STRATA}
        for stratum in STRATA:
            quota = stratum_quotas[stratum]
            if quota <= 0:
                continue
            pilot_int = 1 if stratum.startswith("inside:") else 0
            street = stratum.split(":", 1)[1]
            ordered_cells = sorted(
                (item.key[0], item.key[1], item.key[2], item.value)
                for item in cell_heaps[stratum]
            )
            allocated = allocate_cells(ordered_cells, quota)
            selected_cells[stratum] = len(allocated)
            for cx, cy, target in allocated:
                cell_targets[(pilot_int, street, cx, cy)] = target

        # Pass 2: stream points once with no ORDER BY; total retained heap entries <= budget <= 1000.
        bucket_heaps: dict[tuple[int, str, int, int], list[_MaxItem]] = {}
        if cell_targets:
            for pid, lon, lat, pilot, street in db.execute(
                f"SELECT id, lon, lat, pilot, street FROM points{filter_sql}"
            ):
                if stop and stop.is_set():
                    raise InterruptedError
                bucket = (pilot, street, cell_index(lon), cell_index(lat))
                target = cell_targets.get(bucket)
                if target is None:
                    continue
                key = (point_rank(seed, lon, lat), lat + 0.0, lon + 0.0)
                heap = bucket_heaps.get(bucket)
                if heap is None:
                    bucket_heaps[bucket] = [_MaxItem(key, pid)]
                elif len(heap) < target:
                    heappush(heap, _MaxItem(key, pid))
                elif key < heap[0].key:
                    heapreplace(heap, _MaxItem(key, pid))
    finally:
        if excluding:
            db.execute("DROP TABLE IF EXISTS excluded_points")

    selected_ids = [item.value for heap in bucket_heaps.values() for item in heap]
    with db:
        db.execute("UPDATE points SET sampled=0")
        if selected_ids:
            db.executemany("UPDATE points SET sampled=1 WHERE id=?", [(pid,) for pid in selected_ids])

    total_locations = sum(candidates.values())
    total_selected = len(selected_ids)
    bounds = None
    if total_selected > 0:
        row = db.execute("SELECT min(lon), min(lat), max(lon), max(lat) FROM points WHERE sampled=1").fetchone()
        bounds = list(row)
    unique_selected_cells = len({(cx, cy) for (_, _, cx, cy) in cell_targets})
    strata = {
        stratum: {
            "candidates": candidates[stratum],
            "selected": stratum_quotas[stratum],
            "candidate_cells": candidate_cells[stratum],
            "selected_cells": selected_cells[stratum],
        }
        for stratum in STRATA
    }
    return {
        "schema": SCHEMA,
        "method": METHOD,
        "allocation_rule": ALLOCATION_RULE,
        "cell_deg": CELL_DEG,
        "equal_area_cells": False,
        "seed": seed,
        "budget": budget,
        "locations": total_locations,
        "selected": total_selected,
        "candidate_cells": unique_candidate_cells,
        "selected_cells": unique_selected_cells,
        "strata": strata,
        "empty_strata": [stratum for stratum in STRATA if candidates[stratum] == 0],
        "missing_map_locations": candidates["inside:missing"] + candidates["outside:missing"],
        "missing_map_selected": stratum_quotas["inside:missing"] + stratum_quotas["outside:missing"],
        "bounds": bounds,
        "pixels_read": False,
        "assigned": False,
        "routing_evidence": False,
        "queued_for_ai": False,
        "direct_city_projection_valid": False,
    }


def export_summary(sample: dict, streets: dict | None = None) -> dict:
    """Explicit allowlist for coordinate-free export. Never include bounds, cells, IDs, or paths."""
    return {
        "schema": sample["schema"],
        "method": sample["method"],
        "allocation_rule": sample["allocation_rule"],
        "cell_deg": sample["cell_deg"],
        "equal_area_cells": False,
        "seed": sample["seed"],
        "budget": sample["budget"],
        "locations": sample["locations"],
        "selected": sample["selected"],
        "candidate_cells": sample["candidate_cells"],
        "selected_cells": sample["selected_cells"],
        "source": OSM_ATTRIBUTION,
        "source_sha256": streets.get("source_sha256") if streets else None,
        "radius_m": streets.get("radius_m") if streets else None,
        "strata": {
            stratum: {
                "candidates": sample["strata"][stratum]["candidates"],
                "selected": sample["strata"][stratum]["selected"],
                "candidate_cells": sample["strata"][stratum]["candidate_cells"],
                "selected_cells": sample["strata"][stratum]["selected_cells"],
            }
            for stratum in STRATA
        },
        "empty_strata": list(sample["empty_strata"]),
        "missing_map_locations": sample["missing_map_locations"],
        "missing_map_selected": sample["missing_map_selected"],
        "pixels_read": False,
        "assigned": False,
        "routing_evidence": False,
        "queued_for_ai": False,
        "direct_city_projection_valid": False,
    }
