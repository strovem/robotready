import os
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from robotready.api.app import create_app
from robotready.providers.vision.check import pattern
from robotready.providers.vision.combined import combine
from robotready.providers.vision.base import VisionProviderUnavailableError

URL = "/v1/vision/combined"


def test_policy_and_image_validation(monkeypatch):
    with TestClient(create_app()) as client:
        assert client.post(URL, files={"file": b"bad"}).status_code in (400, 415)
        assert client.post(URL, files={"file": bytes(5242881)}).status_code == 413
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with TestClient(create_app()) as client:
        assert client.post(URL, files={"file": pattern()}).status_code == 403


def test_no_simulated_fallback():
    with pytest.raises(VisionProviderUnavailableError):
        combine(pattern(), {"real": SimpleNamespace(is_mock=True)}, lambda m: m == "real")


@pytest.mark.skipif(not os.getenv("REAL_VISION"), reason="optional weights")
@pytest.mark.parametrize("research", ["0", "1"])
def test_same_image_real_providers(monkeypatch, research):
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", research)
    with TestClient(create_app()) as client:
        response = client.post(URL, files={"file": pattern()})
    assert response.status_code == 200
    body = response.json()
    assert body["skipped"] == ({"real": "disabled"} if research == "0" else {})
    assert (body["box_coverage"] is None) == (research == "0")
    assert set(body["results"]) == {"real", "detector", "depth"} - set(body["skipped"])
    for result in body["results"].values():
        assert not result["is_mock"] and result["overlay_png"]
        assert not any(v is not None for v in result["metric_dimensions_extracted"].values())
        assert result["model_revision"] and not result["raw_persisted"]


def test_fractional_cells_and_box_order():
    import numpy as np
    from robotready.providers.vision.base import ObjectBox
    from robotready.providers.vision.spatial import box_coverage
    grid = np.array([[1, 2], [3, 0]], dtype=np.uint8)
    boxes = [ObjectBox(label="car", score=.8, xyxy=(.25, 0, 1, .5)),
             ObjectBox(label="person", score=.6, xyxy=(.1, .6, .11, .61))]
    car, person = box_coverage(grid, boxes)
    assert car.sidewalk == pytest.approx(1/3)
    assert car.road == pytest.approx(2/3)
    assert person.steps == 1 and person.box_index == 1
    assert box_coverage(grid, []) == []


@pytest.mark.skipif(not os.getenv("REAL_VISION"), reason="optional weights")
def test_combined_box_links():
    from robotready.providers.vision.setup_model import SAMPLES_DIR
    with TestClient(create_app()) as client:
        body = client.post(URL, files={"file": (SAMPLES_DIR / "car_street.png").read_bytes()}).json()
    assert body["box_coverage"]
    assert "_surface_grid" not in body["results"]["real"]
    for row in body["box_coverage"]:
        box = body["results"]["detector"]["boxes"][row["box_index"]]
        assert row["label"] == box["label"]
        assert 0 <= row["sidewalk"] + row["road"] + row["steps"] <= 1.000001
