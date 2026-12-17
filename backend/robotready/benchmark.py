"""CPU microbenchmark on synthetic serpentine chain. Run on Linux."""
import json
import resource
from time import perf_counter
from .providers.geo.area import AreaIndex
from .providers.geo.synthetic import load_synthetic_dataset
from .core.profiles import get_profile_by_id
from .core.route import plan_route

def run(size=10000):
    ds = load_synthetic_dataset()
    origin = ds.segments[0]
    a = next(node for node in ds.nodes if node.id == origin.from_node)
    lon, lat = a.coordinates
    nodes, segments = [], []
    for i in range(size+1):
        point = (lon + (i//100)*.0001, lat + (i%100 if (i//100)%2 == 0 else 99-i%100)*.0001)
        nodes.append(a.model_copy(update={"id":str(i), "coordinates":point}))
        if i:
            geometry = origin.geometry.model_copy(update={"coordinates":[nodes[-2].coordinates, point]})
            segments.append(origin.model_copy(update={"id":str(i), "from_node":str(i-1), "to_node":str(i),
                                                       "geometry":geometry, "length_m":11.12}))
    ds = type(ds).model_validate({**ds.model_dump(), "segments":segments, "nodes":nodes})
    start = perf_counter()
    index = AreaIndex(ds)
    indexed = perf_counter()
    matches = list(index.select(lon-.0001, lat-.0001, lon+.001, lat+.001, 500))
    queried = perf_counter()
    route = plan_route(ds, "0", str(size), get_profile_by_id("narrow_robot_v1"))
    end = perf_counter()
    assert len(route.segment_ids) == size
    return dict(synthetic_chain_edges=size, matches=len(matches), index_s=indexed-start,
                query_s=queried-indexed, score_and_route_s=end-queried,
                peak_process_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
