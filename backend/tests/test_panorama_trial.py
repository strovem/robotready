from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from robotready import panorama_trial as trial
from robotready.api.app import create_app
from robotready.lake.inventory import Rights, inspect_image, selected_files


def fixture(tmp_path):
    root = tmp_path / "Örnek arşiv"
    root.mkdir()
    rights = Rights(source="synthetic", source_root=str(root.resolve()), license="test",
                    authorization="generated", local_processing=True, previews=True)
    return root, tmp_path / "outputs", rights


def test_limit_reuse_and_private_api(tmp_path, monkeypatch):
    root, base, rights = fixture(tmp_path)
    for i in range(12):
        Image.new("RGB", (1024, 512), (i * 20, 0, 10)).save(root / f"39.77890{i}_30.514570.jpg")
    (root / "bad.jpg").touch()
    (root / "39.810000_30.510000.jpg").touch()
    originals = {p: p.read_bytes() for p in root.iterdir()}
    opened = set()
    previous = Path.open

    def track(path, *a, **kw):
        if path.is_relative_to(root):
            opened.add(path)
        return previous(path, *a, **kw)

    monkeypatch.setattr(Path, "open", track)
    home, report = trial.prepare(root, base, rights)
    assert len(opened) == report["done"] == report["selected"] == 5
    assert report["views"] == 30 and report["attempts"] == 5
    assert all("39.77890" in p.name for p in opened)
    again, repeat = trial.prepare(root, base, rights)
    assert again == home and repeat["attempts"] == 0
    assert len(opened) == 5
    assert {p: p.read_bytes() for p in root.iterdir()} == originals
    monkeypatch.setenv("ROBOTREADY_LAKE", str(home))
    monkeypatch.setenv("ROBOTREADY_LOCAL_PREVIEW", "1")
    monkeypatch.delenv("ROBOTREADY_PUBLIC_DEMO", raising=False)
    with TestClient(create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 88)) as c:
        url = "/v1/lake?region=" + trial.REGION
        assert c.get(url).status_code == 404
        c.headers.update({"X-RobotReady-Local": "1"})
        points = c.get(url).json()["points"]
        assert len(points) == 5
        for point in points:
            for yaw in range(0, 360, 60):
                view = c.get(url, params={"region": trial.REGION, "image": point["id"], "yaw": yaw}).json()
                assert view["preview"] and view["yaw"] == yaw
                assert not view["routing_evidence"] and view["segment"] is None and not view["models"]
        (home.parent / "metadata" / "rights.json").unlink()
        assert c.get(url).status_code == 503


def test_refuse_before_open(tmp_path, monkeypatch):
    root, base, rights = fixture(tmp_path)
    monkeypatch.setattr(trial, "sample", lambda _: pytest.fail("unexpected scan"))
    for update in ({"previews": False}, {"source_root": str(base)}):
        with pytest.raises(PermissionError):
            trial.prepare(root, base, rights.model_copy(update=update))
    assert not base.exists()


def test_partial_and_oversized_jpeg(tmp_path):
    root, base, rights = fixture(tmp_path)
    (root / "39.779000_30.515000.jpg").write_bytes(b"bad")
    Image.new("RGB", (100, 100)).save(root / "39.779100_30.515000.jpg")
    path = root / "39.779200_30.515000.jpg"
    Image.new("RGB", (8192, 4096)).save(path)
    with pytest.raises(ValueError):
        inspect_image(path)
    home, report = trial.prepare(root, base, rights)
    assert report["unreadable"] == 2 and report["done"] == 1 and report["views"] == 6
    with sqlite3.connect(home / "index.sqlite") as db:
        assert db.execute("SELECT json_extract(metadata,'$.width') FROM images WHERE state='done'").fetchone()[0] == 8192


def test_empty_and_output_inside_archive(tmp_path):
    root, base, rights = fixture(tmp_path)
    with pytest.raises(ValueError):
        trial.prepare(root, base, rights)
    (root / "39.779000_30.515000.jpg").touch()
    with pytest.raises(ValueError):
        trial.prepare(root, root, rights)
    assert len(list(root.iterdir())) == 1


def test_sample_paths_must_stay_inside(tmp_path):
    root, base, _ = fixture(tmp_path)
    base.touch()
    for name in ("../outputs", str(base)):
        with pytest.raises(ValueError):
            list(selected_files(root, [name]))
