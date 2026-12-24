"""OSM street hints remain independent from saved camera and walking decisions."""
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from robotready import panorama_streets as streets
from robotready.api.app import create_app
from robotready.lake.inventory import Rights
from robotready.lake.pose import Pose
from robotready.lake.store import setup, writer
from robotready.lake.street_context import lookup


def pack(folder):
    folder.mkdir()
    cells = ["20-609-795", "20-610-795"]
    (folder / "index.json").write_text(json.dumps(dict(version=1, cells=cells)))
    lines = [
        ["1-0", 0, "A", [[39.781, 30.499], [39.781, 30.501]]],
        ["1-1", 0, "A", [[39.781, 30.501], [39.7811, 30.501]]],
        ["2-0", 1, "B", [[39.7811, 30.499], [39.7811, 30.501]]],
        ["3-0", 2, "", [[39.781, 30.499], [39.781, 30.501]]],
        ["4-0", 3, "water", [[39.781, 30.499], [39.781, 30.501]]],
        ["5-0", 1, "far", [[39.7813, 30.499], [39.7813, 30.501]]],
    ]
    for key in cells:
        (folder / (key + ".json")).write_text(json.dumps(lines))
    return folder


def test_cell_boundary_and_parallel_ways(tmp_path):
    folder = pack(tmp_path / "atlas")
    pose = Pose(lat=39.781, lon=30.5).model_dump_json()
    result = lookup(folder, {1: pose})[(1, pose)]
    assert not result["assigned"] and not result["routing_evidence"] and not result["incomplete"]
    assert [(c["way"], c["distance_m"]) for c in result["candidates"]] == [("1", 0), ("2", 11.1)]
    (folder / "20-609-795.json").unlink()
    assert lookup(folder, {1: pose})[(1, pose)]["incomplete"]
    (folder / "20-610-795.json").write_text("invalid")
    result = lookup(folder, {1: pose})[(1, pose)]
    assert result["incomplete"] and result["count"] == 0


def test_private_reopen_without_originals(tmp_path, monkeypatch):
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "1")
    root = tmp_path / "photos"
    root.mkdir()
    rights = Rights(source_root=str(root), source="synthetic", authorization="fixture",
                    license="test", local_processing=True, previews=True, inference=True)
    name = "camera.jpg"
    folder = tmp_path / "surface-100-v1" / streets.trial_key(rights, [name])
    metadata, home = folder / "metadata", folder / "results"
    setup(root, home)
    metadata.mkdir()
    record = metadata / "rights.json"
    record.write_text(rights.model_dump_json())
    cfg = streets.configuration(root, streets.REGION, "surface", metadata, panorama=True,
                                filename_order="lat-lon", overlays=True)
    pose = Pose(lat=39.781, lon=30.5).model_dump_json()
    with writer(home, cfg) as db, db:
        db.execute("INSERT INTO images(id,path,sha,metadata,pose,state) VALUES(1,?,'ab','{}',?,'done')", (name, pose))
        db.execute("INSERT INTO matches(image,status,candidates) VALUES(1,'unmatched','[]')")
        db.execute("INSERT INTO results(sha,observation) VALUES('ab',?)",
                   (json.dumps(dict(models=[], surfaces=[], obstacles=[])),))
        db.execute("INSERT INTO locations VALUES(1,30.5,30.5,39.781,39.781)")
    root.rmdir()
    assert streets.sessions(tmp_path) == [folder]
    cells = pack(tmp_path / "atlas")
    ctx = streets.review(folder, cells)
    monkeypatch.setenv("ROBOTREADY_LAKE", str(home))
    monkeypatch.setenv("ROBOTREADY_LOCAL_PREVIEW", "1")
    with TestClient(create_app(street_context=ctx), base_url="http://127.0.0.1", client=("127.0.0.1", 88)) as c:
        url = "/v1/lake?region=" + streets.REGION
        assert c.get(url).status_code == 404
        c.headers.update({"X-RobotReady-Local": "1"})
        assert c.get(url).json()["points"][0]["street_count"] == 2
        detail = c.get(url + "&image=1").json()
        assert detail["streets"]["count"] == 2 and detail["status"] == "unmatched"
        assert not detail["candidates"] and not detail["segment"] and not detail["routing_evidence"]
        record.write_text(rights.model_copy(update={"previews": False}).model_dump_json())
        assert c.get(url).status_code == 409
    with pytest.raises(ValueError):
        streets.review(folder, cells)
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with pytest.raises(PermissionError):
        streets.review(folder, cells)
    with sqlite3.connect(home / "index.sqlite") as db:
        assert db.execute("SELECT status,segment FROM matches").fetchone() == ("unmatched", None)


