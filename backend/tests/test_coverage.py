from pathlib import Path
from contextlib import closing

from fastapi.testclient import TestClient
import pytest

from robotready.api.app import create_app
from robotready.lake.coverage import build, Inventory, neighbors, viewport

URL = "/v1/local/coverage"
HEADERS = {"x-robotready-local": "1"}


def test_file_only(tmp_path, monkeypatch):
    (tmp_path / "nested").mkdir()
    name = "39.800000_30.5200000_202605.jpg"
    for filename in [name, "nested/" + name, "invalid.JPG", "bad.jpg.part",
                     "39.900000_30.5200000_202605.tiff", "30.50000_39.90000.png"]:
        (tmp_path / filename).touch()
    original = Path.open
    def no_read(path, *a, **kw):
        if path.is_relative_to(tmp_path):
            pytest.fail("opened an input file")
        # Public pilot .meta files live outside the image tree.
        return original(path, *a, **kw)
    monkeypatch.setattr(Path, "open", no_read)
    with Inventory(tmp_path, "lat-lon", 0).running() as index:
        assert index.info["counts"] == dict(images=5, accepted=3, unrecognized=1, order_mismatch=1)
        assert index.info["unique"] == 2 and index.info["repeated"] == 1
        assert index.info["pixels_read"] is False
        assert viewport(index.db, 30.52000001, 39, 31, 40) == []
        assert viewport(index.db, 30.51, 39.8, 31, 39.81)[0]["files"] == 2


def test_overview_and_dense():
    paths = (Path(f"39.800000_{30.5+i*0.000001:.7f}.jpg") for i in range(1000))
    db, _ = build(paths, "lat-lon")
    with closing(db):
        groups = viewport(db, 30.5, 39.7, 30.501, 39.8)
        assert len(groups) <= 221
        assert sum(g["files"] for g in groups) == sum(g["locations"] for g in groups) == 1000
        assert all(g["id"] is None for g in groups if g["locations"] > 1)
        for group in groups:
            w, s, e, n = group["bounds"]
            assert 30.5 <= w <= group["lon"] <= e <= 30.501
            assert s == n == 39.8
        data = neighbors(db, 1, 150)
        assert data["dense"] and data["more"] and len(data["candidates"]) == 8
        assert neighbors(db, 1, 1)["candidates"][0]["bearing_deg"] is None


def test_neighbors():
    db, _ = build(map(Path, ["39.80000_30.50000.jpg", "39.80000_30.50020.jpg",
                             "39.80000_30.49970.jpg", "39.80030_30.50030.jpg"]), "lat-lon")
    with closing(db):
        assert not neighbors(db, 1, 15)["candidates"]
        result = neighbors(db, 1, 35)
        assert result["sequence"] is result["heading"] is None
        assert not result["routing_evidence"]
        east, west = result["candidates"]
        assert 17 < east["distance_m"] < 18 and east["bearing_deg"] == 90
        assert 25 < west["distance_m"] < 26 and west["bearing_deg"] == 270


def test_private_snapshot(tmp_path, monkeypatch):
    monkeypatch.delenv("ROBOTREADY_PUBLIC_DEMO", raising=False)
    with Inventory(tmp_path, "lat-lon", 0).running() as index:
        with TestClient(create_app(inventory=index), base_url="http://127.0.0.1",
                        client=("127.0.0.1", 88)) as c:
            assert c.get("/v1/profiles").json()["filename_inventory"]
            for headers in [{}, {**HEADERS, "sec-fetch-site": "cross-site"},
                            {**HEADERS, "forwarded": "for=127.0.0.1"}]:
                assert c.get(URL, headers=headers).status_code == 404
            c.headers.update(HEADERS)
            empty = c.get(URL).json()
            assert empty["points"] == [] and empty["bounds"] is None
            (tmp_path / "private_39.800000_30.500000.jpg").touch()
            index.refresh()
            r = c.get(URL)
            assert "private" not in r.text and str(tmp_path) not in r.text
            assert "no-store" in r.headers["cache-control"]
            assert c.get(URL, params={"point": 1, "version": empty["version"]}).status_code == 409
            current = {"point": 1, "version": r.json()["version"]}
            assert c.get(URL, params=current).json()["candidates"] == []
            assert c.get(URL, params={**current, "radius": 151}).status_code == 422
            assert c.get(URL, params={**current, "point": 2}).status_code == 404
            assert c.get(URL, params={"west": "nan"}).status_code == 422
            index.root = tmp_path / "disconnected"
            with pytest.raises(OSError):
                index.refresh()
            assert c.get(URL).json() == r.json()


