import json

import pytest
from robotready.core.profiles import get_default_profiles
from robotready.lake.replay import scene, replay
from robotready.lake.spatial import review
from robotready.lake.store import setup, writer
from robotready.lake.worker import configuration, scan, run


def test_replay_views_and_terrain():
    view = dict(surfaces=["gravel (30.0% pixels)", "step"], obstacles=["car", "car (5% pixels)"],
                models=[dict(model_id="fixture", inferred_at="2026-01-01T00:00:00Z")])
    item = scene(dict(views=[view, view]))
    assert item["obstacles"] == ["car"] and item["panorama"]
    for p in get_default_profiles():
        data = dict(items=[dict(**item, cue=None, stale=None, association="manual")], routing_evidence=False)
        result = replay(data, p)
        checks = result["items"][0]["checks"]
        assert ("terrain" in checks) == ("gravel" in p.incompatible_surfaces)
        assert {"step", "alignment", "width", "date"} <= set(checks)
        assert result["profile_review"]["physical_status"] == "unknown"


def test_profile_replay_readonly(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from PIL import Image
    from robotready.api.app import create_app
    root, home = tmp_path/"raw", tmp_path/"work"
    root.mkdir()
    setup(root, home)
    (root/"rights.json").write_text(json.dumps(dict(source="fixture", license="generated",
        authorization="test", local_processing=True)))
    (root/"coordinates.csv").write_text("path,lat,lon\na.png,39.7777717,30.5149659\n")
    Image.new("RGB", (64, 64)).save(root/"a.png")
    region = "osm_city_eskisehir"
    cfg = configuration(root, region, "off")
    monkeypatch.setenv("ROBOTREADY_LAKE", str(home))
    monkeypatch.setenv("ROBOTREADY_LOCAL_PREVIEW", "1")
    with writer(home, cfg) as db:
        scan(db, root, 1, 1)
        run(db, home, cfg, 1, 1, 1, 0)
        seg = json.loads(db.execute("SELECT candidates FROM matches").fetchone()[0])[0]["segment_id"]
        review(db, 1, seg, "obstacle")
        with TestClient(create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 44)) as c:
            def read(key):
                return c.get("/v1/lake", params=dict(region=region, segment=seg, profile_id=key),
                             headers={"x-robotready-local":"1"})
            assert read("unknown").status_code == 404
            for p in get_default_profiles():
                data = read(p.id).json()
                assert data["profile_review"]["required_width_m"] == pytest.approx(p.required_clear_width_m)
                assert "width" in data["items"][0]["checks"]
                assert not data["routing_evidence"]
        assert db.execute("SELECT attempts FROM images").fetchone()[0] == 1
