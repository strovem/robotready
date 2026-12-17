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
    assert set(body["results"]) == {"real", "detector", "depth"} - set(body["skipped"])
    for result in body["results"].values():
        assert not result["is_mock"] and result["overlay_png"]
        assert not any(v is not None for v in result["metric_dimensions_extracted"].values())
        assert result["model_revision"] and not result["raw_persisted"]
