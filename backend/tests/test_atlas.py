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
        assert Counter(e['layer'] for e in edges) == dict(blocked=48, unknown=2663)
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
        assert sum(e['layer']=='blocked' for e in edges) > 48
