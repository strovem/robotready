"""Durable worker resilience tests: pause/resume, crash recovery, disk relocation, and model-version isolation."""
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

from PIL import Image
import pytest

from robotready.lake import relocate as relocator
from robotready.lake import street_notes, trial_cache, worker
from robotready.lake.inventory import Rights
from robotready.lake.store import backup, setup, writer

REGION = "osm_city_eskisehir"


def _write_rights(meta: Path, source: Path, *, inference: bool = False, previews: bool = True):
    meta.mkdir(parents=True, exist_ok=True)
    rights = Rights(
        source="synthetic resilience fixture",
        license="CC0-1.0",
        authorization="local test only",
        source_root=str(source.resolve()),
        local_processing=True,
        previews=previews,
        inference=inference,
    )
    (meta / "rights.json").write_text(rights.model_dump_json(), encoding="utf-8")


def _make_panoramas(root: Path, count: int):
    root.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        name = f"39.77{i:02d}00_30.51{i:02d}00.jpg"
        Image.new("RGB", (128, 64), (20 + i * 25, 40 + i * 15, 80 + i * 10)).save(
            root / name, format="JPEG"
        )


def test_pause_and_resume_without_duplicate_processing(tmp_path, monkeypatch):
    src = tmp_path / "src"
    home = tmp_path / "lake"
    _make_panoramas(src, 6)
    _write_rights(src, src)
    setup(src, home)
    cfg = worker.configuration(src, REGION, "off", src, panorama=True, filename_order="lat-lon")

    with writer(home, cfg) as db:
        worker.scan(db, src, 10, 2, src, filename_order="lat-lon")
        assert worker.run(db, home, cfg, 2, 1, 1, 0) == 2

        pause = home / "PAUSE"
        pause.touch()
        assert worker.run(db, home, cfg, 10, 1, 1, 0) == 0
        pause.unlink()

        calls = []
        original_process = worker.process

        def spy(h, c, row, providers):
            calls.append(row["path"])
            return original_process(h, c, row, providers)

        monkeypatch.setattr(worker, "process", spy)
        assert worker.run(db, home, cfg, 10, 1, 1, 0) == 4
        assert len(calls) == 4
        assert db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0] == 6
        assert db.execute("SELECT count(*) FROM results").fetchone()[0] == 6


def test_subprocess_hard_crash_releases_lock_and_recovers(tmp_path, monkeypatch):
    src = tmp_path / "src"
    home = tmp_path / "lake"
    _make_panoramas(src, 4)
    _write_rights(src, src)
    setup(src, home)
    cfg = worker.configuration(src, REGION, "off", src, panorama=True, filename_order="lat-lon")
    with writer(home, cfg) as db:
        worker.scan(db, src, 10, 4, src, filename_order="lat-lon")

    crash_script = (
        "import os, json\n"
        "from pathlib import Path\n"
        "from robotready.lake.store import writer\n"
        "from robotready.lake import worker\n"
        f"home = Path({str(home)!r})\n"
        f"cfg = json.loads({json.dumps(cfg)!r})\n"
        "ctx = writer(home, cfg)\n"
        "db = ctx.__enter__()\n"
        "worker.run(db, home, cfg, 2, 1, 1, 0)\n"
        "with db:\n"
        "    db.execute(\"UPDATE images SET state='running', attempts=1 WHERE id IN "
        "(SELECT id FROM images WHERE state='pending' ORDER BY id LIMIT 2)\")\n"
        "os._exit(42)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", crash_script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 42, proc.stderr

    calls = []
    original_process = worker.process

    def spy(h, c, row, providers):
        calls.append(row["id"])
        return original_process(h, c, row, providers)

    monkeypatch.setattr(worker, "process", spy)
    with writer(home, cfg) as db:
        states = dict(db.execute("SELECT state, count(*) FROM images GROUP BY state"))
        assert states == {"done": 2, "pending": 2}
        assert db.execute("SELECT sum(attempts) FROM images WHERE state='pending'").fetchone()[0] == 0
        assert worker.run(db, home, cfg, 10, 1, 1, 0) == 2
        assert len(calls) == 2
        assert db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0] == 4


