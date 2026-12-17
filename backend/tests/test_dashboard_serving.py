"""Integration tests verifying FastAPI serves the M4 TypeScript dashboard and API flows."""

from __future__ import annotations

from importlib import import_module

import pytest
from fastapi.testclient import TestClient

from robotready.api.app import app

client = TestClient(app)


def test_dashboard_html_css_and_compiled_js_served() -> None:
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "text/html" in root_resp.headers["content-type"]
    assert "RobotReady" in root_resp.text
    assert "/assets/map.js" in root_resp.text
    assert "/assets/main.js" in client.get("/studio").text

    css_resp = client.get("/styles.css")
    assert css_resp.status_code == 200
    assert "text/css" in css_resp.headers["content-type"]

    main_js = client.get("/assets/main.js")
    assert main_js.status_code == 200
    assert "fetchProfiles" in main_js.text

    renderer_js = client.get("/assets/graph_renderer.js")
    assert renderer_js.status_code == 200
    assert "renderLocalGeometryGraph" in renderer_js.text


def test_dashboard_end_to_end_api_user_flows() -> None:
    # 1. Switch profiles on synthetic network and compare routes
    for profile_id, expected_segments in (
        ("narrow_robot_v1", ["S01", "S02", "S05"]),
        ("wider_robot_v1", ["S01", "S02", "S07", "S08"]),
    ):
        segs = client.get(
            "/v1/segments",
            params={"dataset_id": "synthetic_urban_grid_v0_1", "profile_id": profile_id},
        )
        assert segs.status_code == 200
        assert segs.json()["is_synthetic"] is True

        route = client.post(
            "/v1/routes",
            json={
                "dataset_id": "synthetic_urban_grid_v0_1",
                "profile_id": profile_id,
                "start_node": "N_HUB",
                "end_node": "N_DEST_A",
            },
        )
        assert route.status_code == 200
        assert route.json()["status"] == "found"
        assert route.json()["segment_ids"] == expected_segments

    # 2. Switch to imported OSM dataset and inspect unknown status
    osm_segs = client.get(
        "/v1/segments",
        params={"dataset_id": "osm_sultanahmet_pedestrian_v1", "profile_id": "narrow_robot_v1"},
    )
    assert osm_segs.status_code == 200
    osm_body = osm_segs.json()
    assert osm_body["is_synthetic"] is False
    assert osm_body["license_id"] == "ODbL-1.0"
    assert osm_body["segments"][0]["assessment"]["status"] == "unknown"


@pytest.mark.parametrize("partial", [False, True])
def test_unbuilt_dashboard_keeps_api_available(tmp_path, monkeypatch, partial):
    api = import_module("robotready.api.app")
    monkeypatch.setattr(api, "WEB_DIST", tmp_path)
    if partial:
        (tmp_path / "assets").mkdir()
    with TestClient(api.create_app()) as partial_client:
        for path in ("/", "/styles.css"):
            response = partial_client.get(path)
            assert response.status_code == 503
            assert "npm run build" in response.json()["detail"]
        assert partial_client.get("/health").status_code == 200
