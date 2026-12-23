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


def test_16k_jpeg_retries_prior_failure_without_full_decode(tmp_path, monkeypatch):
    import warnings
    from PIL import JpegImagePlugin

    root, base, rights = fixture(tmp_path)
    path = root / "39.779200_30.515000.jpg"
    with Image.new("L", (16384, 8192), 127) as original:
        original.save(path)
    limit = Image.MAX_IMAGE_PIXELS
    load = JpegImagePlugin.JpegImageFile.load
    sizes = []

    def check_load(image, *args, **kwargs):
        sizes.append(image.size)
        assert image.size[0] <= 2048 and image.size[1] <= 1024
        return load(image, *args, **kwargs)

    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "load", check_load)
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with monkeypatch.context() as patch:
            patch.setattr(JpegImagePlugin.JpegImageFile, "draft", lambda *args: None)
            home, report = trial.prepare(root, base, rights)
            assert report["failures"] == {"PanoramaReductionError": 1}
            assert not sizes
        recovered, report = trial.prepare(root, base, rights)
        assert recovered == home
        assert report["done"] == 1 and report["views"] == 6 and not report["failures"]
        assert (report["width"], report["height"]) == (16384, 8192)
        assert (2048, 1024) in sizes
        assert Image.MAX_IMAGE_PIXELS == limit
        with pytest.raises(Image.DecompressionBombWarning):
            inspect_image(path)


def test_panorama_bounds_reject_oversize_headers(tmp_path):
    from robotready.lake.inventory import PanoramaSizeError
    path = tmp_path / "header.jpg"
    Image.new("RGB", (128, 64)).save(path)
    data = bytearray(path.read_bytes())
    offset = data.index(b"\xff\xc0") + 5
    for width in (16386, 20000):
        data[offset:offset+4] = (width//2).to_bytes(2, "big") + width.to_bytes(2, "big")
        path.write_bytes(data)
        if width == 16386:
            with pytest.warns(Image.DecompressionBombWarning), pytest.raises(PanoramaSizeError):
                inspect_image(path, trial=True)
        else:
            with pytest.raises(Image.DecompressionBombError):
                inspect_image(path, trial=True)


def test_surface_permissions_and_missing_weights(tmp_path, monkeypatch):
    root, base, rights = fixture(tmp_path)
    monkeypatch.setattr(trial, "sample", lambda _: pytest.fail("source scanned too early"))
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "1")
    with pytest.raises(PermissionError):
        trial.prepare(root, base, rights, surface=True)
    allowed = rights.model_copy(update={"inference": True})
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "0")
    with pytest.raises(PermissionError):
        trial.prepare(root, base, allowed, surface=True)
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "1")
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with pytest.raises(PermissionError):
        trial.prepare(root, base, allowed, surface=True)
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    monkeypatch.setattr(trial.SegFormerONNXProvider, "diagnostic", lambda self: "missing weights")
    with pytest.raises(RuntimeError, match="missing weights"):
        trial.prepare(root, base, allowed, surface=True)
    assert not base.exists()


