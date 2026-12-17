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