def test_relocate_disk_guards_and_resume_after_crash(tmp_path):
    disk_a = tmp_path / "disk_a"
    meta_a = tmp_path / "meta_a"
    disk_b = tmp_path / "disk_b"
    meta_b = tmp_path / "meta_b"
    home = tmp_path / "lake"

    _make_panoramas(disk_a, 4)
    _write_rights(meta_a, disk_a, inference=False)
    setup(disk_a, home)
    cfg_a = worker.configuration(disk_a, REGION, "off", meta_a, panorama=True, filename_order="lat-lon")

    with writer(home, cfg_a) as db:
        worker.scan(db, disk_a, 10, 4, meta_a, filename_order="lat-lon")
        assert worker.run(db, home, cfg_a, 2, 1, 1, 0) == 2
        with db:
            db.execute(
                "UPDATE images SET state='running', attempts=1 WHERE id="
                "(SELECT id FROM images WHERE state='pending' ORDER BY id LIMIT 1)"
            )

    # Simulate external disk move A -> B.
    shutil.move(str(disk_a), str(disk_b))
    shutil.move(str(meta_a), str(meta_b))

    # 1) meta_b still points to old disk_a -> PermissionError.
    with pytest.raises(PermissionError):
        relocator.relocate(home, disk_b, meta_b)

    # 2) Escalated rights (inference=True vs False) -> PermissionError.
    _write_rights(meta_b, disk_b, inference=True)
    with pytest.raises(PermissionError):
        relocator.relocate(home, disk_b, meta_b)

    # Restore exact matching rights bound to disk_b.
    _write_rights(meta_b, disk_b, inference=False)
    cfg_b = worker.configuration(disk_b, REGION, "off", meta_b, panorama=True, filename_order="lat-lon")
    with pytest.raises(ValueError):
        with writer(home, cfg_b):
            pass

    # 3) Missing file aborts relocation without mutating stored config.
    first_file = sorted(disk_b.glob("*.jpg"))[0]
    saved_bytes = first_file.read_bytes()
    first_file.unlink()
    with pytest.raises(ValueError, match="missing"):
        relocator.relocate(home, disk_b, meta_b)
    with sqlite3.connect(home / "index.sqlite") as check_db:
        assert json.loads(check_db.execute("SELECT document FROM config").fetchone()[0])["source"] == str(disk_a.resolve())

    # 4) Mutated file bytes abort relocation without mutating stored config.
    first_file.write_bytes(b"corrupted-after-move")
    with pytest.raises(ValueError, match="mismatched"):
        relocator.relocate(home, disk_b, meta_b)
    with sqlite3.connect(home / "index.sqlite") as check_db:
        assert json.loads(check_db.execute("SELECT document FROM config").fetchone()[0])["source"] == str(disk_a.resolve())

    # 5) Restore bytes and run relocation via CLI; confirm zero path leaks and clean resume.
    first_file.write_bytes(saved_bytes)
    res = subprocess.run(
        [sys.executable, "-m", "robotready.lake", "relocate",
         "--source", str(disk_b), "--home", str(home), "--metadata", str(meta_b)],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    payload = json.loads(res.stdout)
    assert payload["relocated"] is True and payload["verified_files"] == 4
    assert payload["states"] == {"done": 2, "pending": 2}
    assert str(disk_b) not in res.stdout and str(meta_b) not in res.stdout

    with sqlite3.connect(home / "index.sqlite") as check_db:
        event_detail = check_db.execute(
            "SELECT detail FROM events WHERE action='relocate'"
        ).fetchone()[0]
        assert str(disk_b) not in event_detail and str(disk_a) not in event_detail

    with writer(home, cfg_b) as db:
        assert worker.run(db, home, cfg_b, 10, 1, 1, 0) == 2
        assert db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0] == 4
        assert db.execute("SELECT count(*) FROM results").fetchone()[0] == 4


