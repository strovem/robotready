"""Offline tests for reference-set-v1 validation, abstention policy, and privacy boundaries."""
from datetime import datetime, timezone
import json
from math import cos, degrees, radians
import os
from pathlib import Path
import random
import stat
import subprocess
import sys

from pydantic import ValidationError
import pytest

from robotready import panorama_trial, reference_eval
from robotready.lake import reference_set as rs
from robotready.lake import street_context, street_notes
from robotready.lake.inventory import Rights
from robotready.lake.pose import Pose
from robotready.lake.store import setup, writer
from robotready.lake.worker import configuration
from robotready.providers.geo import atlas
from robotready.providers.geo.geometry import EARTH_RADIUS_M
from robotready.providers.geo.osm_importer import import_osm_json_elements

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def _xy(x: float, y: float) -> dict[str, float]:
    return {
        "lon": 30.5 + degrees(x / (EARTH_RADIUS_M * cos(radians(39.77)))),
        "lat": 39.77 + degrees(y / EARTH_RADIUS_M),
    }


def _case(**overrides) -> dict:
    base = {
        "case_id": "case_01",
        "category": "single_street",
        "data_origin": "synthetic_fixture",
        "pose": {**_xy(50, 100), "accuracy_m": 2.0, "heading": 90.0},
        "panorama": False,
        "yaw": None,
        "expected_action": "match",
        "expected_segment": "OSM_W_3_0",
        "expected_way": None,
        "expected_side": None,
        "expected_sidewalk": "visible",
        "expected_flags": [],
        "provenance": "synthetic_geometry_probe_v1",
        "verified_at": NOW.isoformat(),
        "reviewer_note": "Synthetic fixture",
    }
    base.update(overrides)
    return base


@pytest.fixture
def hard_region(monkeypatch):
    # Two parallel footways (0, 18), isolated footway (100), T-junction (200),
    # vehicle centerline with sidewalk=left (320), 4-way crossing (400),
    # and opposing sidewalks 12 m apart (500, 512).
    points = [
        (0, 0), (100, 0),
        (0, 18), (100, 18),
        (0, 100), (100, 100),
        (0, 200), (50, 200), (100, 200), (50, 250),
        (0, 320), (100, 320),
        (0, 400), (50, 400), (100, 400), (50, 370), (50, 430),
        (0, 500), (100, 500),
        (0, 512), (100, 512),
    ]
    nodes = [dict(type="node", id=i, **_xy(x, y)) for i, (x, y) in enumerate(points, 1)]
    ways = [
        dict(type="way", id=1, nodes=[1, 2], tags={"highway": "footway"}),
        dict(type="way", id=2, nodes=[3, 4], tags={"highway": "footway"}),
        dict(type="way", id=3, nodes=[5, 6], tags={"highway": "footway"}),
        dict(type="way", id=4, nodes=[7, 8, 9], tags={"highway": "footway"}),
        dict(type="way", id=5, nodes=[8, 10], tags={"highway": "footway"}),
        dict(type="way", id=6, nodes=[11, 12], tags={"highway": "residential", "sidewalk": "left"}),
        dict(type="way", id=7, nodes=[13, 14, 15], tags={"highway": "footway"}),
        dict(type="way", id=8, nodes=[16, 14, 17], tags={"highway": "footway"}),
        dict(type="way", id=9, nodes=[18, 19], tags={"highway": "footway"}),
        dict(type="way", id=10, nodes=[20, 21], tags={"highway": "footway"}),
    ]
    graph = import_osm_json_elements(dict(elements=nodes + ways), split_edges=True)
    bbox = [_xy(-1, -100)["lon"], _xy(-1, -100)["lat"], _xy(101, 600)["lon"], _xy(101, 600)["lat"]]
    monkeypatch.setattr(atlas, "load_city", lambda key: graph)
    monkeypatch.setattr(atlas, "catalog", lambda: {"synthetic_hard": {"bbox": bbox}})
    return graph


