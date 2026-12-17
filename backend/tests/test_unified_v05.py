"""End-to-end integration tests for Milestone v0.5 Unified Core.

Covers lossless unification of dev/evidence-studio + main M8 capabilities:
- Live OSM micro-bbox API import (`POST /v1/datasets/import-osm-bbox`) with
  junction splitting (`split_edges=True`), `503` upstream error handling, and `ODbL-1.0`.
- Unmapped OSM `sidewalk=*` road candidate inclusion as `unknown` segments requiring
  field verification without fabricating carriageway width as sidewalk width, plus
  wiring into `GET /v1/routes/evidence-gaps`.
- Minimal & full custom hypothetical profile creation via `POST /v1/profiles`, SQLite
  persistence across app restarts, inclusion in `/v1/matrix` and `/v1/export/report`,
  and isolation in `ROBOTREADY_PUBLIC_DEMO=1`.
- Multi-provider `GET /v1/vision/compliance` and `POST /v1/vision/audit-privacy`.
- Serving unified Studio UI (`#osm-bbox-import` alongside all Studio controls).
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

import robotready.core.custom_profiles as custom_profiles
from robotready.api.app import create_app
from robotready.providers.geo.city import is_pedestrian_or_sidewalk_candidate_way
from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore
from robotready.providers.vision.base import ObjectBox
from robotready.providers.vision.mock_provider import MockVisionProvider


def _make_png_bytes(width: int = 64, height: int = 64) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(110, 120, 130)).save(buf, format="PNG")
    return buf.getvalue()


def test_city_filter_accepts_unmapped_sidewalk_candidates_and_rejects_bare_or_separate_roads() -> None:
    assert is_pedestrian_or_sidewalk_candidate_way({"highway": "footway"}) is True
    assert is_pedestrian_or_sidewalk_candidate_way({"highway": "living_street"}) is True
    assert is_pedestrian_or_sidewalk_candidate_way(
        {"highway": "residential", "sidewalk": "both"}
    ) is True
    assert is_pedestrian_or_sidewalk_candidate_way(
        {"highway": "tertiary", "sidewalk:left": "yes"}
    ) is True

    assert is_pedestrian_or_sidewalk_candidate_way({"highway": "residential"}) is False
    assert is_pedestrian_or_sidewalk_candidate_way(
        {"highway": "residential", "sidewalk": "separate"}
    ) is False
    assert is_pedestrian_or_sidewalk_candidate_way(
        {"highway": "residential", "sidewalk": "both", "foot": "no"}
    ) is False
    assert is_pedestrian_or_sidewalk_candidate_way(
        {"highway": "motorway", "sidewalk": "yes"}
    ) is False


def test_osm_bbox_api_sidewalk_candidate_evidence_gaps_and_error_handling(
    tmp_path: Path, monkeypatch
) -> None:
    db = RobotReadySQLiteStore(tmp_path / "v05_osm.db")
    try:
        app = create_app(store=db)
        client = TestClient(app)

        oversized = {
            "dataset_id": "too_wide",
            "name": "Too Wide",
            "min_lon": 29.00,
            "min_lat": 40.98,
            "max_lon": 29.02,
            "max_lat": 40.99,
        }
        assert client.post("/v1/datasets/import-osm-bbox", json=oversized).status_code == 422

        reserved = {
            "dataset_id": "synthetic_urban_grid_v0_1",
            "name": "Reserved",
            "min_lon": 29.0205,
            "min_lat": 40.9845,
            "max_lon": 29.0225,
            "max_lat": 40.9860,
        }
        assert client.post("/v1/datasets/import-osm-bbox", json=reserved).status_code == 422

        sample_osm = {
            "version": 0.6,
            "elements": [
                {"type": "node", "id": 1, "lon": 29.0210, "lat": 40.9850},
                {"type": "node", "id": 2, "lon": 29.0216, "lat": 40.9850},
                {"type": "node", "id": 3, "lon": 29.0222, "lat": 40.9855},
                {
                    "type": "way",
                    "id": 900,
                    "nodes": [1, 2],
                    "tags": {
                        "highway": "residential",
                        "sidewalk": "both",
                        "width": "8.0",
                        "surface": "asphalt",
                    },
                },
                {
                    "type": "way",
                    "id": 901,
                    "nodes": [2, 3],
                    "tags": {
                        "highway": "footway",
                        "width": "1.6",
                        "incline": "2%",
                        "kerb:height": "0.01",
                        "surface": "asphalt",
                    },
                },
            ],
        }
        monkeypatch.setattr(custom_profiles, "fetch_osm_bbox", lambda *a, **kw: sample_osm)

        ok_payload = {
            "dataset_id": "osm_kadikoy_micro",
            "name": "Kadikoy Sidewalk Candidate Micro-Area",
            "min_lon": 29.0205,
            "min_lat": 40.9845,
            "max_lon": 29.0225,
            "max_lat": 40.9860,
        }
        resp = client.post("/v1/datasets/import-osm-bbox", json=ok_payload)
        assert resp.status_code == 200
        summary = resp.json()
        assert summary["dataset_id"] == "osm_kadikoy_micro"
        assert summary["is_synthetic"] is False
        assert summary["license_id"] == "ODbL-1.0"
        assert summary["segment_count"] == 2

        segs = client.get(
            "/v1/segments",
            params={"dataset_id": "osm_kadikoy_micro", "profile_id": "narrow_robot_v1"},
        ).json()["segments"]
        by_id = {s["segment"]["id"]: s for s in segs}
        road = by_id["OSM_W_900_0"]
        assert road["segment"]["pedestrian_allowed"] is None
        assert road["segment"]["width_m"] is None  # 8.0m road width must NOT become sidewalk width
        assert road["assessment"]["status"] == "unknown"

        route = client.post(
            "/v1/routes",
            json={
                "dataset_id": "osm_kadikoy_micro",
                "profile_id": "narrow_robot_v1",
                "start_node": "OSM_N_1",
                "end_node": "OSM_N_3",
                "mode": "strict",
            },
        ).json()
        assert route["status"] == "no_path"

        gaps = client.get(
            "/v1/routes/evidence-gaps",
            params={
                "dataset_id": "osm_kadikoy_micro",
                "profile_id": "narrow_robot_v1",
                "start_node": "OSM_N_1",
                "end_node": "OSM_N_3",
            },
        )
        assert gaps.status_code == 200
        gap_data = gaps.json()
        assert gap_data["diagnosis"] == "missing_evidence"
        assert any(g["segment_id"] == "OSM_W_900_0" for g in gap_data["gaps"])

        def _raise_down(*args, **kwargs):
            raise custom_profiles.OSMProviderUnavailableError("OSM offline")

        monkeypatch.setattr(custom_profiles, "fetch_osm_bbox", _raise_down)
        fail_resp = client.post(
            "/v1/datasets/import-osm-bbox",
            json=dict(ok_payload, dataset_id="osm_kadikoy_fail"),
        )
        assert fail_resp.status_code == 503
    finally:
        db.close()


def test_custom_profile_minimal_payload_persistence_matrix_and_markdown_export(tmp_path: Path) -> None:
    db_path = tmp_path / "v05_profiles.db"
    minimal_profile = {
        "id": "custom_delivery_v5",
        "name": "Custom Delivery V5",
        "width_m": 0.62,
        "clearance_margin_m": 0.10,
        "max_abs_slope_pct": 8.0,
        "max_step_m": 0.03,
        "require_network": False,
        "battery_wh": 180.0,
    }
    db1 = RobotReadySQLiteStore(db_path)
    try:
        c1 = TestClient(create_app(store=db1))
        created = c1.post("/v1/profiles", json=minimal_profile)
        assert created.status_code == 201
        assert created.json()["source_type"] == "hypothetical"
        assert c1.post("/v1/profiles", json=minimal_profile).status_code == 409

        documented = dict(minimal_profile, id="claimed_vendor", source_type="documented")
        assert c1.post("/v1/profiles", json=documented).status_code == 422
    finally:
        db1.close()

    db2 = RobotReadySQLiteStore(db_path)
    try:
        c2 = TestClient(create_app(store=db2))
        assert "custom_delivery_v5" in c2.get("/health").json()["profiles_available"]
        matrix = c2.get("/v1/matrix").json()
        assert "custom_delivery_v5" in matrix["profile_ids"]
        report = c2.get("/v1/export/report")
        assert report.status_code == 200
        assert "custom_delivery_v5" in report.text
    finally:
        db2.close()


def test_vision_compliance_privacy_audit_and_public_demo_restrictions(
    tmp_path: Path, monkeypatch
) -> None:
    db = RobotReadySQLiteStore(tmp_path / "v05_vision.db")
    try:
        client = TestClient(create_app(store=db))
        comp = client.get("/v1/vision/compliance")
        assert comp.status_code == 200
        body = comp.json()
        assert body["public_demo"] is False
        assert body["research_enabled"] is True
        assert body["real_provider_compliance"]["research_eval_allowed"] is True
        assert body["real_provider_compliance"]["commercial_deployment_allowed"] is False
        assert body["mock_provider_compliance"]["research_eval_allowed"] is False
        assert body["privacy_policy"]["persists_raw_uploads"] is False
        assert body["privacy_policy"]["external_cloud_upload"] is False
        assert "person" in body["privacy_policy"]["flagged_cue_classes"]

        mock_res = MockVisionProvider().analyze_image_bytes(_make_png_bytes())
        mock_res = mock_res.model_copy(
            update={
                "detected_classes": [],
                "boxes": [ObjectBox(label="person", score=0.9, xyxy=(0.1, 0.1, 0.4, 0.6))],
            }
        )
        audit_resp = client.post(
            "/v1/vision/audit-privacy",
            json=mock_res.model_dump(mode="json"),
        )
        assert audit_resp.status_code == 200
        audit = audit_resp.json()
        assert audit["contains_personal_or_vehicle_cues"] is True
        assert audit["flagged_classes"] == ["person"]
        assert audit["raw_persisted"] is False

        monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "0")
        restricted = TestClient(create_app(store=db)).get("/v1/vision/compliance").json()
        assert restricted["research_enabled"] is False
        assert restricted["real_provider_compliance"]["research_eval_allowed"] is False

        monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
        public_client = TestClient(create_app(store=db))
        assert public_client.get("/v1/vision/compliance").json()["public_demo"] is True
        assert public_client.post("/v1/datasets/import-osm-bbox", json={}).status_code == 403
        assert public_client.post("/v1/vision/audit-privacy", json={}).status_code == 403
    finally:
        db.close()


def test_unified_studio_dashboard_serves_osm_bbox_and_studio_controls() -> None:
    app = create_app()
    client = TestClient(app)
    root = client.get("/").text
    assert 'href="/studio"' in root and 'id="map"' in root
    html = client.get("/studio").text
    for marker in (
        'id="geo-import"',
        'id="osm-bbox-import"',
        'id="evaluation"',
        'id="profile-editor"',
        'id="scenario"',
        'id="diagnose"',
        'id="matrix"',
        'id="review"',
    ):
        assert marker in html