def test_unavailable_in_normal_studio_and_demo(monkeypatch):
    for public, catalog in [("0", None), ("1", object())]:
        monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", public)
        with TestClient(create_app(inventory=catalog)) as c:
            assert "filename_inventory" not in c.get("/v1/profiles").json()
            assert c.get(URL, headers=HEADERS).status_code == 404


def test_live_folder_disconnect_and_recovery(tmp_path):
    import time
    root = tmp_path / "live"
    root.mkdir()

    def wait_for(predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with catalog.lock:
                if predicate():
                    return
            time.sleep(0.01)
        pytest.fail("Watcher did not reach expected state")

    with Inventory(root, "lat-lon", 0.02).running() as catalog:
        (root / "39.800000_30.510000.JPG").touch()
        wait_for(lambda: catalog.info["unique"] == 1)
        root.rename(tmp_path / "offline")
        wait_for(lambda: catalog.failed)
        with catalog.lock:
            assert catalog.info["unique"] == 1
        root.mkdir()
        wait_for(lambda: not catalog.failed and catalog.info["unique"] == 0)
    assert catalog.stop.is_set()


def test_pilot_union_and_gap():
    names = ["39.79300_30.49500.jpg", "39.79300_30.49500_copy.png",
             "39.78000_30.52000.jpg", "39.74010_30.41010.jpg", "39.74020_30.41030.jpg",
             "39.70010_30.30010.jpg"]
    db, stats = build(map(Path, names), "lat-lon")
    db.close()
    p = stats["pilots"]
    assert (p["inside"], p["overlap"], p["outside"]) == (2, 1, 3)
    assert sum(r["count"] for r in p["regions"]) == 3
    assert p["target"] == dict(count=2, bounds=[30.41, 39.74, 30.42, 39.75])
    db, stats = build([], "lat-lon")
    db.close()
    assert stats["pilots"]["target"] is None


def test_completed_archive_snapshot(tmp_path, monkeypatch, capsys):
    from robotready import coverage

    monkeypatch.delenv("ROBOTREADY_PUBLIC_DEMO", raising=False)
    name = "private_39.787446_30.507917.jpg"
    (tmp_path / name).touch()
    (tmp_path / name.replace("private", "copy")).touch()
    (tmp_path / "private.jpg").touch()
    (tmp_path / "temp.jpg.part").touch()
    monkeypatch.setattr("sys.argv", ["coverage", "--source", str(tmp_path),
                                     "--filename-order", "lat-lon", "--watch", "0"])

    def serve(app, *, access_log):
        assert not access_log
        with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 88)) as client:
            data = client.get(URL, headers=HEADERS).json()
            assert data["interval"] == 0 and data["unique"] == 1
            assert data["pilots"]["inside"] + data["pilots"]["outside"] == 1

    monkeypatch.setattr(coverage, "serve", serve)
    coverage.main()
    output = capsys.readouterr().out
    for line in ("Desteklenen dosya: 3", "Koordinatı okunan dosya: 2",
                 "Koordinatı okunamayan dosya: 1", "Farklı konum: 1",
                 "Aynı konumdaki ek dosya: 1", "Ad biçimi: 1"):
        assert line in output
    for private in ("private", "39.787446", "30.507917", str(tmp_path)):
        assert private not in output