def _write_street_cells(folder):
    folder.mkdir(parents=True, exist_ok=True)
    # 20-scale cell covering lon 30.45..30.55, lat 39.75..39.85
    cells = ["20-609-795", "20-610-795"]
    (folder / "index.json").write_text(
        json.dumps(dict(version=1, source_sha256="b" * 64, cells=cells)),
        encoding="utf-8",
    )
    lines = [
        ["1-0", 0, "Alpha St", [[39.7810, 30.4990], [39.7810, 30.5010]]],
        ["2-0", 1, "Beta St", [[39.7811, 30.4990], [39.7811, 30.5010]]],
        ["3-0", 0, "Single Ln", [[39.7850, 30.4990], [39.7850, 30.5010]]],
        ["4-0", 0, "Tie A", [[39.7830, 30.4990], [39.7830, 30.5010]]],
        ["5-0", 0, "Tie B", [[39.7832, 30.4990], [39.7832, 30.5010]]],
    ]
    for key in cells:
        (folder / f"{key}.json").write_text(json.dumps(lines), encoding="utf-8")
    return folder


def _build_saved_trial(tmp_path):
    root = tmp_path / "photos"
    root.mkdir()
    rights = Rights(
        source_root=str(root),
        source="synthetic",
        authorization="offline_fixture",
        license="CC0-1.0-SYNTHETIC",
        local_processing=True,
        previews=True,
        inference=True,
    )
    names = ["cam1.jpg", "cam2.jpg"]
    trial_dir = tmp_path / "surface-100-v1" / panorama_trial.trial_key(rights, names)
    metadata, home = trial_dir / "metadata", trial_dir / "results"
    setup(root, home)
    metadata.mkdir()
    (metadata / "rights.json").write_text(rights.model_dump_json(), encoding="utf-8")
    cfg = configuration(
        root, panorama_trial.REGION, "surface", metadata,
        panorama=True, filename_order="lat-lon", overlays=True,
    )
    pose1 = Pose(lat=39.7810, lon=30.5000).model_dump_json()
    pose2 = Pose(lat=39.7850, lon=30.5000).model_dump_json()
    sha1, sha2 = "1" * 64, "2" * 64
    views = [dict(yaw=y, models=[], surfaces=[], obstacles=[]) for y in (0, 60, 120)]
    with writer(home, cfg) as db, db:
        db.execute(
            "INSERT INTO images(id,path,sha,metadata,pose,state) VALUES(1,?,?,'{}',?,'done')",
            (names[0], sha1, pose1),
        )
        db.execute(
            "INSERT INTO images(id,path,sha,metadata,pose,state) VALUES(2,?,?,'{}',?,'done')",
            (names[1], sha2, pose2),
        )
        db.execute("INSERT INTO matches(image,status,candidates) VALUES(1,'ambiguous','[]')")
        db.execute("INSERT INTO matches(image,status,candidates) VALUES(2,'unmatched','[]')")
        db.execute("INSERT INTO results(sha,observation) VALUES(?,?)", (sha1, json.dumps(dict(views=views))))
        db.execute("INSERT INTO results(sha,observation) VALUES(?,?)", (sha2, json.dumps(dict(views=views))))
        db.execute("INSERT INTO locations VALUES(1,30.5,30.5,39.781,39.781)")
        db.execute("INSERT INTO locations VALUES(2,30.5,30.5,39.785,39.785)")

    cells = _write_street_cells(tmp_path / "streets")
    ctx = street_context.lookup(cells, {1: pose1, 2: pose2})
    key1 = street_notes.version(1, sha1, pose1, cfg["hash"], ctx[(1, pose1)])
    key2 = street_notes.version(2, sha2, pose2, cfg["hash"], ctx[(2, pose2)])

    note1 = street_notes.StreetNote(
        image=1, yaw=0, version=key1, revision=0, decision="visible", way="1", side="N",
    )
    street_notes.save(home, note1, key1, ctx[(1, pose1)])
    note1_reset_seed = street_notes.StreetNote(
        image=1, yaw=60, version=key1, revision=0, decision="visible", way="2", side=None,
    )
    saved = street_notes.save(home, note1_reset_seed, key1, ctx[(1, pose1)])
    rev = saved["notes"][60]["revision"]
    street_notes.save(
        home,
        street_notes.StreetNote(image=1, yaw=60, version=key1, revision=rev, decision="reset", way=None, side=None),
        key1,
        ctx[(1, pose1)],
    )
    street_notes.save(
        home,
        street_notes.StreetNote(image=1, yaw=120, version=key1, revision=0, decision="uncertain", way=None, side=None),
        key1,
        ctx[(1, pose1)],
    )
    street_notes.save(
        home,
        street_notes.StreetNote(image=2, yaw=0, version=key2, revision=0, decision="not_visible", way="3", side=None),
        key2,
        ctx[(2, pose2)],
    )
    return root, trial_dir, cells


