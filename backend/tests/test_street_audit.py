"""Filename-only street audit, no real panorama or regional extract required."""
from contextlib import closing
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from robotready.api.app import create_app
from robotready.coverage import archive_summary
from robotready.lake.coverage import Inventory, build, viewport
from robotready.lake.pose import Pose
from robotready.lake.street_context import lookup


@pytest.fixture
def folder(tmp_path):
    cells = ["20-609-795", "20-610-795"]
    (tmp_path / "index.json").write_text(json.dumps(dict(version=1, cells=cells)))
    # Two runs of the same way across adjacent cells, plus a parallel street.
    lines = [
        ["42-0", 1, "A", [[39.78, 30.498], [39.78, 30.500]]],
        ["42-1", 1, "A", [[39.78, 30.500], [39.78, 30.502]]],
        ["43-0", 0, "B", [[39.7803, 30.498], [39.7803, 30.502]]],
        ["44-0", 2, "C", [[39.781, 30.498], [39.781, 30.502]]],
    ]
    for cell in cells:
        (tmp_path / (cell + ".json")).write_text(json.dumps(lines))
    return tmp_path


def test_reference_split_ways_and_boundaries(folder):
    paths = [Path(f"{y:.7f}_{x:.7f}.jpg") for x in [30.499, 30.500, 30.5023]
             for y in [39.78, 39.78015, 39.781, 39.80]]
    db, info = build(paths + paths, "lat-lon", streets=folder)
    with closing(db):
        rows = db.execute("SELECT id,lon,lat,street FROM points").fetchall()
        cameras = {i: Pose(lon=x, lat=y).model_dump_json() for i, x, y, _ in rows}
        ref = lookup(folder, cameras)
        for i, _, _, group in rows:
            r = ref[i, cameras[i]]
            assert group == ("missing" if r["incomplete"] else ("none","single","multiple")[r["count"]])
        audit = info["streets"]
        assert not audit["assigned"] and not audit["routing_evidence"] and not info["pixels_read"]
        assert sum(r["count"] for r in audit["groups"].values()) == len(paths)
        assert sum(r["outside"] for r in audit["groups"].values()) == info["pilots"]["outside"]
        assert all(r["count"] > 0 for r in audit["groups"].values())
        for key, group in audit["groups"].items():
            pins = viewport(db, 30, 39, 31, 40, key)
            assert len(pins) == group["count"]
            assert all(p["street"] == key and p["files"] == 2 for p in pins)
        text = archive_summary(info, 0)
        assert "25 m" in text and "39.78" not in text and str(folder) not in text


@pytest.mark.parametrize("bad", [None, "invalid", "{}", "[]", '[["1-0",1,"bad",[[39,30],[99,99]]]]'])
def test_missing_neighbor_overrides_multiple(folder, bad):
    path = folder / "20-610-795.json"
    if bad is None:
        path.unlink()
    else:
        path.write_text(bad)
    db, info = build([Path("39.780150_30.500000.jpg")], "lat-lon", streets=folder)
    with closing(db):
        assert info["streets"]["groups"]["missing"]["count"] == 1
        assert viewport(db, 30, 39, 31, 40, "multiple") == []


def test_cluster_only_filtered_locations(folder):
    paths = [Path(f"{y:.7f}_{30.499+i*0.000001:.7f}.jpg")
             for i in range(500) for y in (39.78, 39.78015)]
    db, _ = build(paths, "lat-lon", streets=folder)
    with closing(db):
        result = viewport(db, 30, 39, 31, 40, "multiple")
        assert len(result) == 1 and result[0]["locations"] == 500
        assert result[0]["id"] is None and "street" not in result[0]


def test_local_api_and_no_pixel_reads(folder, monkeypatch):
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    root = folder / "private"
    root.mkdir()
    (root / "private_39.780150_30.500000.jpg").touch()
    original = Path.open

    def guard(path, *args, **kwargs):
        assert not path.is_relative_to(root)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guard)
    for pack in (None, folder):
        with Inventory(root, "lat-lon", 0, streets=pack).running() as index:
            with TestClient(create_app(inventory=index), base_url="http://127.0.0.1",
                            client=("127.0.0.1", 88)) as c:
                url = "/v1/local/coverage?street="
                assert c.get(url + "multiple").status_code == 404
                c.headers.update({"X-RobotReady-Local": "1"})
                assert c.get(url + "invalid").status_code == 422
                r = c.get(url + "multiple")
                if pack is None:
                    assert r.status_code == 409
                    assert "streets" not in c.get(url + "all").json()
                else:
                    assert r.json()["points"][0]["street"] == "multiple"
                    assert "no-store" in r.headers["cache-control"]
                    assert "private" not in r.text
                    assert c.get(url + "single").json()["points"] == []

def test_bad_manifest_is_not_zero_coverage(folder):
    from robotready.lake.street_audit import StreetPackError

    for contents in ("{}", '{"version":1,"cells":["20-610-795"],"source_sha256":"invalid"}'):
        (folder / "index.json").write_text(contents)
        with pytest.raises(StreetPackError):
            build([], "lat-lon", streets=folder)
