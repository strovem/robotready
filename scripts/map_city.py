"""Convert one regional OSM PBF into a bounded, lazy Studio pack."""
import argparse
import json
from pathlib import Path
import re
import osmium

from robotready.providers.geo.atlas import ROOT
from robotready.providers.geo.city import is_pedestrian_or_sidewalk_candidate_way as candidate
from robotready.providers.geo.osm_importer import import_osm_json_elements
from robotready.providers.geo.topology import audit_topology

FIELDS = set("name highway bicycle segregated footway foot access crossing kerb surface barrier tactile_paving "
             "smoothness step_count oneway:foot lit width incline step:height kerb:height construction".split())


def build(path, key, name, source, bbox, region=None):
    if not re.fullmatch("osm_city_[a-z0-9_]+", key):
        raise ValueError("Use an osm_city_ slug")
    west, south, east, north = bbox
    if not (25 <= west < east <= 46 and 35 <= south < north <= 43):
        raise ValueError("Expected a valid Türkiye WGS84 region")
    nodes, ways, places, lines, used = {}, [], {}, [], set()

    def address(tags, point):
        if 'addr:street' in tags and 'addr:housenumber' in tags:
            places[tags['addr:street']+' '+tags['addr:housenumber']] = point

    for o in osmium.FileProcessor(path):
        tags = o.tags
        if o.is_node():
            x, y = o.location.lon, o.location.lat
            if west <= x <= east and south <= y <= north:
                address(tags, [y, x])
                nodes[o.id] = dict(type='node', id=o.id, lat=y, lon=x,
                                   tags={k:v for k,v in tags if k in FIELDS - {'name'}})
            continue
        if not o.is_way() or len(o.nodes) < 2:
            continue
        ids = [n.ref for n in o.nodes]
        if not all(i in nodes for i in ids):
            # Preserve the original adjacency and edge numbering. Never bridge gaps.
            if (region and candidate(tags) and tags.get("area") != "yes"
                    and any(a in nodes and b in nodes for a, b in zip(ids, ids[1:]))):
                used.update(i for i in ids if i in nodes)
                ways.append(dict(type="way", id=o.id, nodes=ids,
                                 tags={k:v for k,v in tags if k in FIELDS or k.startswith("sidewalk")}))
            continue
        points = [[round(nodes[i]['lat'],6), round(nodes[i]['lon'],6)] for i in ids]
        middle = points[len(ids)//2]
        address(tags, middle)
        if 'highway' in tags:
            if 'name' in tags:
                places.setdefault(tags['name'], middle)
            kind = 'artery' if tags['highway'] in ('primary','secondary','tertiary','trunk') else 'street'
            if candidate(tags) and tags.get('area') != 'yes':
                used.update(ids)
                ways.append(dict(type='way', id=o.id, nodes=ids,
                                 tags={k:v for k,v in tags if k in FIELDS or k.startswith('sidewalk')}))
        elif tags.get('natural') == 'water' or tags.get('waterway') == 'riverbank':
            kind = 'water'
        elif tags.get('waterway') in ('river','canal','stream'):
            kind = 'river'
        elif tags.get('leisure') in ('park','garden') or tags.get('landuse') == 'grass':
            kind = 'park'
        elif 'building' in tags:
            kind = 'block'
        else:
            continue
        lines.append([kind, points])
    payload = dict(elements=[*(nodes[i] for i in sorted(used)), *ways])
    ds = import_osm_json_elements(payload, dataset_id=key, name=name, source_reference=source, split_edges=True)
    if not 0 < len(ds.segments) <= 5000:
        raise ValueError("Choose an extract with 1–5000 edges")
    audit = audit_topology(ds)
    if not audit["integrity"]["passed"]:
        raise ValueError(f"Topology integrity check failed: {audit['integrity']}")
    print(len(ds.segments),len(places),len(lines))
    ROOT.mkdir(exist_ok=True)
    meta = dict(name=name, source=source, bbox=bbox)
    if region:
        meta["region"] = region
    for suffix, obj in [('.meta',meta),
                        ('.json',payload),('.context.json',dict(lines=lines,places=places))]:
        (ROOT/(key+suffix)).write_text(json.dumps(obj, ensure_ascii=False, separators=(',',':')), encoding='utf8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('path','key','name','source'):
        p.add_argument(arg)
    p.add_argument('bbox', type=float, nargs=4)
    p.add_argument("--region", help="Named subregion, preserve interior adjacent pairs of partial ways")
    build(**vars(p.parse_args()))