def test_schema_validation_rejects_unsafe_or_mixed_records(tmp_path):
    # Valid baseline serializes cleanly with alias "schema"
    valid = rs.ReferenceSet(
        data_origin="synthetic_fixture",
        region="synthetic_hard",
        cases=[rs.ReferenceCase.model_validate(_case())],
    )
    dumped = valid.model_dump(mode="json", by_alias=True)
    assert dumped["schema"] == "reference-set-v1"
    assert rs.ReferenceSet.model_validate(dumped).schema_version == "reference-set-v1"

    # Reject mixing synthetic_fixture and human_verified
    with pytest.raises(ValidationError):
        rs.ReferenceSet.model_validate({
            "schema": "reference-set-v1",
            "data_origin": "synthetic_fixture",
            "region": "synthetic_hard",
            "cases": [
                _case(case_id="c1", data_origin="synthetic_fixture"),
                _case(case_id="c2", data_origin="human_verified"),
            ],
        })

    # Reject human_verified without verified_at, naive verified_at, or private_local_only=False
    with pytest.raises(ValidationError):
        rs.ReferenceCase.model_validate(_case(data_origin="human_verified", verified_at=None))
    with pytest.raises(ValidationError):
        rs.ReferenceCase.model_validate(_case(verified_at="2026-12-24T12:00:00"))
    with pytest.raises(ValidationError):
        rs.ReferenceSet.model_validate({
            "schema": "reference-set-v1",
            "data_origin": "human_verified",
            "region": "synthetic_hard",
            "private_local_only": False,
            "cases": [_case(data_origin="human_verified")],
        })
    with pytest.raises(ValidationError):
        rs.ReferenceSet.model_validate({
            "schema": "reference-set-v1",
            "data_origin": "synthetic_fixture",
            "region": "synthetic_hard",
            "chronological_track_inferred": True,
            "cases": [_case()],
        })

    # Reject duplicate case_id and extra fields
    with pytest.raises(ValidationError):
        rs.ReferenceSet.model_validate({
            "schema": "reference-set-v1",
            "data_origin": "synthetic_fixture",
            "region": "synthetic_hard",
            "cases": [_case(case_id="dup"), _case(case_id="dup")],
        })
    with pytest.raises(ValidationError):
        rs.ReferenceCase.model_validate(_case(unexpected_field=True))

    # Reject expected_action='match' violations
    for bad in (
        {"pose": {**_xy(50, 100), "accuracy_m": 2.0, "heading": None}},
        {"panorama": True, "yaw": 0},
        {"pose": {**_xy(50, 100), "accuracy_m": None, "heading": 90.0}},
        {"pose": {**_xy(50, 100), "accuracy_m": 10.5, "heading": 90.0}},
        {"pose": {"lon": None, "lat": None, "accuracy_m": 2.0, "heading": 90.0}},
        {"category": "parallel_streets"},
        {"category": "intersection"},
        {"category": "opposite_sidewalk"},
        {"expected_flags": ["competing_edges"]},
        {"expected_segment": None},
    ):
        with pytest.raises(ValidationError):
            rs.ReferenceCase.model_validate(_case(**bad))

    # Reject expected_action='abstain' with expected_segment
    with pytest.raises(ValidationError):
        rs.ReferenceCase.model_validate(_case(expected_action="abstain", expected_segment="OSM_W_3_0"))

    # Reject invalid expected_side, yaw, expected_flags, and provenance
    for bad in (
        {"expected_side": "N", "expected_way": None, "expected_sidewalk": "visible"},
        {"expected_side": "N", "expected_way": "123", "expected_sidewalk": "not_visible"},
        {"panorama": False, "yaw": 60},
        {"expected_action": "abstain", "expected_segment": None, "expected_flags": ["bogus_flag"]},
        {"expected_action": "abstain", "expected_segment": None, "expected_flags": ["junction", "junction"]},
        {"provenance": "unknown"},
        {"provenance": "   "},
        {"provenance": "N/A"},
    ):
        with pytest.raises(ValidationError):
            rs.ReferenceCase.model_validate(_case(**bad))

    # Loader rejects symlink and oversized files
    target = tmp_path / "valid.json"
    target.write_text(valid.model_dump_json(by_alias=True), encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(ValueError):
        rs.load_reference_set(link)
    big = tmp_path / "big.json"
    big.write_bytes(b" " * (rs.MAX_FILE_BYTES + 1))
    with pytest.raises(ValueError):
        rs.load_reference_set(big)


def test_hard_geometry_categories_abstain_without_false_auto(hard_region):
    cases = [
        _case(
            case_id="p1",
            category="parallel_streets",
            pose={**_xy(50, 9), "accuracy_m": 9.0, "heading": 90.0},
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["competing_edges"],
        ),
        _case(
            case_id="p2",
            category="parallel_streets",
            pose={**_xy(50, 0), "accuracy_m": 2.0, "heading": None},
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["missing_heading"],
        ),
        _case(
            case_id="i1",
            category="intersection",
            pose={**_xy(25, 200), "accuracy_m": 2.0, "heading": 90.0},
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["junction"],
        ),
        _case(
            case_id="i2",
            category="intersection",
            pose={**_xy(40, 400), "accuracy_m": 2.0, "heading": 90.0},
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["junction"],
        ),
        _case(
            case_id="o1",
            category="opposite_sidewalk",
            pose={**_xy(50, 320), "accuracy_m": 2.0, "heading": 90.0, "side": "right"},
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["side_conflict", "centerline"],
        ),
        _case(
            case_id="o2",
            category="opposite_sidewalk",
            pose={**_xy(50, 506), "accuracy_m": 2.0, "heading": 90.0},
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["competing_edges", "too_far"],
        ),
        _case(
            case_id="o3",
            category="opposite_sidewalk",
            pose={**_xy(50, 500), "accuracy_m": 2.0, "heading": None},
            panorama=True,
            yaw=120,
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["panorama", "missing_heading"],
        ),
        _case(
            case_id="s1",
            category="single_street",
            pose={**_xy(50, 100), "accuracy_m": 2.0, "heading": 90.0},
            expected_action="match",
            expected_segment="OSM_W_3_0",
        ),
        _case(
            case_id="s2",
            category="single_street",
            pose={**_xy(50, 100), "accuracy_m": 2.0, "heading": 90.0},
            panorama=True,
            yaw=0,
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["panorama"],
        ),
    ]
    ref_set = rs.ReferenceSet(
        data_origin="synthetic_fixture",
        region="synthetic_hard",
        cases=[rs.ReferenceCase.model_validate(item) for item in cases],
    )
    report = rs.evaluate(ref_set)
    m = report["metrics"]
    assert report["schema"] == "reference-eval-v1"
    assert report["synthetic_only"] is True
    assert report["chronological_track_inferred"] is False
    assert report["auto_assigned_under_ambiguity"] is False
    assert report["routing_evidence"] is False
    assert report["ground_truth_for_city"] is False
    assert m["total_cases"] == 9
    assert m["expected_abstain"] == 8 and m["correct_abstentions"] == 8
    assert m["expected_match"] == 1 and m["correct_matches"] == 1
    assert m["false_auto_assignments"] == 0 and m["wrong_segment_matches"] == 0
    assert m["false_associations"] == 0
    assert m["correct_abstention_rate"] == 1.0
    assert m["match_precision"] == 1.0
    assert m["panorama_cases"] == 2 and m["panorama_auto_assigned"] == 0
    assert m["heading_missing_cases"] == 2 and m["heading_missing_auto_assigned"] == 0
    assert m["flag_checks_passed"] == m["flag_checks_total"] == 8
    assert report["by_category"]["parallel_streets"]["cases"] == 2
    assert report["by_category"]["intersection"]["cases"] == 2
    assert report["by_category"]["opposite_sidewalk"]["cases"] == 3
    assert report["by_category"]["single_street"]["cases"] == 2
    assert report["by_category"]["single_street"]["correct_matches"] == 1


def test_chronological_order_and_timestamps_never_infer_heading(hard_region):
    seq = [
        _case(
            case_id=f"seq_{i}",
            category="single_street",
            pose={
                **_xy(25 + i * 10, 100),
                "accuracy_m": 2.0,
                "heading": None,
                "captured": f"2026-12-24T10:0{i}:00+03:00",
            },
            expected_action="abstain",
            expected_segment=None,
            expected_flags=["missing_heading"],
        )
        for i in range(6)
    ]
    shuffled = list(seq)
    random.Random(7).shuffle(shuffled)
    no_times = [dict(item, pose={k: v for k, v in item["pose"].items() if k != "captured"}) for item in seq]

    reports = [
        rs.evaluate(rs.ReferenceSet(data_origin="synthetic_fixture", region="synthetic_hard", cases=group))
        for group in (seq, list(reversed(seq)), shuffled, no_times)
    ]
    for report in reports:
        assert report == reports[0]
    m = reports[0]["metrics"]
    assert m["heading_missing_cases"] == 6
    assert m["heading_missing_auto_assigned"] == 0
    assert m["correct_abstentions"] == 6
    assert m["reason_flag_histogram"] == {"missing_heading": 6}


def test_false_association_detection_and_cli_exit_code(hard_region, tmp_path, capsys):
    # Wrong expected segment triggers wrong_segment_matches == 1 and CLI exit code 2
    wrong_ref = rs.ReferenceSet(
        data_origin="synthetic_fixture",
        region="synthetic_hard",
        cases=[rs.ReferenceCase.model_validate(_case(expected_segment="OSM_W_WRONG_0"))],
    )
    report = rs.evaluate(wrong_ref)
    assert report["metrics"]["wrong_segment_matches"] == 1
    assert report["metrics"]["false_associations"] == 1
    assert report["metrics"]["match_precision"] == 0.0

    wrong_file = tmp_path / "wrong.json"
    wrong_file.write_text(wrong_ref.model_dump_json(by_alias=True), encoding="utf-8")
    exit_code = reference_eval.main(["evaluate", "--file", str(wrong_file), "--fail-on-false-auto"])
    assert exit_code == 2
    assert "yanlış kesim 1" in capsys.readouterr().out

    # Faulty stub region returning candidate on abstain case triggers false_auto_assignments
    class FaultyRegion:
        bounds = [30.0, 39.0, 31.0, 40.0]

        def associate(self, pose):
            return "candidate", "OSM_W_1_0", [{"segment_id": "OSM_W_1_0", "distance_m": 0.5, "angle_deg": 0,
                                               "junction": False, "centerline": False, "side_conflict": False}]

    abstain_ref = rs.ReferenceSet(
        data_origin="synthetic_fixture",
        region="synthetic_hard",
        cases=[rs.ReferenceCase.model_validate(_case(
            category="parallel_streets",
            expected_action="abstain",
            expected_segment=None,
            pose={**_xy(50, 9), "accuracy_m": 9.0, "heading": 90.0},
        ))],
    )
    bad = rs.evaluate(abstain_ref, regions={False: FaultyRegion()})
    assert bad["metrics"]["false_auto_assignments"] == 1
    assert bad["metrics"]["false_auto_assignment_rate"] == 1.0
    assert bad["auto_assigned_under_ambiguity"] is True


def test_street_context_comparison_and_tie_handling(hard_region, tmp_path):
    cells = _write_street_cells(tmp_path / "cells")
    cases = [
        _case(case_id="single", category="single_street", expected_action="abstain", expected_segment=None,
              pose={"lat": 39.7850, "lon": 30.5000}, expected_way="3"),
        _case(case_id="near_same", category="parallel_streets", expected_action="abstain", expected_segment=None,
              pose={"lat": 39.7810, "lon": 30.5000}, expected_way="1"),
        _case(case_id="near_diff", category="parallel_streets", expected_action="abstain", expected_segment=None,
              pose={"lat": 39.7810, "lon": 30.5001}, expected_way="2"),
        _case(case_id="tied", category="opposite_sidewalk", expected_action="abstain", expected_segment=None,
              pose={"lat": 39.7831, "lon": 30.5000}, expected_way="4"),
        _case(case_id="missing_cell", category="parallel_streets", expected_action="abstain", expected_segment=None,
              pose={"lat": 39.9000, "lon": 30.9000}, expected_way="99"),
    ]
    ref_set = rs.ReferenceSet(data_origin="synthetic_fixture", region="synthetic_hard", cases=cases)
    report = rs.evaluate(ref_set, streets_dir=cells)
    sc = report["street_context"]
    assert sc["enabled"] is True
    assert sc["assigned"] is False and sc["routing_evidence"] is False
    assert sc["source_sha256"] == "b" * 64
    assert sc["cases_checked"] == 5
    assert sc["single_candidate"] == 1
    assert sc["multiple_candidates"] == 3
    assert sc["no_candidate"] == 0
    assert sc["incomplete"] == 1
    assert sc["with_expected_way"] == 5
    assert sc["expected_way_in_candidates"] == 4
    assert sc["nearest_unambiguous_same"] == 1
    assert sc["nearest_unambiguous_different"] == 1
    assert sc["nearest_tied"] == 1


def test_privacy_allowlist_strips_canaries_from_report_and_stdout(hard_region, tmp_path, capsys):
    canary_id = "CANARY_CASE_987"
    canary_note = "CANARY_SECRET_NOTE"
    canary_set_note = "CANARY_SET_NOTE"
    canary_dir = tmp_path / "CANARY_DIR_PATH"
    canary_dir.mkdir()
    pose = _xy(50, 100)
    ref_set = rs.ReferenceSet(
        data_origin="synthetic_fixture",
        region="synthetic_hard",
        notes=canary_set_note,
        cases=[rs.ReferenceCase.model_validate(_case(
            case_id=canary_id,
            pose={**pose, "accuracy_m": 2.0, "heading": 90.0},
            expected_way="99887766",
            expected_side="NE",
            reviewer_note=canary_note,
        ))],
    )
    ref_file = canary_dir / "CANARY_REF_FILE.json"
    out_file = canary_dir / "CANARY_OUT_FILE.json"
    ref_file.write_text(ref_set.model_dump_json(by_alias=True), encoding="utf-8")

    code = reference_eval.main(["evaluate", "--file", str(ref_file), "--output", str(out_file)])
    assert code == 0
    stdout = capsys.readouterr().out
    report_text = out_file.read_text(encoding="utf-8")
    for leak in (
        canary_id,
        canary_note,
        canary_set_note,
        "CANARY_DIR_PATH",
        "CANARY_REF_FILE",
        "CANARY_OUT_FILE",
        "OSM_W_3_0",
        "99887766",
        f"{pose['lat']:.4f}",
        f"{pose['lon']:.4f}",
        "2026-12-24",
    ):
        assert leak not in report_text
        assert leak not in stdout


def test_export_notes_draft_guards_and_cli_roundtrip_eskisehir(tmp_path, monkeypatch):
    root, trial_dir, cells = _build_saved_trial(tmp_path)
    # Remove original source folder to confirm offline draft export
    root.rmdir()

    # Demo mode blocked
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with pytest.raises(PermissionError):
        rs.export_trial_draft(trial_dir, cells, tmp_path / "demo_out.json")
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "0")

    # Output inside .git folder, source_root, trial_folder, or symlink blocked
    git_dir = tmp_path / "repo"
    (git_dir / ".git").mkdir(parents=True)
    with pytest.raises(ValueError):
        rs.export_trial_draft(trial_dir, cells, git_dir / "draft.json")
    with pytest.raises(ValueError):
        rs.export_trial_draft(trial_dir, cells, root / "draft.json")
    with pytest.raises(ValueError):
        rs.export_trial_draft(trial_dir, cells, trial_dir / "draft.json")
    real_target = tmp_path / "real.json"
    real_target.touch()
    link = tmp_path / "symlink.json"
    link.symlink_to(real_target)
    with pytest.raises(ValueError):
        rs.export_trial_draft(trial_dir, cells, link)

    # Empty trial notes rejected
    empty_tmp = tmp_path / "empty"
    empty_tmp.mkdir()
    _, empty_trial, empty_cells = _build_saved_trial(empty_tmp)
    (empty_trial / "results" / "assessments" / "street-notes-v1.sqlite").unlink()
    with pytest.raises(ValueError):
        rs.export_trial_draft(empty_trial, empty_cells, tmp_path / "empty_draft.json")

    # Successful CLI export-notes -> validate -> evaluate on committed osm_city_eskisehir
    draft_path = tmp_path / "private_draft.json"
    report_path = tmp_path / "eval_report.json"
    env = dict(os.environ, ROBOTREADY_PUBLIC_DEMO="0")

    backend_dir = str(Path(__file__).resolve().parents[1])

    res_exp = subprocess.run(
        [sys.executable, "-m", "robotready.reference_eval", "export-notes",
         "--trial", str(trial_dir), "--streets-dir", str(cells), "--output", str(draft_path)],
        capture_output=True, text=True, check=False, env=env, cwd=backend_dir,
    )
    assert res_exp.returncode == 0, res_exp.stderr
    assert "Aktarılan aktif açı: 3" in res_exp.stdout
    if os.name == "posix":
        assert stat.S_IMODE(draft_path.stat().st_mode) == 0o600

    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    assert draft["schema"] == "reference-set-v1"
    assert draft["data_origin"] == "human_verified"
    assert draft["private_local_only"] is True
    assert draft["chronological_track_inferred"] is False
    assert len(draft["cases"]) == 3
    for case in draft["cases"]:
        assert case["panorama"] is True
        assert case["pose"]["heading"] is None
        assert case["expected_action"] == "abstain"
        assert case["expected_segment"] is None
        assert case["expected_flags"] == []

    res_val = subprocess.run(
        [sys.executable, "-m", "robotready.reference_eval", "validate", "--file", str(draft_path)],
        capture_output=True, text=True, check=False, env=env, cwd=backend_dir,
    )
    assert res_val.returncode == 0, res_val.stderr
    assert "Kayıt: 3" in res_val.stdout
    assert "39.781" not in res_val.stdout

    res_eval = subprocess.run(
        [sys.executable, "-m", "robotready.reference_eval", "evaluate",
         "--file", str(draft_path), "--region", "osm_city_eskisehir",
         "--streets-dir", str(cells), "--output", str(report_path), "--fail-on-false-auto"],
        capture_output=True, text=True, check=False, env=env, cwd=backend_dir,
    )
    assert res_eval.returncode == 0, res_eval.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["schema"] == "reference-eval-v1"
    assert report["data_origin"] == "human_verified"
    assert report["synthetic_only"] is False
    assert report["metrics"]["false_auto_assignments"] == 0
    assert report["metrics"]["panorama_auto_assigned"] == 0
    assert report["metrics"]["heading_missing_auto_assigned"] == 0
    assert report["street_context"]["enabled"] is True
    assert report["street_context"]["single_candidate"] == 1
    assert report["street_context"]["multiple_candidates"] == 2
    assert "trial-1-yaw-0" not in report_path.read_text(encoding="utf-8")

    # Revoked previews right rejected
    meta_rights = trial_dir / "metadata" / "rights.json"
    revoked = Rights.model_validate_json(meta_rights.read_bytes()).model_copy(update={"previews": False})
    meta_rights.write_text(revoked.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError):
        rs.export_trial_draft(trial_dir, cells, tmp_path / "revoked_draft.json")
