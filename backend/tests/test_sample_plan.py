"""Acceptance tests for deterministic stratified geographic sample plan v1."""
from contextlib import closing
import json
import os
from pathlib import Path
import random
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from robotready import coverage, panorama_trial
from robotready.api.app import create_app
from robotready.lake import sample_plan
from robotready.lake.coverage import Inventory, build, viewport
from robotready.providers.geo.atlas import catalog

URL = "/v1/local/coverage"
HEADERS = {"X-RobotReady-Local": "1"}


@pytest.fixture
def streets_dir(tmp_path):
    """Minimal offline 20-scale street cells covering single, multiple, none, and missing cases."""
    cells = ["20-609-795", "20-610-795"]
    (tmp_path / "index.json").write_text(
        json.dumps(dict(version=1, cells=cells, source_sha256="a" * 64))
    )
    # 20-609-795 (lon 30.45..30.50, lat 39.75..39.80) and 20-610-795 (lon 30.50..30.55, lat 39.75..39.80).
    # Intentionally omit 20-610-796 (lat >= 39.80) so points near 39.7999 or >= 39.80 hit "missing".
    lines = [
        # Single way near lat 39.7700, lon 30.47..30.53 (inside central pilot for lon >= 30.495, outside below).
        ["10-0", 1, "Single St", [[39.77, 30.47], [39.77, 30.53]]],
        # Parallel ways near lat 39.7800..39.78015 (multiple candidates within 25 m).
        ["20-0", 1, "Multi A", [[39.78, 30.47], [39.78, 30.53]]],
        ["21-0", 0, "Multi B", [[39.7802, 30.47], [39.7802, 30.53]]],
    ]
    for cell in cells:
        (tmp_path / (cell + ".json")).write_text(json.dumps(lines))
    return tmp_path


def test_empty_and_small_archive(streets_dir):
    db, info = build([], "lat-lon", streets=streets_dir, sample_budget=100)
    with closing(db):
        plan = info["sample"]
        assert plan["schema"] == "sample-plan-v1"
        assert plan["method"] == "stratified-grid-v1"
        assert plan["selected"] == 0 and plan["locations"] == 0
        assert plan["candidate_cells"] == 0 and plan["selected_cells"] == 0
        assert plan["bounds"] is None
        assert len(plan["empty_strata"]) == 8
        assert not plan["pixels_read"] and not plan["queued_for_ai"]
        assert not plan["equal_area_cells"] and not plan["direct_city_projection_valid"]

    names = [Path("39.770000_30.510000.jpg"), Path("39.780100_30.480000.jpg")]
    db, info = build(names, "lat-lon", streets=streets_dir, sample_budget=50)
    with closing(db):
        plan = info["sample"]
        assert plan["selected"] == 2 and plan["locations"] == 2
        assert plan["selected"] == min(50, info["unique"])
        assert len(viewport(db, 30, 39, 31, 40, sampled_only=True)) == 2


def test_repeated_coordinates_and_overlapping_pilots(streets_dir):
    packs = catalog()
    # Confirm central and north overlap around (39.794, 30.500).
    assert packs["osm_city_eskisehir"]["bbox"][3] > 39.794 > packs["osm_city_eskisehir_kuzey"]["bbox"][1]
    base_names = [
        "39.794000_30.500000.jpg",  # overlaps both pilots, near missing edge -> inside:missing or none
        "39.770000_30.510000.jpg",  # inside:single
        "39.780100_30.510000.jpg",  # inside:multiple
        "39.760000_30.510000.jpg",  # inside:none
        "39.770000_30.480000.jpg",  # outside:single
        "39.780100_30.480000.jpg",  # outside:multiple
        "39.760000_30.480000.jpg",  # outside:none
        "39.805000_30.520000.jpg",  # outside:missing
    ]
    duplicated = base_names + ["dup_" + n for n in base_names] + ["39.77_30.51.png"]
    db_once, info_once = build(map(Path, base_names), "lat-lon", streets=streets_dir, sample_budget=100)
    db_dup, info_dup = build(map(Path, duplicated), "lat-lon", streets=streets_dir, sample_budget=100)
    with closing(db_once), closing(db_dup):
        assert info_dup["unique"] == len(base_names)
        assert info_dup["pilots"]["overlap"] == 1
        assert info_dup["sample"]["locations"] == len(base_names)
        assert info_dup["sample"]["selected"] == len(base_names)
        assert info_dup["sample"]["strata"] == info_once["sample"]["strata"]
        inside_sum = sum(v["candidates"] for k, v in info_dup["sample"]["strata"].items() if k.startswith("inside:"))
        outside_sum = sum(v["candidates"] for k, v in info_dup["sample"]["strata"].items() if k.startswith("outside:"))
        assert inside_sum == info_dup["pilots"]["inside"]
        assert outside_sum == info_dup["pilots"]["outside"]
        assert info_dup["sample"]["missing_map_locations"] >= 1
        assert info_dup["sample"]["missing_map_selected"] == info_dup["sample"]["missing_map_locations"]