def test_model_version_change_isolates_lake_cache_and_notes(tmp_path, monkeypatch):
    src = tmp_path / "src"
    home_v1 = tmp_path / "lake_v1"
    home_v2 = tmp_path / "lake_v2"
    _make_panoramas(src, 1)
    _write_rights(src, src, inference=True, previews=True)
    setup(src, home_v1)
    setup(src, home_v2)

    monkeypatch.setattr(worker, "MODEL_REVISION", "rev-v1")
    cfg_v1 = worker.configuration(src, REGION, "surface", src, panorama=True, filename_order="lat-lon", overlays=True)
    with writer(home_v1, cfg_v1) as db:
        worker.scan(db, src, 5, 1, src, filename_order="lat-lon")
        with db:
            row = db.execute("SELECT id, sha, pose FROM images").fetchone()
            db.execute("UPDATE images SET state='done' WHERE id=?", (row["id"],))
            db.execute("INSERT INTO results(sha, observation) VALUES (?, ?)", (row["sha"], '{"views":[]}'))

    ctx = {"incomplete": False, "count": 1, "candidates": [{"way": "42", "distance_m": 5.0}]}
    key_v1 = street_notes.version(row["id"], row["sha"], row["pose"], cfg_v1["hash"], ctx)
    note = street_notes.StreetNote(image=row["id"], yaw=0, version=key_v1, revision=0, decision="visible", way="42")
    street_notes.save(home_v1, note, key_v1, ctx)

    # Simulate model revision upgrade.
    monkeypatch.setattr(worker, "MODEL_REVISION", "rev-v2")
    cfg_v2 = worker.configuration(src, REGION, "surface", src, panorama=True, filename_order="lat-lon", overlays=True)
    assert cfg_v2["hash"] != cfg_v1["hash"]

    # Old lake refuses mismatched revision.
    with pytest.raises(ValueError):
        with writer(home_v1, cfg_v2):
            pass
    # Relocate refuses mismatched revision.
    with pytest.raises(ValueError, match="model version changed"):
        relocator.relocate(home_v1, src, src)

    # Cache seed refuses cross-revision reuse.
    with writer(home_v2, cfg_v2) as db_v2:
        worker.scan(db_v2, src, 5, 1, src, filename_order="lat-lon")
        assert trial_cache.seed(db_v2, home_v2, tmp_path / "lake_v1", cfg_v2) == 0

    # Local notes remain intact under rev-v1 key and do not leak to rev-v2 key.
    key_v2 = street_notes.version(row["id"], row["sha"], row["pose"], cfg_v2["hash"], ctx)
    assert key_v2 != key_v1
    assert street_notes.read(home_v1, key_v2) == {}
    assert street_notes.read(home_v1, key_v1)[0]["decision"] == "visible"


def test_mid_run_backup_and_single_corrupt_file_isolation(tmp_path):
    src = tmp_path / "src"
    home = tmp_path / "lake"
    _make_panoramas(src, 3)
    _write_rights(src, src)
    setup(src, home)
    cfg = worker.configuration(src, REGION, "off", src, panorama=True, filename_order="lat-lon")
    with writer(home, cfg) as db:
        worker.scan(db, src, 10, 3, src, filename_order="lat-lon")
        middle = sorted(src.glob("*.jpg"))[1]
        middle.write_bytes(b"corrupted-mid-run")
        assert worker.run(db, home, cfg, 10, 3, 1, 0) == 3
        rows = db.execute("SELECT path, state, error FROM images ORDER BY path").fetchall()
        by_path = {row["path"]: (row["state"], row["error"]) for row in rows}
        assert by_path[middle.name] == ("failed", "ValueError")
        assert [v for k, v in by_path.items() if k != middle.name] == [("done", None), ("done", None)]
        copy_path = tmp_path / "mid_backup.sqlite"
        backup(db, copy_path)
    with sqlite3.connect(copy_path) as check_db:
        assert check_db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert check_db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0] == 2