def test_real_surface_trial(tmp_path, monkeypatch):
    import os
    if os.getenv("REAL_VISION") != "1":
        pytest.skip("requires pinned SegFormer weights")
    from robotready.lake import worker

    root, base, rights = fixture(tmp_path)
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "1")
    Image.linear_gradient("L").resize((1024, 512)).save(root / "39.778906_30.514570.jpg")
    preview, _ = trial.prepare(root, base, rights)
    allowed = rights.model_copy(update={"inference": True})
    for cls in ("Detector", "DepthProvider"):
        monkeypatch.setattr(worker, cls, type(cls, (), {
            "revision": "unused", "__init__": lambda *a, **k: pytest.fail("extra provider")}))
    progress = []
    home, report = trial.prepare(root, base, allowed, surface=True, progress=progress.append)
    assert home != preview and progress == [1]
    assert report["done"] == 1 and report["views"] == 6 and report["cached"] == 0
    _, second = trial.prepare(root, base, allowed, surface=True)
    assert second["cached"] == 1 and second["attempts"] == 0
    monkeypatch.setenv("ROBOTREADY_LAKE", str(home))
    monkeypatch.setenv("ROBOTREADY_LOCAL_PREVIEW", "1")
    with TestClient(create_app(panorama_trial=True, surface_trial=True),
                    base_url="http://127.0.0.1", client=("127.0.0.1", 88)) as c:
        assert c.get("/v1/profiles").json()["surface_trial"]
        c.headers.update({"X-RobotReady-Local": "1"})
        url = "/v1/lake?region=" + trial.REGION
        assert not c.get(url + "&layer=sidewalks").json()["manual_only"]
        for yaw in range(0, 360, 60):
            target = url + f"&image=1&yaw={yaw}"
            view = c.get(target).json()
            assert view["layers"] == ["real"] and len(view["models"]) == 1
            assert "segformer" in view["models"][0]["id"]
            assert view["segment"] is None and not view["routing_evidence"]
            overlay = c.get(target + "&overlay=real").json()
            assert overlay["preview"] and overlay["preview"] != view["preview"]
            assert c.get(target + "&overlay=detector").status_code == 404


def test_benchmark_cap_and_prefix(tmp_path):
    root, base, rights = fixture(tmp_path)
    for i in range(135):
        (root / f"39.778{i:03d}_30.514570.jpg").touch()
    selection = trial.sample(root, trial.BENCHMARK)
    assert len(selection) == 100
    assert trial.sample(root) == selection[:5]
    with pytest.raises(ValueError):
        trial.prepare(root, base, rights, limit=101, surface=True)
    with pytest.raises(ValueError):
        trial.prepare(root, base, rights, limit=100)
    assert not base.exists()


def test_surface_benchmark_reuses_content_and_resumes(tmp_path, monkeypatch):
    import os
    if os.getenv("REAL_VISION") != "1":
        pytest.skip("requires pinned SegFormer weights")
    from robotready.lake import worker

    root, base, rights = fixture(tmp_path)
    rights = rights.model_copy(update={"inference": True})
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "1")
    for i in range(101):
        Image.new("RGB", (128, 64), "red").save(root / f"39.778{i:03d}_30.514570.jpg")
    names = trial.sample(root, 100)
    first, small = trial.prepare(root, base, rights, surface=True)
    assert small["fresh"] == 1 and small["done"] == 5

    # The original five names stay put. The next camera has new content.
    Image.new("RGB", (128, 64), "blue").save(root / names[5])
    processed = []
    process = worker.process

    def record(home, config, row, providers):
        processed.append(row["path"])
        return process(home, config, row, providers)

    monkeypatch.setattr(worker, "process", record)
    log = []

    def interrupt(n):
        if n == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        trial.prepare(root, base, rights, surface=True, limit=100, progress=interrupt, notify=log.append)
    assert any("alınan analiz: 1" in line for line in log)
    assert not processed
    home, report = trial.prepare(root, base, rights, surface=True, limit=100)
    assert first != home and report["done"] == 100 and report["cached"] == 3
    assert report["fresh"] == 1 and processed == [names[5]]
    assert report["views"] == 12 and sum(report["locations"].values()) == 100
    assert len(list((home / "thumbnails").rglob("*-real.jpg"))) == 12
    with sqlite3.connect(first / "index.sqlite") as db:
        assert db.execute("SELECT count(*) FROM images").fetchone()[0] == 5
    with sqlite3.connect(home / "index.sqlite") as db:
        assert db.execute("SELECT count(*) FROM matches WHERE segment IS NOT NULL").fetchone()[0] == 0
    _, repeat = trial.prepare(root, base, rights, surface=True, limit=100)
    assert repeat["cached"] == 100 and repeat["fresh"] == repeat["attempts"] == 0


def test_trial_metrics_no_paths(tmp_path):
    from robotready.lake.trial_metrics import peak_mib, results_mib
    (tmp_path / "fixture").write_bytes(bytes(1024))
    assert results_mib(tmp_path) == 1 / 1024
    value = peak_mib()
    assert value is None or value > 0
