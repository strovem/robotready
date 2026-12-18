from collections import Counter
from fastapi.testclient import TestClient
from robotready.api.app import create_app

KEY = 'osm_city_eskisehir'
PARAMS = dict(dataset_id=KEY, profile_id='narrow_robot_v1')


def test_city_map_and_routes():
    with TestClient(create_app()) as c:
        assert c.get('/v1/map/cities').json()[KEY]['name'] == 'Eskişehir'
        assert c.get('/v1/map/context', params=dict(dataset_id='../')).status_code == 404
        path = '/v1/map/network'
        edges = c.get(path, params=PARAMS).json()['segments']
        assert Counter(e['layer'] for e in edges) == dict(blocked=61, unknown=2778)
        leads = [e for e in edges if e['candidate']]
        assert len(leads) == 448
        assert all(e['status'] == 'unknown' and e['surface'] for e in leads)
        assert sum(e['shared'] for e in edges) == 128
        assert round(sum(e['length'] for e in leads), 2) == 7652.36
        assert c.get(path, params=dict(**PARAMS, west=190)).status_code == 422
        assert not c.get(path, params=dict(**PARAMS, west=31)).json()['segments']
        points = dict(**PARAMS, start_node='OSM_N_6602157166', end_node='OSM_N_8745779184')
        assert not c.post('/v1/routes/alternatives', json=points).json()['candidates']
        result = c.post('/v1/routes/alternatives', json=dict(**points, mode='exploration_unverified',
                                                             wh_per_km=40, max_candidates=3)).json()
        assert len(result['candidates']) == 3
        assert all(r['unverified_m'] and r['estimated_wh'] for r in result['candidates'])


def test_map_profile_change():
    with TestClient(create_app()) as c:
        base = c.get('/v1/profiles').json()['profiles'][0]
        custom = dict(base, id='atlas_test', height_m=1.1, incompatible_surfaces=['asphalt'])
        assert c.post('/v1/profiles', json=custom).status_code == 201
        edges = c.get('/v1/map/network', params=dict(dataset_id=KEY, profile_id='atlas_test')).json()['segments']
        assert not any(e['candidate'] and e['surface']=='asphalt' for e in edges)
        assert sum(e['layer']=='blocked'  for e in edges) > 61


def test_paved_steps_and_restricted_node_are_not_exploration_shortcuts():
    from robotready.providers.geo.osm_importer import import_osm_json_elements
    from robotready.core.profiles import get_default_profiles
    from robotready.core.route import evaluate_dataset_segments

    nodes = [dict(type='node', id=i, lon=30.5+i/10000, lat=39.77,
                  tags={'access':'private','barrier':'gate'} if i==2 else {}) for i in range(1,6)]
    ways = [dict(type='way', id=10, nodes=[1,2,3,4], tags={'highway':'footway'}),
            dict(type='way', id=11, nodes=[4,5], tags={'highway':'steps','surface':'paving_stones'})]
    ds = import_osm_json_elements(dict(elements=nodes+ways), split_edges=True)
    assert [s.pedestrian_allowed for s in ds.segments] == [False,False,True,True]
    assert ds.segments[-1].infrastructure_tags['surface']=='paving_stones'
    assert ds.segments[-1].surface_type=='stairs'
    for p in get_default_profiles():
        scores=evaluate_dataset_segments(ds,p)
        assert [scores[s.id].status.value for s in ds.segments]==['blocked','blocked','unknown','blocked']


def test_cycleway_needs_explicit_pedestrian_permission():
    from robotready.providers.geo.city import is_pedestrian_or_sidewalk_candidate_way as eligible
    assert eligible(dict(highway='cycleway', foot='designated'))
    assert not eligible(dict(highway='cycleway'))
    assert not eligible(dict(highway='cycleway', foot='no'))
    assert not eligible(dict(highway='cycleway', foot='yes', access='private'))


def test_partition_keeps_interior_pairs_without_bridging_or_renumbering():
    from robotready.providers.geo.osm_importer import import_osm_json_elements
    nodes = [dict(type="node", id=i, lon=30.5+i/10000, lat=39.77)
             for i in (1, 2, 4, 5)]
    way = dict(type="way", id=9, nodes=[0, 1, 2, 3, 4, 5], tags={"highway": "footway"})
    ds = import_osm_json_elements(dict(elements=nodes+[way]), split_edges=True)
    assert [s.id for s in ds.segments] == ["OSM_W_9_1", "OSM_W_9_4"]
    assert all(s.width_m is None for s in ds.segments)


def test_sazova_is_a_distinct_region():
    from robotready.lake.spatial import Region
    index = Region("osm_city_eskisehir_sazova")
    assert len(index.edges) == 1494
    assert index.junctions
    assert not list(index.index.select(30.50, 39.754, 30.547, 39.795, 1))


def test_northern_pilot_context_is_not_pedestrian_evidence():
    key = "osm_city_eskisehir_kuzey"
    with TestClient(create_app()) as c:
        params = dict(dataset_id=key)
        context = c.get("/v1/map/context", params=params).json()
        edges = c.get("/v1/map/network", params=dict(**params, profile_id="narrow_robot_v1")).json()["segments"]
        assert len(edges) == 214
        assert len(context["lines"]) > len(edges)
        assert all(e["layer"] != "compatible" for e in edges)
