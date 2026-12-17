"""API integration tests for Milestone M7 endpoints.

Tests HTTP endpoints wired in `robotready.api.app` for:
- Segment and corridor what-if remediation planning
- K-shortest Pareto alternative route enumeration
- Multi-profile readiness matrix
- WGS84 GeoJSON and Markdown audit report exporters
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from robotready.api.app import app, create_app
from robotready.providers.geo.geometry import validate_crs_is_wgs84
from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore

client = TestClient(app)


def test_segment_whatif_endpoint_compatible_blocked_unknown_and_errors() -> None:
    # Compatible segment S01 needs no remediation
    s01 = client.get(
        "/v1/segments/S01/whatif",
        params={"profile_id": "narrow_robot_v1", "dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert s01.status_code == 200
    s01_data = s01.json()
    assert s01_data["segment_id"] == "S01"
    assert s01_data["original_status"] == "compatible"
    assert s01_data["projected_status"] == "compatible"
    assert s01_data["actions"] == []
    assert s01_data["requires_field_measurement"] is False

    # Blocked segment S05 for wider_robot_v1 projects compatible with threshold-crossing flag
    s05 = client.get(
        "/v1/segments/S05/whatif",
        params={"profile_id": "wider_robot_v1", "dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert s05.status_code == 200
    s05_data = s05.json()
    assert s05_data["original_status"] == "blocked"
    assert s05_data["projected_status"] == "compatible"
    assert s05_data["requires_field_measurement"] is True
    action_types = {a["action_type"] for a in s05_data["actions"]}
    assert {
        "widen_clear_width",
        "regrade_slope",
        "curb_ramp_step",
        "upgrade_network_coverage",
    }.issubset(action_types)

    # Unknown segment S10 flags field measurement and preserves null score
    s10 = client.get(
        "/v1/segments/S10/whatif",
        params={"profile_id": "narrow_robot_v1", "dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert s10.status_code == 200
    s10_data = s10.json()
    assert s10_data["original_status"] == "unknown"
    assert s10_data["projected_status"] == "unknown"
    assert s10_data["original_score"] is None
    assert s10_data["projected_score"] is None
    assert s10_data["requires_field_measurement"] is True
    assert any(a["action_type"] == "field_measurement" for a in s10_data["actions"])

    # 404 cases
    assert (
        client.get(
            "/v1/segments/S999/whatif",
            params={"profile_id": "narrow_robot_v1"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/v1/segments/S01/whatif",
            params={"profile_id": "unknown_profile"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/v1/segments/S01/whatif",
            params={"dataset_id": "unknown_dataset"},
        ).status_code
        == 404
    )


def test_corridor_whatif_endpoint_unlocks_and_preserves_immutability() -> None:
    store = RobotReadySQLiteStore(":memory:")
    isolated_client = TestClient(create_app(store=store))

    resp = isolated_client.post(
        "/v1/routes/whatif",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "wider_robot_v1",
            "dataset_id": "synthetic_urban_grid_v0_1",
            "target_segment_ids": ["S05"],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["baseline_route"]["status"] == "found"
    assert body["baseline_route"]["segment_ids"] == ["S01", "S02", "S07", "S08"]
    assert body["remediated_route"]["status"] == "found"
    assert body["remediated_route"]["segment_ids"] == ["S01", "S02", "S05"]
    assert body["unlocked_segments"] == ["S05"]
    assert body["length_reduction_m"] == 78.0
    assert body["cost_reduction"] is not None and body["cost_reduction"] > 0.0
    assert "simulated" in body["disclaimer"].lower()

    # Original segment S05 in dataset must remain unmutated (still blocked)
    s05_after = isolated_client.get(
        "/v1/segments/S05/assessment",
        params={"profile_id": "wider_robot_v1"},
    )
    assert s05_after.status_code == 200
    assert s05_after.json()["assessment"]["status"] == "blocked"

    # Simulated what-if runs must not pollute route audit trail
    audits = isolated_client.get("/v1/audit/routes").json()["audits"]
    assert audits == []

    # Unlock a NO_PATH corridor (N_HUB -> N_BYPASS_1 via S06)
    bypass = isolated_client.post(
        "/v1/routes/whatif",
        json={
            "start_node": "N_HUB",
            "end_node": "N_BYPASS_1",
            "profile_id": "wider_robot_v1",
            "target_segment_ids": ["S06"],
        },
    )
    assert bypass.status_code == 200
    assert bypass.json()["baseline_route"]["status"] == "no_path"
    assert bypass.json()["remediated_route"]["status"] == "found"
    assert bypass.json()["remediated_route"]["segment_ids"] == ["S01", "S02", "S06"]

    # Unknown target_segment_ids -> 400; invalid extra field -> 422
    bad_target = isolated_client.post(
        "/v1/routes/whatif",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "wider_robot_v1",
            "target_segment_ids": ["NON_EXISTENT"],
        },
    )
    assert bad_target.status_code == 400

    extra_field = isolated_client.post(
        "/v1/routes/whatif",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "wider_robot_v1",
            "unexpected": True,
        },
    )
    assert extra_field.status_code == 422
    store.close()


def test_alternative_routes_endpoint_pareto_and_modes() -> None:
    resp = client.post(
        "/v1/routes/alternatives",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "narrow_robot_v1",
            "dataset_id": "synthetic_urban_grid_v0_1",
            "max_candidates": 5,
            "mode": "strict",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "found"
    assert data["is_synthetic"] is True
    assert len(data["candidates"]) == 4
    assert data["candidates"][0]["segment_ids"] == ["S01", "S02", "S05"]
    assert data["candidates"][1]["segment_ids"] == ["S01", "S02", "S07", "S08"]
    assert data["pareto_front_ranks"] == [1, 2]
    assert data["candidates"][0]["is_pareto_optimal"] is True
    assert data["candidates"][1]["is_pareto_optimal"] is True
    assert data["candidates"][2]["is_pareto_optimal"] is False

    # NO_PATH and INVALID_INPUT node handling
    no_path = client.post(
        "/v1/routes/alternatives",
        json={
            "start_node": "N_HUB",
            "end_node": "N_ISOLATED_1",
            "profile_id": "narrow_robot_v1",
        },
    )
    assert no_path.status_code == 200
    assert no_path.json()["status"] == "no_path"
    assert no_path.json()["candidates"] == []

    invalid_nodes = client.post(
        "/v1/routes/alternatives",
        json={
            "start_node": "MISSING",
            "end_node": "N_DEST_A",
            "profile_id": "narrow_robot_v1",
        },
    )
    assert invalid_nodes.status_code == 200
    assert invalid_nodes.json()["status"] == "invalid_input"

    # Exploration mode permits unknown segment S10 (N_EAST_1 -> N_BYPASS_1) with uncertainty flag
    strict_east = client.post(
        "/v1/routes/alternatives",
        json={
            "start_node": "N_EAST_1",
            "end_node": "N_BYPASS_1",
            "profile_id": "narrow_robot_v1",
            "mode": "strict",
        },
    )
    assert strict_east.status_code == 200
    strict_paths = [c["segment_ids"] for c in strict_east.json()["candidates"]]
    assert strict_paths == [["S04", "S06"], ["S03", "S01", "S02", "S06"]]
    assert ["S10"] not in strict_paths

    exp_resp = client.post(
        "/v1/routes/alternatives",
        json={
            "start_node": "N_EAST_1",
            "end_node": "N_BYPASS_1",
            "profile_id": "narrow_robot_v1",
            "mode": "exploration_unverified",
        },
    )
    assert exp_resp.status_code == 200
    exp_data = exp_resp.json()
    assert exp_data["status"] == "found"
    assert "EXPLORATION MODE" in exp_data["scope_disclaimer"]
    assert len(exp_data["candidates"]) == 3
    s10_cand = next(
        c for c in exp_data["candidates"] if c["segment_ids"] == ["S10"]
    )
    assert s10_cand["has_uncertainty"] is True
    assert s10_cand["mean_segment_score"] is None
    assert s10_cand["is_pareto_optimal"] is True

    # Out-of-range max_candidates rejected by Pydantic
    bad_k = client.post(
        "/v1/routes/alternatives",
        json={
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
            "profile_id": "narrow_robot_v1",
            "max_candidates": 0,
        },
    )
    assert bad_k.status_code == 422


def test_matrix_endpoint_synthetic_and_imported_osm() -> None:
    syn_resp = client.get(
        "/v1/matrix",
        params={"dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert syn_resp.status_code == 200
    syn = syn_resp.json()
    assert syn["dataset_id"] == "synthetic_urban_grid_v0_1"
    assert syn["is_synthetic"] is True
    assert syn["profile_ids"] == ["narrow_robot_v1", "wider_robot_v1"]
    assert len(syn["segment_matrix"]) == 11

    by_prof = {s["profile_id"]: s for s in syn["summaries"]}
    assert by_prof["narrow_robot_v1"]["compatible_count"] == 9
    assert by_prof["narrow_robot_v1"]["blocked_count"] == 1
    assert by_prof["narrow_robot_v1"]["unknown_count"] == 1
    assert by_prof["wider_robot_v1"]["compatible_count"] == 5
    assert by_prof["wider_robot_v1"]["blocked_count"] == 5
    assert by_prof["wider_robot_v1"]["unknown_count"] == 1

    # Imported OSM dataset preserves non-synthetic provenance & null mean_score
    osm_resp = client.get(
        "/v1/matrix",
        params={"dataset_id": "osm_sultanahmet_pedestrian_v1"},
    )
    assert osm_resp.status_code == 200
    osm = osm_resp.json()
    assert osm["is_synthetic"] is False
    assert osm["license_id"] == "ODbL-1.0"
    for summary in osm["summaries"]:
        assert summary["compatible_count"] == 0
        assert summary["mean_score_0_100"] is None

    assert client.get("/v1/matrix", params={"dataset_id": "missing"}).status_code == 404


def test_export_geojson_and_markdown_report_endpoints() -> None:
    # GeoJSON without route
    gj_base = client.get(
        "/v1/export/geojson",
        params={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "narrow_robot_v1",
        },
    )
    assert gj_base.status_code == 200
    fc_base = gj_base.json()
    validate_crs_is_wgs84(fc_base)
    assert fc_base["type"] == "FeatureCollection"
    assert fc_base["is_synthetic"] is True
    assert len(fc_base["features"]) == 11
    assert all(
        feat["properties"]["in_selected_route"] is False for feat in fc_base["features"]
    )
    s10_props = next(
        f["properties"] for f in fc_base["features"] if f["id"] == "S10"
    )
    assert s10_props["status"] == "unknown"
    assert s10_props["score_0_100"] is None

    # GeoJSON with start_node and end_node highlights route
    gj_route = client.get(
        "/v1/export/geojson",
        params={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "wider_robot_v1",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
        },
    )
    assert gj_route.status_code == 200
    fc_route = gj_route.json()
    in_route = {
        f["id"] for f in fc_route["features"] if f["properties"]["in_selected_route"]
    }
    assert in_route == {"S01", "S02", "S07", "S08"}

    # GeoJSON with valid NO_PATH O-D returns 200 with no highlighted segments
    gj_no_path = client.get(
        "/v1/export/geojson",
        params={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "narrow_robot_v1",
            "start_node": "N_HUB",
            "end_node": "N_ISOLATED_1",
        },
    )
    assert gj_no_path.status_code == 200
    assert all(
        f["properties"]["in_selected_route"] is False
        for f in gj_no_path.json()["features"]
    )

    # Partial O-D or invalid node returns 400
    assert (
        client.get(
            "/v1/export/geojson",
            params={"dataset_id": "synthetic_urban_grid_v0_1", "start_node": "N_HUB"},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/v1/export/geojson",
            params={
                "dataset_id": "synthetic_urban_grid_v0_1",
                "start_node": "UNKNOWN",
                "end_node": "N_DEST_A",
            },
        ).status_code
        == 400
    )

    # Markdown audit report endpoint (synthetic + imported OSM)
    rep_syn = client.get(
        "/v1/export/report",
        params={"dataset_id": "synthetic_urban_grid_v0_1"},
    )
    assert rep_syn.status_code == 200
    assert "text/markdown" in rep_syn.headers["content-type"]
    assert "# RobotReady Engineering Audit Report" in rep_syn.text
    assert "`synthetic_urban_grid_v0_1`" in rep_syn.text
    assert "SYNTHETIC TEST DATASET" in rep_syn.text
    assert "`compatible=9`" in rep_syn.text
    assert "`compatible=5`" in rep_syn.text
    assert "| `unknown` | null | 0.20 | false | true |" in rep_syn.text

    rep_route = client.get(
        "/v1/export/report",
        params={
            "dataset_id": "synthetic_urban_grid_v0_1",
            "profile_id": "narrow_robot_v1",
            "start_node": "N_HUB",
            "end_node": "N_DEST_A",
        },
    )
    assert rep_route.status_code == 200
    assert "## 4. Modelled Route Summary" in rep_route.text
    assert "`S01`, `S02`, `S05`" in rep_route.text

    rep_osm = client.get(
        "/v1/export/report",
        params={"dataset_id": "osm_sultanahmet_pedestrian_v1"},
    )
    assert rep_osm.status_code == 200
    assert "text/markdown" in rep_osm.headers["content-type"]
    assert "`ODbL-1.0`" in rep_osm.text
    assert "`false` (NON-SYNTHETIC)" in rep_osm.text
    assert "**Mean Soft Score (scored segments only):** `null`" in rep_osm.text

    assert (
        client.get("/v1/export/report", params={"dataset_id": "missing"}).status_code
        == 404
    )
    assert (
        client.get(
            "/v1/export/report",
            params={"dataset_id": "synthetic_urban_grid_v0_1", "start_node": "N_HUB"},
        ).status_code
        == 400
    )


def test_m7_endpoints_work_with_sqlite_persisted_geojson_dataset() -> None:
    store = RobotReadySQLiteStore(":memory:")
    isolated_client = TestClient(create_app(store=store))

    imp = isolated_client.post(
        "/v1/datasets/import-geojson",
        json={
            "dataset_id": "m7_persisted_corridor",
            "name": "M7 Persisted Corridor",
            "license_id": "CC0-1.0",
            "attribution": "M7 Test Survey",
            "geojson": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "id": "M7_S1",
                        "properties": {
                            "highway": "footway",
                            "pedestrian_allowed": True,
                            "hard_blocked_obstruction": False,
                            "surface": "asphalt",
                            "width_m": 0.65,
                            "slope_pct": 2.0,
                            "step_m": 0.01,
                            "surface_rating_0_100": 85,
                            "obstacle_rating_0_100": 90,
                            "crossing_rating_0_100": 85,
                            "network_rating_0_100": 80,
                        },
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[28.97, 41.00], [28.971, 41.00]],
                        },
                    }
                ],
            },
        },
    )
    assert imp.status_code == 200

    matrix = isolated_client.get(
        "/v1/matrix", params={"dataset_id": "m7_persisted_corridor"}
    )
    assert matrix.status_code == 200
    assert matrix.json()["is_synthetic"] is False

    whatif = isolated_client.get(
        "/v1/segments/M7_S1/whatif",
        params={"dataset_id": "m7_persisted_corridor", "profile_id": "narrow_robot_v1"},
    )
    assert whatif.status_code == 200
    assert whatif.json()["original_status"] == "blocked"
    assert whatif.json()["projected_status"] == "compatible"
    assert whatif.json()["actions"][0]["action_type"] == "widen_clear_width"

    gj = isolated_client.get(
        "/v1/export/geojson",
        params={"dataset_id": "m7_persisted_corridor", "profile_id": "narrow_robot_v1"},
    )
    assert gj.status_code == 200
    assert gj.json()["is_synthetic"] is False
    assert gj.json()["features"][0]["properties"]["status"] == "blocked"

    store.close()
