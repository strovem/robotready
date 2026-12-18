"""Synthetic names and images only."""
import json
import sys

import pytest
from PIL import Image

from robotready.lake.__main__ import main
from robotready.lake.filenames import parse
from robotready.lake.inventory import inventory
from robotready.lake.preflight import preflight
from robotready.lake.worker import configuration


@pytest.mark.parametrize("name,order", [
    ("20260101_39.778906_30.514570_123", "lat-lon"),
    ("30.514570,39.778906", "lon-lat"),
    ("Enlem=39,778906 Boylam=30,514570", "lat-lon"),
    ("(39.778906, 30.514570)", "lat-lon"),
])
def test_order(name, order):
    pose, inferred = parse(name)
    assert inferred == order
    assert (pose.lon, pose.lat) == (30.51457, 39.778906)
    assert pose.accuracy_m is pose.heading is None
    assert parse(name, "lon-lat" if order == "lat-lon" else "lat-lon")[0] is None


@pytest.mark.parametrize("name", [
    "39.7777_38.1111", "-39.7777_30.5111", "139.7777_30.5111",
    "39.7777_30.5111_30.5000", "39.7777_30.5111W", "12345",
    "lon=39.7777_lat=30.5111", "39.7777_30.5111e2",
])
def test_abstention(name):
    assert parse(name)[0] is None


def test_names_without_reading_images(tmp_path, capsys, monkeypatch):
    for ext in ["JPG", "png", "jpg.part"]:
        (tmp_path / ("private_39.778906_30.514570." + ext)).touch()
    monkeypatch.setattr(sys, "argv", ["lake", "names", "--source", str(tmp_path), "--limit", "1"])
    main()
    output = capsys.readouterr().out
    assert "private" not in output and "39.778" not in output
    data = json.loads(output)
    assert data["counts"] == {"images": 1, "parsed": 1, "lat-lon": 1, "more_files": 1}
    assert data["inside_packs"]["osm_city_eskisehir"] == 1
    assert data["pixels_read"] is False


def test_opt_in_and_conflict(tmp_path):
    region = "osm_city_eskisehir"
    path = tmp_path / "39.778906_30.514570.png"
    Image.new("RGB", (1024, 512)).save(path)
    assert "rights_missing_or_invalid" in preflight(tmp_path, tmp_path, region, 1, True, "lat-lon")["issues"]
    (tmp_path / "rights.json").write_text(json.dumps(dict(source="test", license="owned",
        authorization="synthetic", local_processing=True)))
    assert not inventory(tmp_path)["counts"]["located"]
    assert configuration(tmp_path, region, "off")["hash"] != configuration(
        tmp_path, region, "off", filename_order="lat-lon")["hash"]
    report = preflight(tmp_path, tmp_path, region, 1, True, "lat-lon")
    assert report["geography"]["inside_pack"] == report["geography"]["missing_accuracy"] == 1
    assert "filename_rejected" in preflight(tmp_path, tmp_path, region, 1, True, "lon-lat")["issues"]
    rows = []
    (tmp_path / "coordinates.csv").write_text(f"path,lat,lon\n{path.name},39.7600,30.5100\n")
    result = inventory(tmp_path, lambda *row: rows.append(row), filename_order="lat-lon")
    assert result["counts"]["location_conflicts"] == 1
    assert rows[0][3].lat is None
    assert rows[0][2]["filename_pose"]["lat"] == 39.778906
    assert rows[0][2]["manifest_pose"]["lat"] == 39.76
