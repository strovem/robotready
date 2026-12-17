"""Local ODbL pedestrian PBF adapter and Linux benchmark. No network access."""
import argparse
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
from time import perf_counter

import networkx as nx

from robotready.core.profiles import get_profile_by_id
from robotready.core.route import evaluate_dataset_segments, plan_route
from robotready.models import RouteMode
from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore
from .area import AreaIndex
from .osm_importer import (
    EXPLICIT_PEDESTRIAN_HIGHWAYS,
    MOTOR_ONLY_HIGHWAYS,
    RESTRICTED_ACCESS,
    has_unmapped_sidewalk_tag,
    import_osm_json_elements,
)


def is_pedestrian_or_sidewalk_candidate_way(tags) -> bool:
    """Return True for explicit pedestrian ways or roads carrying unmapped sidewalk=* tags."""
    highway = str(tags.get("highway", "")).strip().lower()
    if not highway:
        return False
    if highway in EXPLICIT_PEDESTRIAN_HIGHWAYS:
        return True
    if highway == "cycleway":
        return (tags.get("foot") in {"designated", "yes", "permissive"}
                and tags.get("access") not in RESTRICTED_ACCESS)
    if highway in MOTOR_ONLY_HIGHWAYS:
        return False
    return has_unmapped_sidewalk_tag(tags)


def load_pbf(path: Path, source: str):
    import osmium

    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    elements, nodes, annotations = [], {}, {}
    omitted = Counter()
    for obj in osmium.FileProcessor(path).with_locations():
        if obj.is_node():
            tags = {k: obj.tags[k] for k in ("crossing", "kerb", "barrier", "tactile_paving", "access", "foot")
                    if k in obj.tags}
            if tags:
                annotations[obj.id] = tags
        elif obj.is_way() and is_pedestrian_or_sidewalk_candidate_way(obj.tags):
            if obj.tags.get("area") == "yes":
                omitted["area"] += 1
                continue
            if any(not n.location.valid() for n in obj.nodes):
                omitted["missing_ref"] += 1
                continue
            for n in obj.nodes:
                nodes[n.ref] = dict(type="node", id=n.ref, lon=n.lon, lat=n.lat,
                                    tags=annotations.get(n.ref, {}))
            elements.append(dict(type="way", id=obj.id, nodes=[n.ref for n in obj.nodes],
                                 tags=dict(obj.tags)))
    ds = import_osm_json_elements({"elements": [*nodes.values(), *elements]},
                                  split_edges=True, dataset_id="osm_"+digest[:16],
                                  name="OSM pedestrian extract "+digest[:8],
                                  source_reference=source+"#sha256="+digest)
    return ds, digest, omitted


def benchmark(path, source, database=None):
    import resource
    start = perf_counter()
    ds, digest, omitted = load_pbf(path, source)
    loaded = perf_counter()
    index = AreaIndex(ds)
    indexed = perf_counter()
    x, y = ds.nodes[0].coordinates
    hits = list(index.select(x-.001, y-.001, x+.001, y+.001, 500))
    queried = perf_counter()
    profile = get_profile_by_id("narrow_robot_v1")
    scores = evaluate_dataset_segments(ds, profile)
    scored = perf_counter()
    graph = nx.DiGraph()
    for seg in ds.segments:
        if scores[seg.id].status == "blocked":
            continue
        graph.add_edge(seg.from_node, seg.to_node)
        if not seg.directed:
            graph.add_edge(seg.to_node, seg.from_node)
    components = list(nx.strongly_connected_components(graph))
    largest = max(components, key=len, default=set())
    if len(largest) < 2:
        raise ValueError("No nontrivial exploratory component")
    a = min(largest)
    b = max((dist, n) for n, dist in nx.single_source_shortest_path_length(graph, a).items()
            if n in largest)[1]
    routes = {}
    for mode in RouteMode:
        before = perf_counter()
        route = plan_route(ds, a, b, profile, mode, assessments=scores)
        routes[mode.value] = dict(status=route.status.value, edges=len(route.segment_ids),
                                  length_m=route.length_m, seconds=perf_counter()-before)
    if database:
        store = RobotReadySQLiteStore(database)
        try:
            store.save_dataset(ds)
        finally:
            store.close()
    return dict(source=source, sha256=digest, attribution=ds.attribution, dataset=ds.dataset_id,
                nodes=len(ds.nodes), edges=len(ds.segments), omitted_ways=omitted,
                assessment_counts=Counter(r.status.value for r in scores.values()),
                missing={key: sum(getattr(s, key) is None for s in ds.segments)
                         for key in ("width_m","slope_pct","step_m","hard_blocked_obstruction")},
                tagged_edges={k:sum(k in s.infrastructure_tags or f" {k}=" in (s.notes or "")
                                    for s in ds.segments) for k in ("kerb","crossing","smoothness")},
                largest_exploratory_scc=len(largest), start=a, end=b, routes=routes,
                import_s=loaded-start, index_s=indexed-loaded, query_s=queried-indexed,
                first_node_window_hits_capped_at_500=len(hits), score_s=scored-queried,
                peak_process_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                scope="OSM tag estimates only. Exploratory connectivity is unverified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.path, args.source, args.database), indent=2, ensure_ascii=False))
