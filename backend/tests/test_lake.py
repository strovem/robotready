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