def test_local_street_notes_reopen_and_conflicts(tmp_path, monkeypatch):
    """Separate history per yaw, with no promotion to street or pedestrian evidence."""
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    monkeypatch.setenv("ROBOTREADY_LOCAL_PREVIEW", "1")
    root = tmp_path / "photos"
    root.mkdir()
    rights = Rights(source_root=str(root), source="synthetic", authorization="test",
                    license="test", local_processing=True, previews=True, inference=True)
    home = tmp_path / "results"
    setup(root, home)
    monkeypatch.setenv("ROBOTREADY_LAKE", str(home))
    record = root / "rights.json"
    record.write_text(rights.model_dump_json())
    cfg = streets.configuration(root, streets.REGION, "surface", root, panorama=True,
                                filename_order="lat-lon", overlays=True)
    pose = Pose(lat=39.781, lon=30.5).model_dump_json()
    sha = "a"*64
    views = [dict(yaw=y, models=[], surfaces=[], obstacles=[]) for y in (0,60,120)]
    (home/"thumbnails"/"aa").mkdir()
    for y in (0, 60):
        (home/"thumbnails"/"aa"/f"{sha}-{y}.jpg").write_bytes(b"fixture")
    with writer(home, cfg) as db, db:
        db.execute("INSERT INTO images(id,path,sha,metadata,pose,state) VALUES(1,'img',?,'{}',?,'done')", (sha, pose))
        db.execute("INSERT INTO matches(image,status,candidates) VALUES(1,'ambiguous','[]')")
        db.execute("INSERT INTO results(sha,observation) VALUES(?,?)", (sha, json.dumps(dict(views=views))))
        db.execute("INSERT INTO locations VALUES(1,30.5,30.5,39.781,39.781)")
    ctx = lookup(pack(tmp_path/"cells"), {1: pose})
    def client(notes=True):
        app = create_app(panorama_trial=True, surface_trial=True, street_context=ctx, street_notes=notes)
        return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 88),
                          headers={"X-RobotReady-Local": "1", "origin": "http://127.0.0.1"})
    query = "?region=" + streets.REGION
    url = "/v1/lake" + query
    view = url + "&image=1&yaw=0"
    path = "/v1/lake/street-notes" + query
    report = url + "&review_report=true"
    with client(False) as c:
        assert c.get(report).status_code == 404
        assert "annotation" not in c.get(view).json()
        assert c.post(path, json={}).status_code == 404
    with client() as c:
        start = c.get(report).json()
        assert start["summary"]["nearest"]["agreement"] is None
        assert start["queue"][0]["image"] == 1 and start["queue"][0]["yaw"] == 0
        assert c.get(report, headers={"x-forwarded-for": "127.0.0.1"}).status_code == 404
        key = c.get(view).json()["annotation"]["version"]
        note = dict(image=1, yaw=0, version=key, revision=0, decision="visible", way="1", side="NE")
        assert c.post(path, json=note, headers={"origin": "http://other"}).status_code == 403
        assert c.post(path, json=note, headers={"x-forwarded-for": "127.0.0.1"}).status_code == 404
        for fields in (dict(yaw=15), dict(way="99"), dict(way=None), dict(decision="uncertain"), dict(side="left")):
            assert c.post(path, json=note | fields).status_code == 422
        assert c.post(path, json=note | {"yaw":120}).status_code == 409
        saved = c.post(path, json=note).json()
        assert not saved["routing_evidence"] and saved["origin"] == "human_review"
        assert c.post(path, json=note).status_code == 409
        assert c.post(path, json=note | dict(yaw=60, way=None, side=None, decision="uncertain")).is_success
    with client() as c:
        data = c.get(view).json()
        assert not data["routing_evidence"] and not data["segment"]
        assert data["status"] == "ambiguous"
        notes = data["annotation"]["notes"]
        assert notes["0"]["side"] == "NE" and notes["60"]["way"] is None
        assert c.get(url).json()["points"][0]["reviewed_views"] == 2
        info = c.get(report).json()
        assert not info["queue"]
        assert info["summary"]["annotated"] == 2
        assert info["summary"]["nearest"]["agreement"] == 1
        assert info["summary"]["nearest"]["uncertain"] == 1
        assert info["summary"]["sidewalk_cue"]["missing"] == 1
        reset = note | dict(revision=notes["0"]["revision"], decision="reset", way=None, side=None)
        assert c.post(path, json=reset).is_success
        assert c.get(url).json()["points"][0]["reviewed_views"] == 1
        assert c.get(report).json()["summary"]["nearest"]["agreement"] is None
        last = c.get(view).json()["annotation"]["notes"]["0"]["revision"]
        assert c.post(path, json=note | dict(way=None, side=None, revision=last)).is_success
        assert c.get(report).json()["revisit"] == [{"image":1, "yaw":0, "count":2}]
        ctx[(1,pose)]["source_sha256"] = "different"
        assert c.get(view).json()["annotation"]["notes"] == {}
        assert c.get(report).json()["summary"]["annotated"] == 0
        assert not c.get(report).json()["revisit"]
        assert c.post(path, json=note).status_code == 409
        record.unlink()
        assert c.get(report).status_code == 503
        assert c.post(path, json=note).status_code == 503
    with sqlite3.connect(home/"assessments"/"street-notes-v1.sqlite") as db:
        assert db.execute("SELECT count(*) FROM notes").fetchone()[0] == 4
