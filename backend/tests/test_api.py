"""API integration tests for FastAPI endpoints (Milestone M2)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from robotready.api.app import app

client = TestClient(app)


def test_health_and_profiles_endpoints() -> None:
    health = client.get("/health")
    assert health.status_code == 200
    data = health.json()
    assert data["status"] == "ok"
    assert "synthetic_urban_grid_v0_1" in data["datasets_available"]
    assert "narrow_robot_v1" in data["profiles_available"]
    assert "wider_robot_v1" in data["profiles_available"]

    profiles = client.get("/v1/profiles")
    assert profiles.status_code == 200
    ids = {p["id"] for p in profiles.json()["profiles"]}
    assert ids == {"narrow_robot_v1", "wider_robot_v1"}


def test_dataset_and_segments_endpoints_distinguish_synthetic_and_imported() -> None:
    datasets_resp = client.get("/v1/datasets")
    assert datasets_resp.status_code == 200
    summaries = {d["dataset_id"]: d for d in datasets_resp.json()["datasets"]}
    assert summaries["synthetic_urban_grid_v0_1"]["is_synthetic"] is True
    assert summaries["osm_sultanahmet_pedestrian_v1"]["is_synthetic"] is False
    assert summaries["osm_sultanahmet_pedestrian_v1"]["license_id"] == "ODbL-1.0"

    syn_ds = client.get("/v1/dataset", params={"dataset_id": "synthetic_urban_grid_v0_1"})
    assert syn_ds.status_code == 200
    assert syn_ds.json()["is_synthetic"] is True
    assert len(syn_ds.json()["segments"]) == 11

    segs_resp = client.get(
        "/v1/segments",
        params={"dataset_id": "synthetic_urban_grid_v0_1", "profile_id": "wider_robot_v1"},
    )
    assert segs_resp.status_code == 200
    segs_data = segs_resp.json()
    assert segs_data["is_synthetic"] is True
    by_id = {item["segment"]["id"]: item for item in segs_data["segments"]}
    assert by_id["S05"]["assessment"]["status"] == "blocked"
    assert by_id["S07"]["assessment"]["status"] == "compatible"

    missing_ds = client.get("/v1/dataset", params={"dataset_id": "does_not_exist"})
    assert missing_ds.status_code == 404


def test_segment_assessment_endpoint_returns_evidence_and_unknowns() -> None:
    resp = client.get(
        "/v1/segments/S10/assessment",
        params={"profile_id": "narrow_robot_v1", "dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["assessment"]["status"] == "unknown"
    assert payload["assessment"]["score_0_100"] is None
    assert payload["assessment"]["uncertainty_exposed"] is True
    assert len(payload["evidence"]) >= 1

    not_found = client.get(
        "/v1/segments/S999/assessment",
        params={"profile_id": "narrow_robot_v1"},
    )
    assert not_found.status_code == 404


def test_routes_endpoint_found_reroute_no_path_and_validation() -> None:
    narrow_route = client.post(
        "/v1/routes",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "narrow_robot_v1",
        },
    )
    assert narrow_route.status_code == 200
    assert narrow_route.json()["status"] == "found"
    assert narrow_route.json()["segment_ids"] == ["S01", "S02", "S05"]

    wider_route = client.post(
        "/v1/routes",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "wider_robot_v1",
        },
    )
    assert wider_route.status_code == 200
    assert wider_route.json()["status"] == "found"
    assert wider_route.json()["segment_ids"] == ["S01", "S02", "S07", "S08"]

    no_path = client.post(
        "/v1/routes",
        json={
            "start_node": "N_HUB",
            "end_node": "N_ISOLATED_1",
            "profile_id": "narrow_robot_v1",
        },
    )
    assert no_path.status_code == 200
    assert no_path.json()["status"] == "no_path"
    assert no_path.json()["segment_ids"] == []

    invalid_node = client.post(
        "/v1/routes",
        json={
            "start_node": "UNKNOWN_NODE",
            "end_node": "N_DEST_A",
            "profile_id": "narrow_robot_v1",
        },
    )
    assert invalid_node.status_code == 200
    assert invalid_node.json()["status"] == "invalid_input"

    missing_profile = client.post(
        "/v1/routes",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "nonexistent",
        },
    )
    assert missing_profile.status_code == 404
