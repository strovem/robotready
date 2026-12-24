"""Acceptance tests for sample-audit-v1 subset resolution, diversity, control holdout, and header audit."""
from hashlib import sha256
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from robotready import panorama_trial, sample_audit as cli
from robotready.lake import sample_audit
from robotready.lake.inventory import Rights


@pytest.fixture
def streets_dir(tmp_path):
    folder = tmp_path / "streets"
    folder.mkdir()
    cells = ["20-609-795", "20-610-795"]
    (folder / "index.json").write_text(
        json.dumps(dict(version=1, cells=cells, source_sha256="c" * 64))
    )
    lines = [
        ["10-0", 1, "Single St", [[39.77, 30.47], [39.77, 30.53]]],
        ["20-0", 1, "Multi A", [[39.78, 30.47], [39.78, 30.53]]],
        ["21-0", 0, "Multi B", [[39.7802, 30.47], [39.7802, 30.53]]],
    ]
    for cell in cells:
        (folder / (cell + ".json")).write_text(json.dumps(lines))
    return folder


def _write_rights(root: Path, metadata: Path, *, source_root: Path | None = None):
    metadata.mkdir(parents=True, exist_ok=True)
    rights = Rights(
        source="synthetic unit test fixture",
        license="CC0-1.0",
        authorization="local test execution",
        source_root=str((source_root or root).resolve()),
        local_processing=True,
        previews=False,
        inference=False,
    )
    (metadata / "rights.json").write_text(rights.model_dump_json(), encoding="utf-8")


def test_empty_and_small_archive(tmp_path, streets_dir):
    empty = tmp_path / "empty"
    empty.mkdir()
    report, records = sample_audit.audit(empty, "lat-lon", streets_dir, budget=10)
    assert report["schema"] == "sample-audit-v1"
    assert report["sample"]["selected_locations"] == 0
    assert report["sample"]["cell_evenness"] is None
    assert report["sample"]["stratum_evenness"] is None
    assert report["sample"]["median_per_cell"] is None
    assert report["sample"]["cell_coverage_ratio"] is None
    assert len(report["sample"]["empty_strata"]) == 8
    assert records == []
    assert not report["file_inspection"]["enabled"]
    assert not report["file_inspection"]["pixels_read"]
    assert not report["queued_for_ai"] and not report["direct_city_projection_valid"]

    small = tmp_path / "small"
    small.mkdir()
    (small / "39.770000_30.510000.jpg").touch()
    report, records = sample_audit.audit(small, "lat-lon", streets_dir, budget=10)
    assert report["sample"]["selected_locations"] == 1
    assert report["sample"]["resolved_files"] == 1
    assert report["sample"]["cell_evenness"] is None
    assert report["sample"]["stratum_evenness"] is None
    assert report["sample"]["median_per_cell"] == 1.0
    assert report["sample"]["cell_coverage_ratio"] == 1.0
    assert len(records) == 1


def test_duplicate_resolution_and_control_group_isolation(tmp_path, streets_dir):
    root = tmp_path / "archive"
    (root / "a").mkdir(parents=True)
    (root / "b").mkdir(parents=True)
    # Two files sharing the same central-pilot coordinate (inside:single).
    dup_name = "39.770000_30.510000.jpg"
    rel_a, rel_b = f"a/{dup_name}", f"b/{dup_name}"
    (root / rel_a).touch()
    (root / rel_b).touch()
    expected_winner = min(
        [rel_a, rel_b], key=lambda r: (sha256(os.fsencode(r)).digest(), r)
    )
    # Add points across outside and central strata so exclude_control still has candidates.
    extras = [
        "39.780100_30.480000.jpg",  # outside:multiple
        "39.760000_30.480000.jpg",  # outside:none
        "39.805000_30.520000.jpg",  # outside:missing
    ]
    for name in extras:
        (root / name).touch()

    control_before = panorama_trial.sample(root, 100)
    # Without holdout, control coordinate (central pilot) is included and overlap is reported.
    report_with, records_with = sample_audit.audit(
        root, "lat-lon", streets_dir, budget=10, exclude_control=False
    )
    assert report_with["control_group"]["unique_locations"] == 1
    assert report_with["control_group"]["overlap_locations"] == 1
    assert report_with["control_group"]["overlap_files"] == 1
    assert report_with["sample"]["duplicate_coord_files"] == 1
    winner_rec = [r for r in records_with if r["rel_path"] in (rel_a, rel_b)]
    assert len(winner_rec) == 1 and winner_rec[0]["rel_path"] == expected_winner

    # With holdout, control coordinate is strictly excluded from selection and overlap is zero.
    report_held, records_held = sample_audit.audit(
        root, "lat-lon", streets_dir, budget=10, exclude_control=True
    )
    assert report_held["control_group"]["excluded_from_sample"] is True
    assert report_held["control_group"]["overlap_locations"] == 0
    assert report_held["control_group"]["overlap_files"] == 0
    assert report_held["sample"]["eligible_locations"] == len(extras)
    assert report_held["sample"]["selected_locations"] == len(extras)
    assert all(not r["control_overlap"] for r in records_held)
    assert report_held["control_group"]["modified"] is False
    assert panorama_trial.sample(root, 100) == control_before


