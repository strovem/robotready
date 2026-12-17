"""Tests for M3 vision pipeline, SegFormer ONNX inference, mock separation, and API validation."""

from __future__ import annotations

import json
import os
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from robotready.api.app import app, create_app
from robotready.models import EvidenceStatus
from robotready.providers.vision.base import (
    MAX_UPLOAD_BYTES,
    InvalidImageInputError,
    VisionProviderUnavailableError,
)
from robotready.providers.vision.mock_provider import MockVisionProvider
from robotready.providers.vision.segformer_onnx import (
    MODEL_ID,
    SegFormerONNXProvider,
)
from robotready.providers.vision.setup_model import (
    EVALUATION_OUTPUT_PATH,
    SAMPLES_DIR,
    VISION_MANIFEST_PATH,
)

client = TestClient(app)


def _make_png_bytes(width: int = 128, height: int = 128, color=(120, 140, 160)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.skipif(not os.getenv("REAL_VISION") and not (SAMPLES_DIR / "picsum_17_footpath.jpg").exists(), reason="Install research fixtures with setup_model --fixtures")
def test_real_segformer_onnx_inference_on_authorized_sample() -> None:
    provider = SegFormerONNXProvider()
    assert provider.is_available() is True
    assert provider.is_mock is False

    sample_file = SAMPLES_DIR / "picsum_17_footpath.jpg"
    assert sample_file.exists()

    result = provider.analyze_image_bytes(
        sample_file.read_bytes(),
        source_reference="local://picsum_17_footpath.jpg",
        license_id="unsplash-license",
    )
    assert result.is_mock is False
    assert result.model_id == MODEL_ID
    assert result.raw_persisted is False
    assert result.inference_time_ms > 0.0
    assert len(result.detected_classes) >= 1
    # Monocular image must never invent exact metric geometry
    assert result.metric_dimensions_extracted == {
        "width_m": None,
        "slope_pct": None,
        "step_m": None,
    }
    assert result.derived_evidence[0].status == EvidenceStatus.ESTIMATED
    assert "NonCommercial" in result.weight_license


def test_mock_provider_explicitly_marked_simulated() -> None:
    mock = MockVisionProvider()
    assert mock.is_available() is True
    assert mock.is_mock is True

    result = mock.analyze_image_bytes(_make_png_bytes())
    assert result.is_mock is True
    assert "SIMULATED MOCK" in result.uncertainty_note
    assert result.derived_evidence[0].method == "simulated_vision_mock_not_a_model"
    assert result.metric_dimensions_extracted == {
        "width_m": None,
        "slope_pct": None,
        "step_m": None,
    }


def test_unavailable_real_provider_raises_and_returns_503(tmp_path: Path) -> None:
    unavailable_provider = SegFormerONNXProvider(
        onnx_path=tmp_path / "missing.onnx",
        config_path=tmp_path / "missing.json",
    )
    assert unavailable_provider.is_available() is False

    with pytest.raises(VisionProviderUnavailableError):
        unavailable_provider.analyze_image_bytes(_make_png_bytes())

    unavailable_app = create_app(vision_provider=unavailable_provider)
    unavail_client = TestClient(unavailable_app)
    resp = unavail_client.post(
        "/v1/vision/analyze",
        files={"file": ("test.png", _make_png_bytes(), "image/png")},
    )
    assert resp.status_code == 503
    assert "missing" in resp.json()["detail"].lower()

    # Mock mode still stays explicitly reachable only when requested
    mock_resp = unavail_client.post(
        "/v1/vision/analyze?mode=mock",
        files={"file": ("test.png", _make_png_bytes(), "image/png")},
    )
    assert mock_resp.status_code == 200
    assert mock_resp.json()["is_mock"] is True


def test_image_upload_validation_rejects_bad_inputs() -> None:
    mock = MockVisionProvider()

    with pytest.raises(InvalidImageInputError, match="Empty"):
        mock.analyze_image_bytes(b"")

    with pytest.raises(InvalidImageInputError, match="Invalid or corrupted"):
        mock.analyze_image_bytes(b"not-an-image")

    # Unsupported BMP format
    bmp_buf = BytesIO()
    Image.new("RGB", (64, 64)).save(bmp_buf, format="BMP")
    resp_bmp = client.post(
        "/v1/vision/analyze?mode=mock",
        files={"file": ("bad.bmp", bmp_buf.getvalue(), "image/bmp")},
    )
    assert resp_bmp.status_code == 415

    # Too small 16x16 image
    resp_small = client.post(
        "/v1/vision/analyze?mode=mock",
        files={"file": ("tiny.png", _make_png_bytes(16, 16), "image/png")},
    )
    assert resp_small.status_code == 400

    # Oversized payload (> 5 MB)
    resp_big = client.post(
        "/v1/vision/analyze?mode=mock",
        files={"file": ("huge.png", b"0" * (MAX_UPLOAD_BYTES + 10), "image/png")},
    )
    assert resp_big.status_code == 413


@pytest.mark.skipif(not os.getenv("REAL_VISION") and not (SAMPLES_DIR / "car_street.png").exists(), reason="Install research fixtures with setup_model --fixtures")
def test_vision_api_status_and_real_analyze_endpoints() -> None:
    status_resp = client.get("/v1/vision/status")
    assert status_resp.status_code == 200
    st = status_resp.json()
    assert st["real_provider"]["available"] is True
    assert st["real_provider"]["is_mock"] is False
    assert st["mock_provider"]["is_mock"] is True
    assert st["persists_raw_uploads"] is False

    car_bytes = (SAMPLES_DIR / "car_street.png").read_bytes()
    real_resp = client.post(
        "/v1/vision/analyze?mode=real",
        files={"file": ("car_street.png", car_bytes, "image/png")},
    )
    assert real_resp.status_code == 200
    data = real_resp.json()
    assert data["is_mock"] is False
    assert data["raw_persisted"] is False
    assert any(d["label"] in ("car", "road") for d in data["detected_classes"])
    assert data["metric_dimensions_extracted"] == {
        "width_m": None,
        "slope_pct": None,
        "step_m": None,
    }


def test_vision_manifest_and_evaluation_artifacts_recorded() -> None:
    manifest = json.loads(VISION_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["model"]["model_id"] == MODEL_ID
    assert len(manifest["images"]) == 5

    eval_data = json.loads(EVALUATION_OUTPUT_PATH.read_text(encoding="utf-8"))
    assert eval_data["is_mock"] is False
    assert len(eval_data["samples"]) == 5
    for sample in eval_data["samples"]:
        assert sample["inference_time_ms"] > 0
        assert sample["metric_dimensions_extracted"] == {
            "width_m": None,
            "slope_pct": None,
            "step_m": None,
        }


def test_corrupt_checkpoint_not_ready(tmp_path):
    bad = tmp_path / "bad.onnx"
    bad.write_bytes(b"truncated")
    info = SegFormerONNXProvider(onnx_path=bad).status_info()
    assert not info["available"]
    assert "checksum" in info["reason"]
    assert str(tmp_path) not in str(info)


def test_mask_metrics_ignore_void():
    import numpy as np
    from robotready.providers.vision.benchmark import confusion, metrics
    values = metrics(confusion(np.array([0, 1, 2]), np.array([9, 0, 0])))
    assert values["pixels"] == 2
    assert values["mean_iou"] == .25
    assert values["accuracy"] == values["macro_precision"] == values["macro_recall"] == .5


def test_depth_contract():
    from robotready.providers.vision.depth import PATH
    response = client.post("/v1/vision/analyze?mode=depth", files={"file": ("x.png", _make_png_bytes())})
    if not PATH.exists() and not os.getenv("REAL_VISION"):
        assert response.status_code == 503
        return
    result = response.json()
    assert result["overlay_png"] and not result["is_mock"]
    assert result["derived_evidence"][0]["confidence"] is None
    assert all(v is None for v in result["metric_dimensions_extracted"].values())


def test_displacement_ambiguity():
    from robotready.providers.vision.base import ObjectBox
    from robotready.providers.vision.detector import movement

    def car(x):
        return ObjectBox(label="car", score=.8, xyxy=(x, .1, x+.3, .4))

    for before, after, expected in [([car(.1)], car(.2), "apparent_motion"),
                                    ([car(.1)], car(.1), "no_resolved_motion"),
                                    ([car(.1), car(.15)], car(.2), "unknown"),
                                    ([], car(.1), "unknown")]:
        movement(before, [after])
        assert after.motion == expected


def test_detector_api():
    from robotready.providers.vision.detector import Detector
    url = "/v1/vision/analyze?mode=detector"
    if not Detector.path.exists() and not os.getenv("REAL_VISION"):
        assert client.post(url, files={"file": ("img.png", _make_png_bytes())}).status_code == 503
        return
    sample = SAMPLES_DIR / "car_street.png"
    if not sample.exists() and not os.getenv("REAL_VISION"):
        pytest.skip("Install fixtures for detector test")
    upload = ("car.png", sample.read_bytes())
    result = client.post(url, files={"file":upload}).json()
    assert result["weight_license"] == "Apache-2.0"
    assert result["boxes"] and all(b["motion"] == "unknown" for b in result["boxes"])
    assert all(v is None for v in result["metric_dimensions_extracted"].values())
    assert client.post(url, files={"file":upload, "previous":("other.png",_make_png_bytes())}).status_code == 400


def test_research_policy_skips_model_initialization(monkeypatch):
    monkeypatch.setenv("ROBOTREADY_ALLOW_RESEARCH", "0")
    def forbidden(*args):
        raise AssertionError("Research model must remain unloaded")
    monkeypatch.setattr(SegFormerONNXProvider, "diagnostic", forbidden)
    c = TestClient(create_app())
    info = c.get("/v1/vision/status").json()
    assert info["real_provider"]["reason"] == "research_disabled"
    ready = c.get("/health").json()["available_vision_modes"]
    assert "real" not in ready and "mock" not in ready
    assert c.post("/v1/vision/analyze?mode=real", files={"file": ("x.png", _make_png_bytes())}).status_code == 403
    assert c.post("/v1/vision/analyze?mode=mock", files={"file": ("x.png", _make_png_bytes())}).json()["is_mock"]
