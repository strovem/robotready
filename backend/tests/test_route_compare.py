"""Offline tests for multi-profile observation replay, route comparison, API, and city_verify CLI."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from robotready.api.app import create_app
from robotready.core.compare import compare_profiles_on_route
from robotready.core.energy import EnergyScenario
from robotready.core.intelligence import Observation, Review, VisualContext
from robotready.core.profiles import get_default_profiles, get_profile_by_id
from robotready.models import (
    AssessmentStatus,
    Evidence,
    EvidenceStatus,
    Measurement,
    MeasurementMethod,
    MeasurementUnit,
    RouteMode,
    RouteStatus,
    SourceType,
)
from robotready.providers.geo import atlas
from robotready.providers.geo.synthetic import load_synthetic_dataset

BACKEND_DIR = str(Path(__file__).resolve().parents[1])
NOW = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)


def test_shared_observation_replay_diverges_across_profiles_without_mutation():
    base_ds = load_synthetic_dataset()
    # Strip width_m on S06 in a copy so baseline S06 is unknown, then replay one 0.95 m observation.
    segs = [
        seg.model_copy(update={"width_m": None}) if seg.id == "S06" else seg
        for seg in base_ds.segments
    ]
    ds = base_ds.model_copy(update={"segments": segs})
    narrow, wider = get_default_profiles()

    ev = Evidence(
        id="EV_REPLAY_S06_W",
        source_type=SourceType.SYNTHETIC,
        source_reference="synthetic:test_route_compare",
        license_id="CC0-1.0-SYNTHETIC",
        observed_at=NOW,
        ingested_at=NOW,
        method="synthetic_replay_fixture",
        status=EvidenceStatus.OBSERVED,
    )
    obs = Review(observations=[
        Observation(
            feature="width_m",
            evidence=ev,
            measurement=Measurement(
                value=0.95,
                unit=MeasurementUnit.METERS,
                evidence_ids=[ev.id],
                method=MeasurementMethod.SYNTHETIC_SPECIFICATION,
                status=EvidenceStatus.OBSERVED,
            ),
        )
    ])

    report = compare_profiles_on_route(
        ds,
        "N_HUB",
        "N_BYPASS_1",
        [narrow, wider],
        observations_by_segment={"S06": obs},
        mode=RouteMode.STRICT,
        wh_per_km=40.0,
    )
    assert report.schema_version == "route-compare-v1"
    assert report.routing_verified is False
    assert report.hypothetical_profiles_included is True
    assert report.observations_replayed_count == 1
    assert report.comparison.changed_observation_segments == ["S06"]
    assert report.comparison.same_top_route_for_all is False
    assert report.comparison.profiles_with_route == ["narrow_robot_v1"]
    assert report.comparison.profiles_without_route == ["wider_robot_v1"]

    by_id = {row.profile_id: row for row in report.profiles}
    n_row, w_row = by_id["narrow_robot_v1"], by_id["wider_robot_v1"]
    assert n_row.observation_effects[0].baseline_status == AssessmentStatus.UNKNOWN
    assert n_row.observation_effects[0].replayed_status == AssessmentStatus.COMPATIBLE
    assert n_row.status == RouteStatus.FOUND
    assert n_row.top_length_m == 399.0
    assert n_row.top_estimated_wh == pytest.approx(15.96)
    assert n_row.top_bottleneck_ids

    assert w_row.observation_effects[0].baseline_status == AssessmentStatus.UNKNOWN
    assert w_row.observation_effects[0].replayed_status == AssessmentStatus.BLOCKED
    assert w_row.status == RouteStatus.NO_PATH
    assert w_row.gap_diagnosis == "blocked"

    # Baseline dataset remains completely untouched.
    s06_after = next(seg for seg in ds.segments if seg.id == "S06")
    assert s06_after.width_m is None


def test_vision_caution_replay_exposes_unknowns_and_gap_diagnosis():
    ds = atlas.load_city("osm_city_eskisehir")
    seg_id = ds.segments[0].id
    ev = Evidence(
        id="EV_VISION_CAUTION_1",
        source_type=SourceType.USER_IMAGE,
        source_reference="local:fixture",
        license_id="CC0-1.0",
        observed_at=NOW,
        ingested_at=NOW,
        method="qualitative_vision_cue",
        status=EvidenceStatus.ESTIMATED,
    )
    rev = Review(vision=[VisualContext(
        evidence=ev,
        model_id="yolos-fixture",
        model_revision="rev-1",
        obstacle_cues=["parked car"],
        surface_cues=["step"],
    )])
    narrow, wider = get_default_profiles()
    start_node, end_node = ds.segments[0].from_node, ds.segments[0].to_node

    strict_rep = compare_profiles_on_route(
        ds, start_node, end_node, [narrow, wider],
        observations_by_segment={seg_id: rev}, mode=RouteMode.STRICT, wh_per_km=40.0,
    )
    for row in strict_rep.profiles:
        assert row.status == RouteStatus.NO_PATH
        assert row.observation_effects[0].replayed_status in (AssessmentStatus.UNKNOWN, AssessmentStatus.BLOCKED)
        assert row.observation_effects[0].vision_cautions_count == 2
        assert row.gap_diagnosis in ("missing_evidence", "blocked", "disconnected")

    exp_rep = compare_profiles_on_route(
        ds, start_node, end_node, [narrow, wider],
        observations_by_segment={seg_id: rev}, mode=RouteMode.EXPLORATION_UNVERIFIED, wh_per_km=40.0,
    )
    if all(row.status == RouteStatus.FOUND for row in exp_rep.profiles):
        assert exp_rep.comparison.any_unknown_segments_in_routes is True
        for row in exp_rep.profiles:
            assert row.top_unknown_count >= 1
            assert row.top_unverified_m is not None and row.top_unverified_m > 0
            assert row.top_length_m is not None and row.top_length_m > 0
            assert row.top_estimated_wh is not None and row.top_estimated_wh > 0


def test_per_profile_energy_and_validation_errors():
    ds = load_synthetic_dataset()
    narrow = get_profile_by_id("narrow_robot_v1").model_copy(update={"battery_wh": 20.0})
    wider = get_profile_by_id("wider_robot_v1").model_copy(update={"battery_wh": 20.0})
    scenario = EnergyScenario(start_pct=80.0, reserve_pct=20.0, high_wh_per_km=50.0)

    report = compare_profiles_on_route(
        ds,
        "N_HUB",
        "N_DEST_A",
        [narrow, wider],
        mode=RouteMode.STRICT,
        wh_per_km_by_profile={"narrow_robot_v1": 10.0, "wider_robot_v1": 35.0},
        energy_scenario=scenario,
    )
    by_id = {row.profile_id: row for row in report.profiles}
    assert by_id["narrow_robot_v1"].top_length_m == 454.0
    assert by_id["wider_robot_v1"].top_length_m == 532.0
    assert report.comparison.length_span_m == 78.0
    assert by_id["narrow_robot_v1"].top_estimated_wh == pytest.approx(4.54)
    assert by_id["wider_robot_v1"].top_estimated_wh == pytest.approx(18.62)
    assert report.comparison.energy_span_wh == pytest.approx(14.08)
    assert by_id["narrow_robot_v1"].top_energy.status == "sensitive"
    assert by_id["wider_robot_v1"].top_energy.status == "exceeds"

    with pytest.raises(ValueError, match="between 2"):
        compare_profiles_on_route(ds, "N_HUB", "N_DEST_A", [narrow])
    with pytest.raises(ValueError, match="Duplicate"):
        compare_profiles_on_route(ds, "N_HUB", "N_DEST_A", [narrow, narrow])
    with pytest.raises(ValueError, match="Unknown segment"):
        compare_profiles_on_route(ds, "N_HUB", "N_DEST_A", [narrow, wider], observations_by_segment={"NOPE": Review()})
    with pytest.raises(ValueError, match="Unknown profile"):
        compare_profiles_on_route(ds, "N_HUB", "N_DEST_A", [narrow, wider], wh_per_km_by_profile={"ghost": 10.0})
    with pytest.raises(ValueError, match="Wh/km"):
        compare_profiles_on_route(ds, "N_HUB", "N_DEST_A", [narrow, wider], energy_scenario=scenario)


def test_api_routes_compare_local_and_public_demo(monkeypatch):
    payload = {
        "dataset_id": "synthetic_urban_grid_v0_1",
        "profile_ids": ["narrow_robot_v1", "wider_robot_v1"],
        "start_node": "N_HUB",
        "end_node": "N_DEST_A",
        "mode": "strict",
        "wh_per_km": 20.0,
    }
    with TestClient(create_app()) as client:
        res = client.post("/v1/routes/compare", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["schema"] == "route-compare-v1"
        assert body["routing_verified"] is False
        assert body["comparison"]["length_span_m"] == 78.0
        assert body["comparison"]["energy_span_wh"] == pytest.approx(1.56)

        assert client.post("/v1/routes/compare", json=dict(payload, profile_ids=["narrow_robot_v1", "narrow_robot_v1"])).status_code == 422
        assert client.post("/v1/routes/compare", json=dict(payload, profile_ids=["narrow_robot_v1", "missing"])).status_code == 404
        assert client.post("/v1/routes/compare", json=dict(payload, dataset_id="missing_ds")).status_code == 404

        esk = client.post("/v1/routes/compare", json={
            "dataset_id": "osm_city_eskisehir",
            "profile_ids": ["narrow_robot_v1", "wider_robot_v1"],
            "start_node": "OSM_N_6602157166",
            "end_node": "OSM_N_8745779184",
            "mode": "exploration_unverified",
            "wh_per_km": 40.0,
        })
        assert esk.status_code == 200
        esk_body = esk.json()
        assert esk_body["comparison"]["any_unknown_segments_in_routes"] is True

    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with TestClient(create_app()) as demo_client:
        assert demo_client.post("/v1/routes/compare", json=payload).status_code == 200
        assert demo_client.post("/v1/routes/compare", json=dict(payload, max_candidates=6)).status_code == 422


def test_city_verify_eskisehir_packs_and_sultanahmet_istanbul(tmp_path):
    esk_out = tmp_path / "esk_verify.json"
    res_esk = subprocess.run(
        [sys.executable, "-m", "robotready.city_verify", "--all-packs", "--strict", "--output", str(esk_out)],
        cwd=BACKEND_DIR, capture_output=True, text=True, check=False,
    )
    assert res_esk.returncode == 0, res_esk.stderr + res_esk.stdout
    esk_data = json.loads(esk_out.read_text(encoding="utf-8"))
    assert esk_data["schema"] == "city-verification-v1"
    assert esk_data["all_passed"] is True
    assert len(esk_data["cities"]) == 3
    for city in esk_data["cities"]:
        assert city["stages"]["topology"]["passed"] is True
        assert city["stages"]["topology"]["display_lines_promoted"] == 0
        assert city["stages"]["association"]["false_auto_assignments"] == 0
        assert city["stages"]["route_comparison"]["strict_found_profiles"] == 0
        assert city["stages"]["route_comparison"]["passed"] is True

    ist_out = tmp_path / "ist_verify.json"
    res_ist = subprocess.run(
        [sys.executable, "-m", "robotready.city_verify",
         "--osm-file", "../data/osm/sultanahmet_micro_osm.json",
         "--dataset-id", "osm_istanbul_sultanahmet_micro",
         "--strict", "--output", str(ist_out)],
        cwd=BACKEND_DIR, capture_output=True, text=True, check=False,
    )
    assert res_ist.returncode == 0, res_ist.stderr + res_ist.stdout
    ist_data = json.loads(ist_out.read_text(encoding="utf-8"))
    assert ist_data["schema"] == "city-verification-v1"
    assert ist_data["all_passed"] is True
    assert ist_data["stages"]["topology"]["passed"] is True
    assert ist_data["stages"]["topology"]["display_lines_promoted"] == 0
    assert ist_data["stages"]["association"]["false_auto_assignments"] == 0
    assert ist_data["stages"]["route_comparison"]["strict_found_profiles"] == 0
    assert ist_data["stages"]["route_comparison"]["passed"] is True
    assert len(ist_data["stages"]["route_comparison"]["exploration_profiles"]) == 2
