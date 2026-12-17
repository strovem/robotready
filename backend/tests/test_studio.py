from fastapi.testclient import TestClient
from robotready.api.app import create_app

client = TestClient(create_app())


def test_review_conflict_isolated():
    url = "/v1/segments/S01/review"
    base = client.post(url, json={}).json()
    assert base["decision"] == "compatible"
    item = base["inputs"]["width_m"][0]
    assert item["quality"] == "simulated"
    m = dict(item["measurement"], value=.1, uncertainty_interval=None, evidence_ids=["second"])
    e = dict(base["sources"][0], id="second", status=m["status"])
    payload = {"observations": [dict(evidence=e, measurement=m, feature="width_m")]}
    result = client.post(url, json=payload).json()
    assert result["conflicts"] == ["width_m"] and result["decision"] == "unknown"
    assert result["baseline"]["status"] == "compatible"
    e["source_type"] = "manual"
    assert client.post(url, json=payload).status_code == 422
    assert client.post(url, json={"weights": {"x": 1}}).status_code == 422


def test_envelope_prevents_false_pass():
    url = "/v1/segments/S01/review"
    base = client.post(url, json={}).json()
    m = dict(base["inputs"]["width_m"][0]["measurement"], uncertainty_interval=[.5, 10], evidence_ids=["b"])
    e = dict(base["sources"][0], id="b", status=m["status"])
    result = client.post(url, json={"observations": [dict(feature="width_m", measurement=m, evidence=e)]}).json()
    assert result["decision"] == "unknown" and not result["conflicts"]


def test_index_bounds():
    bounds = dict(west=-1, south=-1, east=1, north=1, limit=1)
    r = client.get("/v1/area", params=bounds).json()
    assert r["truncated"] and len(r["segments"]) == 1 and r["is_synthetic"]
    assert client.get("/v1/area", params=dict(bounds, west=2)).status_code == 422
    assert client.get("/v1/area", params=dict(bounds, east=181)).status_code == 422
    assert not client.get("/v1/area", params=dict(bounds, west=.9)).json()["segments"]


def test_hypothetical_profile():
    c = TestClient(create_app())
    p = dict(c.get("/v1/profiles").json()["profiles"][0], id="custom", battery_wh=100, width_m=50)
    assert c.post("/v1/profiles", json=dict(p, battery_wh=-1)).status_code == 422
    assert c.post("/v1/profiles", json=dict(p, source_type="documented")).status_code == 422
    assert c.post("/v1/profiles", json=p).status_code == 201
    assert c.post("/v1/profiles", json=p).status_code == 409
    assert "custom" in c.get("/v1/matrix").json()["profile_ids"]
    assert c.get("/v1/segments/S01/assessment?profile_id=custom").json()["assessment"]["status"] == "blocked"


def test_demo_disallows_writes_and_limits_body(monkeypatch):
    from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    store = RobotReadySQLiteStore()
    c = TestClient(create_app(store=store))
    assert c.get("/v1/vision/status").json()["public_demo"]
    for path in ("profiles", "datasets/import-geojson", "vision/analyze"):
        assert c.post("/v1/" + path, json={}).status_code == 403
    assert c.get("/v1/audit/routes").status_code == 403
    assert c.post("/v1/routes", content=b"x"*65537).status_code == 413
    assert c.post("/v1/routes", json=dict(start_node="N_HUB", end_node="N_DEST_A",
                                         profile_id="narrow_robot_v1")).status_code == 200
    assert not store.list_route_audits()


def test_vision_caution_prevents_strict_routing_without_mutating_import():
    ds = "geojson_sample_micro_v1"
    url = "/v1/segments/GJ_01/assessment?dataset_id=" + ds
    item = client.get(url).json()
    assert item["assessment"]["status"] == "compatible"
    ev = dict(item["evidence"][0], id="vision1", source_type="user_image", method="test_estimate")
    review = {"vision": [dict(evidence=ev, model_id="fixture", model_revision="1", obstacle_cues=["car"])]}
    seg = item["segment"]
    payload = dict(dataset_id=ds, profile_id="narrow_robot_v1", reviews={"GJ_01":review},
                   start_node=seg["from_node"], end_node=seg["to_node"])
    result = client.post("/v1/routes/review", json=payload).json()
    assert result["reviews"]["GJ_01"]["decision"] == "unknown"
    assert "GJ_01" not in result["route"]["segment_ids"]
    assert client.get(url).json()["assessment"]["status"] == "compatible"
    assert client.post("/v1/segments/S01/review", json=review).status_code == 422


def test_malformed_coordinates_rejected():
    data = dict(dataset_id="bad", name="bad", attribution="test", license_id="test",
                geojson={"type":"FeatureCollection", "features":[{"type":"Feature",
                         "geometry":{"type":"LineString","coordinates":[[0],[0,1]]}}]})
    assert client.post("/v1/datasets/import-geojson", json=data).status_code == 400


def test_required_surface_changes_route_eligibility():
    with TestClient(create_app()) as client:
        base = next(p for p in client.get("/v1/profiles").json()["profiles"] if p["id"] == "narrow_robot_v1")
        p = dict(base, id="strict_surface", minimum_surface_rating=100, require_surface_rating=True)
        assert client.post("/v1/profiles", json=p).status_code == 201
        payload = dict(start_node="N_HUB", end_node="N_DEST_A", profile_id=p["id"])
        assert client.post("/v1/routes", json=payload).json()["status"] == "no_path"
        assert client.post("/v1/routes/alternatives", json=payload).json()["candidates"] == []


def test_evidence_gap_api():
    query = dict(dataset_id="synthetic_urban_grid_v0_1", profile_id="narrow_robot_v1",
                 start_node="N_HUB", end_node="N_ISOLATED_1")
    url = "/v1/routes/evidence-gaps"
    response = client.get(url, params=query)
    assert response.status_code == 200
    assert response.json()["diagnosis"] == "blocked"
    assert response.json()["is_synthetic"] is True
    assert client.get(url, params=dict(query, end_node="invalid")).status_code == 422
    assert client.get(url, params=dict(query, dataset_id="invalid")).status_code == 404
