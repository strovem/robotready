"""Only synthetic colour charts. No street imagery or geolocation labels."""
import json
import os

import numpy as np
from PIL import Image
import pytest

from robotready.lake.panorama import perspectives
from robotready.lake.preflight import preflight
from robotready.lake.store import setup, writer
from robotready.lake.worker import configuration, scan, run


def chart():
    rgb = np.zeros((512, 1024, 3), dtype=np.uint8)
    rgb[:, :, 0] = np.arange(1024) // 4
    rgb[:, :, 1] = np.arange(512)[:, None] // 2
    return Image.fromarray(rgb)


def test_angular_order_and_seam():
    tiles = dict(perspectives(chart()))
    assert list(tiles) == list(range(0, 360, 60))
    for yaw, tile in tiles.items():
        x, y, _ = tile.getpixel((224, 224))
        # At 180 degrees bilinear interpolation blends the two seam pixels.
        if yaw != 180:
            assert x == pytest.approx((0.5 + yaw/360) % 1 * 256, abs=1)
        assert y == pytest.approx(128, abs=1)
    assert tiles[180].getpixel((221, 224))[0] > 250
    assert tiles[180].getpixel((227, 224))[0] < 5
    with pytest.raises(ValueError):
        list(perspectives(Image.new("RGB", (100,100))))


@pytest.mark.parametrize("previews", [False, True])
def test_panorama_lake(tmp_path, previews):
    root, home = tmp_path / "originals", tmp_path / "lake"
    root.mkdir()
    setup(root, home)
    real = bool(previews and os.getenv("REAL_VISION") == "1")
    (root / "rights.json").write_text(json.dumps(dict(source="chart", license="owned",
        authorization="synthetic", local_processing=True, previews=previews, inference=real)))
    path = root / "test.png"
    chart().save(path)
    original = path.read_bytes()
    (root / "coordinates.csv").write_text(
        "path,lat,lon,accuracy_m,heading\ntest.png,39.778906,30.51457,2,311\n")
    region = "osm_city_eskisehir"
    assert "check_projection" in preflight(root, root, region, 1)["issues"]
    assert preflight(root, root, region, 1, True)["review_reasons"]["panorama"] == 1
    mode = "research" if real else "off"
    config = configuration(root, region, mode, panorama=True, overlays=real)
    assert config["hash"] != configuration(root, region, mode)["hash"]
    with writer(home, config) as db:
        scan(db, root, 1, 1)
        assert run(db, home, config, 1, 1, 1, 0) == 1
        assert run(db, home, config, 1, 1, 1, 0) == 0
        row = db.execute("SELECT segment,status FROM matches").fetchone()
        assert row["status"] == "ambiguous" and row["segment"] is None
        result = json.loads(db.execute("SELECT observation FROM results").fetchone()[0])
        assert result["models"] == [] and len(result["views"]) == 6
        for view in result["views"]:
            assert len(view["models"]) == (3 if real else 0)
            assert view["metric"] is None
    assert len(list((home / "thumbnails").rglob("*.jpg"))) == (19 if real else 7 if previews else 0)
    assert original == path.read_bytes()

def test_overlay_rights_gate(tmp_path):
    root = tmp_path/"raw"
    root.mkdir()
    (root/"rights.json").write_text(json.dumps(dict(source="fixture", license="owned",
        authorization="test", local_processing=True, inference=True, previews=False)))
    with pytest.raises(ValueError, match="preview rights"):
        configuration(root, "osm_city_eskisehir", "apache", overlays=True)
