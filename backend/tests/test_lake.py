import json
import sqlite3
import pytest
from PIL import Image
from robotready.lake.inventory import inventory, Pose
from robotready.lake.store import index, setup, writer, backup


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "input"
    root.mkdir()
    (root / "rights.json").write_text(json.dumps(dict(source="test", license="owned",
        authorization="generated", local_processing=True, previews=True)))
    Image.new("RGB", (64, 64)).save(root / "x.png")
    return root


def test_inventory(source, tmp_path):
    raw = (source / "x.png").read_bytes()
    (source / "y.png").write_bytes(raw)
    (source / "z.png").write_bytes(b"invalid")
    (source / "coordinates.csv").write_text("path,lat,lon\nx.png,39,30\n")
    home = tmp_path / "lake"
    setup(source, home)
    with writer(home, {}) as db:
        counts = inventory(source, lambda *r: index(db, *r))["counts"]
        assert (counts["duplicates"], counts["unreadable"], counts["located"]) == (1, 1, 1)
        assert db.execute("SELECT count(*) FROM locations").fetchone()[0] == 1
        db.execute("UPDATE images SET state='running' WHERE path='x.png'")
        db.commit()
        backup(db, home / "copy.sqlite")
    with writer(home, {}) as db:
        assert db.execute("SELECT state FROM images WHERE path='x.png'").fetchone()[0] == "pending"
    with pytest.raises(ValueError), writer(home, {"v": 2}):
        pass
    with pytest.raises(ValueError):
        setup(source, source / "inside")
    assert (source / "x.png").read_bytes() == raw


def test_denied(source):
    (source / "rights.json").unlink()
    assert "exif" not in inventory(source)["counts"]
    with pytest.raises(PermissionError):
        inventory(source, print)
    with pytest.raises(ValueError):
        Pose(lat=90, lon=float("nan"))


def test_invalid_coordinates(source):
    (source / "coordinates.json").write_text('[{"path":"x.png","lat":91,"lon":30}]')
    with pytest.raises(ValueError):
        inventory(source)


def test_pipeline(source, tmp_path):
    from robotready.lake.worker import configuration, scan, run
    from robotready.lake.spatial import review, summary
    home = tmp_path / "lake"
    setup(source, home)
    (source / "y.png").write_bytes((source / "x.png").read_bytes())
    (source / "coordinates.jsonl").write_text(
        '{"path":"x.png","lat":39.7841852,"lon":30.503238,"captured":"2010-01-01T00:00:00Z"}\n')
    region = "osm_city_eskisehir"
    with pytest.raises(PermissionError):
        configuration(source, region, "apache")
    config = configuration(source, region, "off")
    with writer(home, config) as db:
        scan(db, source, 10, 1)
        pause = home / "PAUSE"
        pause.touch()
        assert run(db, home, config, 10, 2, 2, 0) == 0
        pause.unlink()
        assert run(db, home, config, 10, 2, 2, 0) == 2
        assert db.execute("SELECT count(*) FROM results").fetchone()[0] == 1
        scan(db, source, 10, 1)
        assert run(db, home, config, 10, 2, 2, 0) == 0
        rows = db.execute("SELECT * FROM matches ORDER BY status").fetchall()
        assert [r["status"] for r in rows] == ["ambiguous", "unmatched"]
        x = rows[0]["image"]
        with pytest.raises(ValueError):
            review(db, x, "missing", None)
        review(db, x, "OSM_W_28117036_0", "obstacle")
        data = summary(db, "OSM_W_28117036_0")
        assert data["items"][0]["stale"] and not data["routing_evidence"]
        review(db, x, None, None)
        assert not summary(db, "OSM_W_28117036_0")["items"]


def test_retry(source, tmp_path):
    from robotready.lake.worker import configuration, scan, run
    home = tmp_path / "lake"
    setup(source, home)
    config = configuration(source, "osm_city_eskisehir", "off")
    with writer(home, config) as db:
        scan(db, source, 10, 1)
        (source / "x.png").write_bytes(b"changed")
        assert run(db, home, config, 10, 2, 1, 1) == 2
        assert db.execute("SELECT state FROM images").fetchone()[0] == "failed"


def test_private_map(source, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from robotready.api.app import create_app
    from robotready.lake.worker import configuration, scan, run
    home = tmp_path / "lake"
    setup(source, home)
    (source / "coordinates.csv").write_text("path,lat,lon\nx.png,39.7841852,30.503238\n")
    region = "osm_city_eskisehir"
    cfg = configuration(source, region, "off")
    with writer(home, cfg) as db:
        scan(db, source, 10, 1)
        run(db, home, cfg, 10, 2, 1, 0)
    monkeypatch.setenv("ROBOTREADY_LAKE", str(home))
    monkeypatch.setenv("ROBOTREADY_LOCAL_PREVIEW", "1")
    url = "/v1/lake?region=" + region
    params = dict(base_url="http://127.0.0.1", client=("127.0.0.1", 4444))
    headers = {"x-robotready-local": "1"}
    with TestClient(create_app(), **params) as client:
        assert client.get(url).status_code == 404
        assert client.get(url, headers=headers | {"host":"other.local"}).status_code == 404
        assert client.get(url+"&west=32", headers=headers).json()["points"] == []
        assert len(client.get(url, headers=headers).json()["points"]) == 1
        item = client.get(url+"&image=1", headers=headers).json()
        assert item["preview"] and "path" not in item and not item["routing_evidence"]
        (source / "rights.json").unlink()
        assert client.get(url, headers=headers).status_code == 503
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with TestClient(create_app(), **params) as client:
        assert client.get(url, headers=headers).status_code == 404


def test_detached_permissions(source, tmp_path):
    meta = tmp_path / "meta"
    meta.mkdir()
    auth = meta / "rights.json"
    (source / "rights.json").rename(auth)
    assert not inventory(source, metadata=meta)["rights"]
    doc = json.loads(auth.read_text())
    doc["source_root"] = str(source)
    auth.write_text(json.dumps(doc))
    (meta / "coordinates.csv").write_text("path,lat,lon\nx.png,39.7,30.5\n")
    assert inventory(source, metadata=meta)["counts"]["located"] == 1
    doc["source_root"] = str(tmp_path)
    auth.write_text(json.dumps(doc))
    assert not inventory(source, metadata=meta)["rights"]


def test_camera_direction_quality():
    from robotready.lake.spatial import Region
    region = Region("osm_city_eskisehir")
    pose = Pose(lon=30.51457, lat=39.778906, heading=311, accuracy_m=2)
    assert region.associate(pose)[:2] == ("candidate", "OSM_W_83718160_0")
    for changes in ({"pitch": 80}, {"heading": 45}, {"accuracy_m": 40}, {"heading": None}):
        assert region.associate(pose.model_copy(update=changes))[:2] == ("ambiguous", None)


def test_cuda_cannot_silently_fall_back():
    from robotready.providers.vision.runtime import create_session
    class CpuOnly:
        @staticmethod
        def get_available_providers():
            return ["CPUExecutionProvider"]
    with pytest.raises(RuntimeError, match="cuda"):
        create_session(CpuOnly, "unused", None, "cuda")