def test_dense_cell_round_robin_and_surplus_transfer(streets_dir):
    # 500 points in one 0.01° cell -> budget 50 selects 50 from 1 cell.
    dense = [Path(f"{39.761 + (i // 25) * 0.0001:.6f}_{30.471 + (i % 25) * 0.0001:.6f}.jpg") for i in range(500)]
    db, info = build(dense, "lat-lon", streets=streets_dir, sample_budget=50)
    with closing(db):
        plan = info["sample"]
        assert plan["selected"] == 50 and plan["selected_cells"] == 1
        assert plan["candidate_cells"] == 1
        assert len(viewport(db, 30, 39, 31, 40, sampled_only=True)) == 50

    # Direct cell allocation: [500, 5] with budget 10 -> 5 from each cell.
    cells = [(b"a", 1, 1, 500), (b"b", 2, 1, 5)]
    assert sample_plan.allocate_cells(cells, 10) == [(1, 1, 5), (2, 1, 5)]

    # 20 distinct cells with budget 10 -> 10 distinct cells, 1 each.
    twenty = [(bytes([i]), i, 0, 100) for i in range(20)]
    alloc = sample_plan.allocate_cells(twenty, 10)
    assert len(alloc) == 10 and all(count == 1 for _, _, count in alloc)

    # Small stratum surplus transfers to larger stratum.
    quotas = sample_plan.allocate_strata({"outside:single": 3, "outside:none": 500}, 20)
    assert quotas["outside:single"] == 3 and quotas["outside:none"] == 17
    assert sum(quotas.values()) == 20

    # Tiny budget smaller than non-empty strata count.
    tiny = sample_plan.allocate_strata({s: 10 for s in sample_plan.STRATA}, 3)
    assert sum(tiny.values()) == 3 and all(v in (0, 1) for v in tiny.values())


def test_order_formatting_and_hashseed_invariance(streets_dir):
    base = [
        f"{39.76 + (i % 10) * 0.002:.6f}_{30.47 + (i // 10) * 0.006:.6f}.jpg"
        for i in range(80)
    ]
    # Add missing-edge points and multi-way points.
    base.extend([f"39.780100_{30.47 + i * 0.002:.6f}.jpg" for i in range(15)])
    base.extend([f"39.805000_{30.50 + i * 0.002:.6f}.jpg" for i in range(10)])

    def coords_selected(names, seed="fixed-seed-1"):
        db, info = build(map(Path, names), "lat-lon", streets=streets_dir, sample_budget=25, sample_seed=seed)
        with closing(db):
            rows = db.execute("SELECT lon, lat FROM points WHERE sampled=1 ORDER BY lon, lat").fetchall()
            return rows, info["sample"]

    forward, plan_f = coords_selected(base)
    reversed_sel, plan_r = coords_selected(list(reversed(base)))
    shuffled = list(base)
    random.Random(42).shuffle(shuffled)
    formatted = [f"C_drive/dir_{idx}/" + name.replace("00.jpg", ".png") for idx, name in enumerate(shuffled)]
    formatted_sel, plan_fmt = coords_selected(formatted)

    assert forward == reversed_sel == formatted_sel
    assert plan_f == plan_r == plan_fmt
    assert len(forward) == 25

    # Verify identical selection across a different PYTHONHASHSEED in a subprocess.
    code = (
        "import json; from pathlib import Path; "
        "from robotready.lake.coverage import build; "
        f"names = {base!r}; "
        f"db, info = build(map(Path, names), 'lat-lon', streets=Path({str(streets_dir)!r}), "
        "sample_budget=25, sample_seed='fixed-seed-1'); "
        "rows = db.execute('SELECT lon, lat FROM points WHERE sampled=1 ORDER BY lon, lat').fetchall(); "
        "db.close(); print(json.dumps(rows))"
    )
    out = subprocess.check_output(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ, PYTHONHASHSEED="12345"),
        text=True,
    )
    assert [tuple(r) for r in json.loads(out)] == forward


