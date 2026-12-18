"""Known synthetic geometry probes. No inference or field accuracy claims."""
from math import cos, degrees, radians

import pytest

from robotready.lake.pose import Pose
from robotready.lake.spatial import Region, reasons
from robotready.providers.geo import atlas
from robotready.providers.geo.geometry import EARTH_RADIUS_M
from robotready.providers.geo.osm_importer import import_osm_json_elements


def xy(x, y):
    return dict(lon=30.5 + degrees(x / (EARTH_RADIUS_M * cos(radians(39.77)))),
                lat=39.77 + degrees(y / EARTH_RADIUS_M))


@pytest.fixture
def region(monkeypatch):
    # Two parallel east-west paths, one isolated path, a T and a vehicle road.
    points = [(0,0), (100,0), (0,18), (100,18), (0,100), (100,100),
              (0,200), (50,200), (100,200), (50,250), (0,320), (100,320)]
    nodes = [dict(type="node", id=i, **xy(x, y)) for i, (x, y) in enumerate(points, 1)]
    ways = [dict(type="way", id=i, nodes=ids, tags={"highway": "footway"})
            for i, ids in enumerate([[1,2], [3,4], [5,6], [7,8,9], [8,10]], 1)]
    ways.append(dict(type="way", id=6, nodes=[11,12], tags={"highway":"residential","sidewalk":"left"}))
    graph = import_osm_json_elements(dict(elements=nodes+ways), split_edges=True)
    bbox = [xy(-1,-100)["lon"], xy(-1,-100)["lat"], xy(101,400)["lon"], xy(101,400)["lat"]]
    monkeypatch.setattr(atlas, "load_city", lambda key: graph)
    monkeypatch.setattr(atlas, "catalog", lambda: {"sample":{"bbox":bbox}})
    area = Region("sample")
    yield area
    area.index.db.close()


@pytest.mark.parametrize("x,y,accuracy,heading,status,flags", [
    (50,100,2,90,"candidate",set()),
    (50,100,2,270,"candidate",set()),
    (50,100,2,0,"ambiguous",{"heading_mismatch"}),
    (50,100,None,None,"ambiguous",{"missing_accuracy","missing_heading"}),
    (50,9,9,90,"ambiguous",{"competing_edges"}),
    # First path is 11 m away and the second is 29 m away, outside the old 25 m query.
    (50,-11,10,90,"ambiguous",{"competing_edges"}),
    (25,200,2,90,"ambiguous",{"junction"}),
    (50,320,2,90,"ambiguous",{"centerline"}),
    (50,150,2,90,"unmatched",{"no_nearby_edge"}),
    (1,100,2,90,"ambiguous",{"near_boundary"}),
    (-2,100,2,90,"unmatched",{"outside_pack"}),
])
def test_association_policy(region, x, y, accuracy, heading, status, flags):
    pose = Pose(**xy(x, y), accuracy_m=accuracy, heading=heading)
    result, edge, candidates = region.associate(pose)
    assert result == status
    assert edge == ("OSM_W_3_0" if status == "candidate" else None)
    assert set(reasons(pose, candidates, region.bounds)) == flags