def test_representation_and_diversity_metrics(tmp_path, streets_dir):
    root = tmp_path / "grid"
    root.mkdir()
    # Heavy cluster in outside:none (20 points in 1 cell) + 2 points in inside:single + 2 in outside:missing.
    for i in range(20):
        (root / f"{39.7550 + i * 0.0001:.6f}_30.480000.jpg").touch()
    (root / "39.770000_30.510000.jpg").touch()
    (root / "39.770000_30.525000.jpg").touch()
    (root / "39.810000_30.510000.jpg").touch()
    (root / "39.810000_30.525000.jpg").touch()

    report, _ = sample_audit.audit(root, "lat-lon", streets_dir, budget=6)
    rep = report["representation"]
    assert report["sample"]["selected_locations"] == 6
    assert rep["outside:none"]["archive_candidates"] == 20
    assert rep["outside:none"]["sample_selected"] == 2
    assert rep["inside:single"]["sample_selected"] == 2
    assert rep["outside:missing"]["sample_selected"] == 2
    assert rep["inside:single"]["oversampling_factor"] > 1.0
    assert rep["outside:none"]["oversampling_factor"] < 1.0
    assert report["sample"]["stratum_evenness"] == 1.0
    assert report["sample"]["cell_evenness"] is not None
    assert report["sample"]["max_per_cell"] >= 1
    assert report["sample"]["median_per_cell"] is not None
    assert report["sample"]["missing_map_locations"] == 2
    assert report["sample"]["missing_map_selected"] == 2


def test_no_image_reads_without_flag_and_permission_gate(tmp_path, streets_dir, monkeypatch):
    root = tmp_path / "private"
    root.mkdir()
    secret = root / "secret_39.770000_30.510000.jpg"
    secret.write_bytes(b"not-a-real-jpeg")

    original_open = Path.open

    def block_source(path, *args, **kwargs):
        assert not path.is_relative_to(root), f"Unexpected read of {path}"
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", block_source)
    report, _ = sample_audit.audit(root, "lat-lon", streets_dir, budget=5, inspect_headers=False)
    assert report["file_inspection"]["enabled"] is False
    assert report["file_inspection"]["pixels_read"] is False

    # Missing rights.json blocks header inspection without opening any image.
    with pytest.raises(PermissionError):
        sample_audit.audit(root, "lat-lon", streets_dir, budget=5, inspect_headers=True)

    # Rights bound to a different source_root also raise PermissionError without opening any image.
    wrong_meta = tmp_path / "wrong_meta"
    other = tmp_path / "other"
    other.mkdir()
    _write_rights(root, wrong_meta, source_root=other)
    with pytest.raises(PermissionError):
        sample_audit.audit(
            root, "lat-lon", streets_dir, budget=5, inspect_headers=True, metadata=wrong_meta
        )