def test_cluster_filters_sampled_before_grouping(streets_dir):
    # 500 points in multiple-way band; budget 5 -> filtered viewport returns 5 single sampled pins.
    paths = [Path(f"39.780100_{30.471 + i * 0.00001:.6f}.jpg") for i in range(500)]
    db, info = build(paths, "lat-lon", streets=streets_dir, sample_budget=5)
    with closing(db):
        assert info["sample"]["selected"] == 5
        sampled_pins = viewport(db, 30, 39, 31, 40, "multiple", sampled_only=True)
        assert len(sampled_pins) == 5
        assert all(p["sampled"] is True and p["street"] == "multiple" and p["id"] is not None for p in sampled_pins)
        # Unfiltered multiple view clusters into 1 multi-location cell with no sampled/street badge.
        all_pins = viewport(db, 30, 39, 31, 40, "multiple")
        assert len(all_pins) == 1 and all_pins[0]["locations"] == 500
        assert "sampled" not in all_pins[0] and "street" not in all_pins[0]


def test_api_guards_no_pixel_reads_and_coordinate_free_export(streets_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    root = tmp_path / "private_photos"
    root.mkdir()
    for name in ("secret_39.770000_30.510000.jpg", "secret_39.780100_30.480000.jpg",
                 "secret_39.760000_30.480000.jpg", "secret_39.805000_30.520000.jpg"):
        (root / name).touch()

    original = Path.open

    def no_image_read(path, *args, **kwargs):
        assert not path.is_relative_to(root), f"Opened input image {path}"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", no_image_read)

    # Without sampling enabled, sampled=true returns 409.
    with Inventory(root, "lat-lon", 0, streets=streets_dir).running() as plain:
        with TestClient(create_app(inventory=plain), base_url="http://127.0.0.1",
                        client=("127.0.0.1", 88)) as c:
            assert c.get(URL + "?sampled=true", headers=HEADERS).status_code == 409

    # With sampling enabled, guard checks + privacy + export allowlist.
    with Inventory(root, "lat-lon", 0, streets=streets_dir, sample_budget=2, sample_seed="seed-x").running() as inv:
        with TestClient(create_app(inventory=inv), base_url="http://127.0.0.1",
                        client=("127.0.0.1", 88)) as c:
            assert c.get(URL + "?sampled=true").status_code == 404
            resp = c.get(URL + "?sampled=true", headers=HEADERS)
            assert resp.status_code == 200
            assert "no-store" in resp.headers["cache-control"]
            body = resp.json()
            assert "secret" not in resp.text and str(root) not in resp.text
            assert body["sample"]["selected"] == 2
            assert len(body["points"]) == 2
            assert all(p["sampled"] is True for p in body["points"])

        exported = sample_plan.export_summary(inv.info["sample"], inv.info["streets"])
        assert "bounds" not in exported
        assert exported["source_sha256"] == "a" * 64
        assert exported["radius_m"] == 25
        for token in ("secret", "39.77", "30.51", "39.78", "30.48", str(root)):
            assert token not in json.dumps(exported)

        text = coverage.archive_summary(inv.info, 0.2)
        assert "Coğrafi örneklem planı" in text and "seed-x" in text
        for token in ("secret", "39.77", "30.51", str(root)):
            assert token not in text


def test_validation_and_cli_errors(streets_dir, tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        build([], "lat-lon", streets=None, sample_budget=10)
    for bad_budget in (0, -1, 1001, True, 10.5):
        with pytest.raises(ValueError):
            sample_plan.validate_options(bad_budget, "ok")
    for bad_seed in ("", "bad seed", "a" * 65, "../x"):
        with pytest.raises(ValueError):
            sample_plan.validate_options(10, bad_seed)

    root = tmp_path / "src"
    root.mkdir()
    for bad_args in (
        ["coverage", "--source", str(root), "--filename-order", "lat-lon", "--sample", "10"],
        ["coverage", "--source", str(root), "--filename-order", "lat-lon", "--streets", "--watch", "30", "--sample", "10"],
        ["coverage", "--source", str(root), "--filename-order", "lat-lon", "--streets", "--sample", "1001"],
        ["coverage", "--source", str(root), "--filename-order", "lat-lon", "--streets-dir", str(streets_dir)],
    ):
        monkeypatch.setattr("sys.argv", bad_args)
        with pytest.raises(SystemExit):
            coverage.main()


def test_panorama_trial_sample_unchanged(tmp_path):
    names = [f"39.77{i // 10:02d}0_{30.51 + (i % 10) * 0.0005:.6f}.jpg" for i in range(12)]
    for name in names:
        (tmp_path / name).touch()
    five = panorama_trial.sample(tmp_path, 5)
    twelve = panorama_trial.sample(tmp_path, 12)
    assert len(five) == 5 and len(twelve) == 12
    assert twelve[:5] == five
