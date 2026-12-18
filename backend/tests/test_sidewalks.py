"""All geographic associations and model records below are software fixtures."""
import json

import pytest
from fastapi.testclient import TestClient
from robotready.api.app import create_app
from robotready.lake import sidewalks
from robotready.providers.vision.segformer_onnx import MODEL_ID, MODEL_REVISION
from robotready.lake.pose import Pose
from robotready.lake.store import setup, writer, index
from robotready.lake.worker import configuration

REGION = "osm_city_eskisehir_kuzey"
HEADERS = {"x-robotready-local": "1"}


def view(yaw, label="sidewalk", **changes):
    prediction = dict(model_id=MODEL_ID, model_revision=MODEL_REVISION,
                      is_mock=False, detected_classes=[dict(label=label, pixel_fraction=.1,
                      mean_confidence=.7)], inferred_at="2026-01-01T00:00:00Z", boxes=[], uncertainty_note="fixture")
    return dict(yaw=yaw, models=[prediction | changes], surfaces=["sidewalk"], obstacles=[])


@pytest.fixture
def archive(tmp_path, monkeypatch):
    home, root = tmp_path/"work", tmp_path/"input"
    root.mkdir()
    (root/"rights.json").write_text(json.dumps(dict(source="test", license="generated", authorization="test",
                                                  local_processing=True, inference=True)))
    setup(root, home)
    cfg = configuration(root, REGION, "research", panorama=True)
    monkeypatch.setenv("ROBOTREADY_LAKE", str(home))
    monkeypatch.setenv("ROBOTREADY_LOCAL_PREVIEW", "1")
    with writer(home, cfg) as db:
        with db:
            for i in range(1, 106):
                sha = "a"*64 if i < 103 else "b"*64
                pose = Pose(lon=30.5, lat=39.796+i*0.00001) if i != 105 else Pose(lon=30, lat=39)
                index(db, f"private-{i}.jpg", sha, {}, pose, None)
                db.execute("INSERT INTO matches VALUES (?,NULL,'unmatched','[]',NULL)", (i,))
            db.execute("UPDATE images SET state='done'")
            for digest, label in [("a", "road"), ("b", "sidewalk")]:
                obs = dict(models=[], obstacles=[], surfaces=[], views=[view(0,"road"),view(60,label),view(120,label)])
                db.execute("INSERT INTO results(sha,observation) VALUES (?,?)", (digest*64,json.dumps(obs)))
        with TestClient(create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 44)) as client:
            yield db, home, root, client


def test_only_pinned_segmentation():
    assert not sidewalks.model_cues(dict(views=[
        view(0,"road"),view(60,is_mock=True),view(120,model_revision="other"),view(180,model_id="other")]))
    plain = view(None)
    assert sidewalks.model_cues(plain)[0]["yaw"] is None


def test_filtered_viewport_backfill_and_review(archive):
    db, home, root, client = archive
    url = "/v1/lake?region=" + REGION
    def layer(**params):
        r = client.get("/v1/lake", params=dict(region=REGION, layer="sidewalks", **params), headers=HEADERS)
        assert r.status_code == 200 and "private-" not in r.text
        return r.json()
    assert client.get(url+"&layer=sidewalks").status_code == 404
    assert client.get(url+"&layer=other", headers=HEADERS).status_code == 422
    assert layer()["needs_backfill"]
    pause = home/"PAUSE"
    pause.touch()
    assert sidewalks.populate(db, 100, 10, pause) == 0
    pause.unlink()
    assert sidewalks.populate(db, 100, 10, pause) == 100
    assert layer()["needs_backfill"]
    assert sidewalks.populate(db, 100, 1, pause) == 5
    assert sidewalks.populate(db, 100, 10, pause) == 0
    assert sidewalks.coverage(db, (30.49, 39.793, 30.515, 39.806)) == dict(
        completed=105, indexed=105, with_cues=3, in_layer=2)
    assert not layer()["needs_backfill"]
    assert sorted(i["id"] for i in layer()["points"]) == [103,104]
    assert not layer(west=30.51)["points"]
    assert not layer()["routing_evidence"]
    original = list(db.execute("SELECT * FROM results"))
    matches = list(db.execute("SELECT * FROM matches"))
    with pytest.raises(ValueError):
        sidewalks.annotate(db, 103, None, "visible")
    with pytest.raises(ValueError):
        sidewalks.annotate(db, 103, 60, "passable")
    sidewalks.annotate(db, 103, 60, "not_visible")
    assert len(layer()["points"]) == 2
    sidewalks.annotate(db, 103, 120, "uncertain")
    assert [i["id"] for i in layer()["points"]] == [104]
    photo = client.get(url+"&image=103", headers=HEADERS).json()
    assert photo["sidewalk_cues"][0]["confidence"] == .7
    assert photo["sidewalk_cues"][0]["review"] == "not_visible"
    sidewalks.annotate(db, 103, 60, "reset")
    sidewalks.annotate(db, 1, 0, "visible")
    assert len(layer()["points"]) == 3
    assert db.execute("SELECT count(*) FROM events WHERE action='sidewalk_annotation'").fetchone()[0] == 4
    assert list(db.execute("SELECT * FROM results")) == original
    assert list(db.execute("SELECT * FROM matches")) == matches
    with db:
        db.execute("UPDATE matches SET status='manual',segment='test' WHERE image=104")
        db.execute("UPDATE images SET sha=? WHERE id=103", ("a"*64,))
    assert [p["id"] for p in layer()["points"]] == [1]
    assert layer()["needs_backfill"]
    (root/"rights.json").unlink()
    assert client.get(url+"&layer=sidewalks", headers=HEADERS).status_code == 503