def test_header_inspection_errors_and_privacy(tmp_path, streets_dir):
    root = tmp_path / "media"
    root.mkdir()
    meta = tmp_path / "meta"
    _write_rights(root, meta)

    # 1) Valid 2:1 JPEG with EXIF orientation 6 and conflicting GPS (> 10 m away).
    jpeg_path = root / "privA_39.770000_30.510000.jpg"
    exif = Image.Exif()
    exif[274] = 6  # rotated orientation
    exif[34853] = {1: "N", 2: (39.0, 50.0, 0.0), 3: "E", 4: (30.0, 35.0, 0.0)}
    Image.new("RGB", (64, 32), (10, 20, 30)).save(jpeg_path, format="JPEG", exif=exif)

    # 2) Valid 2:1 PNG.
    png_path = root / "privB_39.780100_30.480000.png"
    Image.new("RGB", (64, 32), (40, 50, 60)).save(png_path, format="PNG")

    # 3) Byte-identical duplicate content of #2 under a different coordinate.
    dup_bytes = root / "privC_39.760000_30.480000.png"
    dup_bytes.write_bytes(png_path.read_bytes())

    # 4) Non-2:1 image (PanoramaShapeError).
    bad_shape = root / "privD_39.780100_30.510000.png"
    Image.new("RGB", (64, 48), (70, 80, 90)).save(bad_shape, format="PNG")

    # 5) Corrupt file (UnidentifiedImageError).
    corrupt = root / "privE_39.805000_30.520000.jpg"
    corrupt.write_bytes(b"corrupted bytes")

    report, records = sample_audit.audit(
        root, "lat-lon", streets_dir, budget=10, inspect_headers=True, metadata=meta
    )
    insp = report["file_inspection"]
    assert insp["enabled"] is True and insp["rights_verified"] is True
    assert insp["pixels_read"] is True and insp["ai_ran"] is False
    assert insp["checked"] == 5
    assert insp["readable"] == 3
    assert insp["unreadable"] == 2
    assert insp["duplicate_content_hashes"] == 1
    assert insp["orientation_flagged"] == 1
    assert insp["location_conflicts"] == 1
    assert insp["exif_present"] >= 1 and insp["exif_gps_present"] == 1
    assert insp["formats"] == {"JPEG": 1, "PNG": 2}
    assert insp["errors"] == {"PanoramaShapeError": 1, "UnidentifiedImageError": 1}
    assert insp["max_width"] == 64 and insp["max_height"] == 32
    assert insp["source_bytes"] > 0

    serialized = json.dumps(report)
    summary_text = cli.format_summary(report, 0.1)
    assert "bounds" not in report
    for secret_token in ("privA", "privB", "privC", "privD", "privE", "39.77", "30.51", "39.805", str(root)):
        assert secret_token not in serialized
        assert secret_token not in summary_text
    assert len(records) == 5


def test_private_manifest_safety(tmp_path, streets_dir):
    root = tmp_path / "src"
    root.mkdir()
    (root / "39.770000_30.510000.jpg").touch()
    report, records = sample_audit.audit(root, "lat-lon", streets_dir, budget=5)

    with pytest.raises(ValueError):
        sample_audit.write_private_manifest(root / "manifest.json", root, records, report)

    link_dest = tmp_path / "link.json"
    link_dest.symlink_to(tmp_path / "target.json")
    with pytest.raises(ValueError):
        sample_audit.write_private_manifest(link_dest, root, records, report)

    safe_dest = tmp_path / "out" / "private_manifest.json"
    sample_audit.write_private_manifest(safe_dest, root, records, report)
    data = json.loads(safe_dest.read_text(encoding="utf-8"))
    assert data["private_local_only"] is True and data["do_not_commit"] is True
    assert data["items"][0]["rel_path"] == "39.770000_30.510000.jpg"
    assert str(root) not in json.dumps(data)


def test_cli_output_and_guards(tmp_path, streets_dir, monkeypatch, capsys):
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    root = tmp_path / "src"
    root.mkdir()
    (root / "hidden_39.770000_30.510000.jpg").touch()
    (root / "hidden_39.805000_30.520000.jpg").touch()
    out_json = tmp_path / "audit.json"
    manifest_json = tmp_path / "manifest.json"

    monkeypatch.setattr("sys.argv", [
        "sample_audit", "--source", str(root), "--filename-order", "lat-lon",
        "--streets", "--streets-dir", str(streets_dir),
        "--budget", "5", "--exclude-control",
        "--output", str(out_json), "--private-manifest", str(manifest_json),
    ])
    cli.main()
    stdout = capsys.readouterr().out
    assert "sample-audit-v1" in stdout
    assert "hidden" not in stdout and "39.805" not in stdout and str(root) not in stdout
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["schema"] == "sample-audit-v1"
    assert data["control_group"]["excluded_from_sample"] is True
    assert data["control_group"]["overlap_locations"] == 0
    assert data["sample"]["selected_locations"] == 1
    assert manifest_json.is_file()

    # Demo mode rejected.
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    monkeypatch.setattr("sys.argv", [
        "sample_audit", "--source", str(root), "--filename-order", "lat-lon",
        "--streets", "--streets-dir", str(streets_dir),
    ])
    with pytest.raises(SystemExit):
        cli.main()

    # --streets-dir without --streets rejected.
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")
    monkeypatch.setattr("sys.argv", [
        "sample_audit", "--source", str(root), "--filename-order", "lat-lon",
        "--streets-dir", str(streets_dir),
    ])
    with pytest.raises(SystemExit):
        cli.main()
