"""Real CPU-compatible semantic segmentation provider using SegFormer-B0 ONNX (M3).

Model:
  - ONNX export: Xenova/segformer-b0-finetuned-ade-512-512 (onnx/model_quantized.onnx, ~4.4 MB)
    revision: d3e5499fa8701ff0453ca940a8dfeae39b2f1504
  - Upstream checkpoint: nvidia/segformer-b0-finetuned-ade-512-512
    revision: 489d5cd81a0b59fab9b7ea758d3548ebe99677da
  - License: NVIDIA non-commercial research license (explicitly flagged; commercial
    use requires replacing weights with a commercially licensed checkpoint).
"""

from __future__ import annotations

import json
import hashlib
import os
from threading import Lock
from .assets import SHA256
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from PIL import Image

from robotready.models import Evidence, EvidenceStatus, SourceType
from robotready.providers.vision.base import (
    DetectedClassSummary,
    VisionAnalysisResult,
    VisionProviderUnavailableError,
    validate_image_bytes, png,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_WEIGHTS_DIR = (
    Path(os.getenv("ROBOTREADY_MODEL_DIR", REPO_ROOT / "models" / "weights" / "segformer_b0_ade20k"))
)
DEFAULT_ONNX_PATH = DEFAULT_WEIGHTS_DIR / "model_quantized.onnx"
DEFAULT_CONFIG_PATH = DEFAULT_WEIGHTS_DIR / "config.json"

MODEL_ID = "Xenova/segformer-b0-finetuned-ade-512-512"
MODEL_REVISION = "d3e5499fa8701ff0453ca940a8dfeae39b2f1504"
UPSTREAM_MODEL_ID = "nvidia/segformer-b0-finetuned-ade-512-512"
UPSTREAM_REVISION = "489d5cd81a0b59fab9b7ea758d3548ebe99677da"
WEIGHT_LICENSE = (
    "NVIDIA-NonCommercial-Research (upstream nvidia/segformer-b0-finetuned-ade-512-512; "
    "not licensed for commercial deployment)"
)

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

PEDESTRIAN_SURFACE_LABELS = {
    "sidewalk",
    "road",
    "path",
    "earth",
    "grass",
    "sand",
    "floor",
    "stairs",
    "stairway",
    "step",
}

POTENTIAL_OBSTACLE_LABELS = {
    "person",
    "car",
    "bus",
    "truck",
    "van",
    "bicycle",
    "motorbike",
    "pole",
    "streetlight",
    "signboard",
    "traffic light",
    "fence",
    "wall",
    "tree",
    "ashcan",
    "bench",
    "rock",
    "railing",
    "plant",
}


class SegFormerONNXProvider:
    """Real semantic segmentation inference via ONNX Runtime CPUExecutionProvider."""

    provider_name = "segformer_b0_ade20k_onnx"
    is_mock = False

    def __init__(
        self,
        onnx_path: Path | str | None = None,
        config_path: Path | str | None = None,
        *, device: str = "cpu",
    ) -> None:
        self.device = device
        self.onnx_path = Path(onnx_path) if onnx_path is not None else DEFAULT_ONNX_PATH
        self.config_path = (
            Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
        )
        self._session: Any = None
        self._id2label: dict[int, str] | None = None

        self._lock = Lock()

    def diagnostic(self) -> str | None:
        with self._lock:
            if self._session is not None:
                return None
            for path, name in [(self.onnx_path, "model_quantized.onnx"), (self.config_path, "config.json")]:
                if not path.is_file():
                    return f"missing {name}"
                try:
                    with path.open("rb") as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256[name]:
                            return f"invalid checksum {name}"
                except OSError:
                    return f"unreadable {name}"
            try:
                import onnxruntime as ort
            except (ImportError, OSError):
                return "missing ONNX Runtime CPU dependency"
            try:
                cfg = json.loads(self.config_path.read_text(encoding="utf-8"))
                self._id2label = {int(k): str(v) for k, v in cfg["id2label"].items()}
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                from .runtime import create_session
                self._session = create_session(ort, self.onnx_path, options, self.device)
            except Exception:
                return f"ONNX {self.device.upper()} initialization failed"
            return None

    def is_available(self) -> bool:
        return self.diagnostic() is None

    def status_info(self) -> dict[str, Any]:
        return {
            "provider_name": self.provider_name,
            "available": self.is_available(),
            "is_mock": False,
            "model_id": MODEL_ID,
            "model_revision": MODEL_REVISION,
            "upstream_model_id": UPSTREAM_MODEL_ID,
            "upstream_revision": UPSTREAM_REVISION,
            "weight_license": WEIGHT_LICENSE,
            "reason": self.diagnostic(),
            "weights_present": self.onnx_path.exists(),
            "config_present": self.config_path.exists(),
        }

    def _ensure_loaded(self) -> tuple[Any, dict[int, str]]:
        if reason := self.diagnostic():
            raise VisionProviderUnavailableError(reason)
        return self._session, self._id2label

    @staticmethod
    def _preprocess(rgb_image: Image.Image) -> np.ndarray:
        resized = rgb_image.resize((512, 512), resample=Image.Resampling.BILINEAR)
        arr = np.asarray(resized, dtype=np.float32) / 255.0
        normalized = (arr - IMAGENET_MEAN) / IMAGENET_STD
        chw = np.transpose(normalized, (2, 0, 1))
        return np.expand_dims(chw, axis=0).astype(np.float32)

    @staticmethod
    def _softmax_probs(logits: np.ndarray) -> np.ndarray:
        # logits shape: (1, C, H, W)
        shifted = logits - np.max(logits, axis=1, keepdims=True)
        exp_vals = np.exp(shifted)
        return exp_vals / np.sum(exp_vals, axis=1, keepdims=True)

    def predict(self, rgb_image: Image.Image):
        session, id2label = self._ensure_loaded()

        t0 = time.perf_counter()
        input_tensor = self._preprocess(rgb_image)
        input_name = session.get_inputs()[0].name
        outputs = session.run(None, {input_name: input_tensor})
        logits = outputs[0]  # (1, 150, 128, 128)
        probs = self._softmax_probs(logits)[0]  # (150, 128, 128)
        pred_ids = np.argmax(probs, axis=0)  # (128, 128)
        max_probs = np.max(probs, axis=0)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return pred_ids, max_probs, id2label, elapsed_ms

    def analyze_image_bytes(
        self,
        raw_bytes: bytes,
        *,
        source_reference: str = "upload://in-memory",
        license_id: str = "user-provided",
    ) -> VisionAnalysisResult:
        rgb_image, width, height, img_format = validate_image_bytes(raw_bytes)
        pred_ids, max_probs, id2label, elapsed_ms = self.predict(rgb_image)
        colors = np.zeros((*pred_ids.shape, 4), dtype=np.uint8)
        grid = np.zeros(pred_ids.shape, dtype=np.uint8)
        for i in np.unique(pred_ids):
            label = id2label[int(i)].lower()
            if label == "sidewalk":
                grid[pred_ids == i] = 1
                colors[pred_ids == i] = (25, 170, 230, 155)
            elif label == "road":
                grid[pred_ids == i] = 2
                colors[pred_ids == i] = (140, 80, 200, 145)
            elif label in {"stairs", "stairway", "step"}:
                grid[pred_ids == i] = 3
                colors[pred_ids == i] = (255, 220, 20, 175)
            elif label in POTENTIAL_OBSTACLE_LABELS:
                colors[pred_ids == i] = (242, 81, 45, 145)
            elif label in PEDESTRIAN_SURFACE_LABELS:
                colors[pred_ids == i] = (135, 145, 155, 110)
        rgb_image.thumbnail((800, 800))
        overlay = Image.alpha_composite(rgb_image.convert("RGBA"),
            Image.fromarray(colors).resize(rgb_image.size, Image.Resampling.NEAREST))

        total_pixels = float(pred_ids.size)
        unique_classes, counts = np.unique(pred_ids, return_counts=True)

        detected: list[DetectedClassSummary] = []
        for cls_id, count in sorted(
            zip(unique_classes.tolist(), counts.tolist()),
            key=lambda item: item[1],
            reverse=True,
        ):
            fraction = count / total_pixels
            if fraction < 0.005:
                continue
            label = id2label.get(int(cls_id), f"class_{cls_id}")
            mask = pred_ids == cls_id
            mean_conf = float(np.mean(max_probs[mask]))
            detected.append(
                DetectedClassSummary(
                    label=label,
                    pixel_fraction=round(fraction, 4),
                    mean_confidence=round(mean_conf, 4),
                )
            )
            if len(detected) >= 12:
                break

        surface_cues = [
            f"{d.label} ({d.pixel_fraction * 100:.1f}% pixels)"
            for d in detected
            if d.label.lower() in PEDESTRIAN_SURFACE_LABELS
        ]
        obstacle_cues = [
            f"{d.label} ({d.pixel_fraction * 100:.1f}% pixels)"
            for d in detected
            if d.label.lower() in POTENTIAL_OBSTACLE_LABELS
        ]

        now = datetime.now(timezone.utc)
        ev_id = f"EV_VISION_SEGFORMER_{uuid4().hex[:8]}"
        top_summary = ", ".join(
            f"{d.label}:{d.pixel_fraction * 100:.1f}%" for d in detected[:5]
        )
        mean_top_conf = (
            round(float(np.mean([d.mean_confidence for d in detected if d.mean_confidence is not None])), 4)
            if detected
            else None
        )

        evidence = Evidence(
            id=ev_id,
            source_type=SourceType.USER_IMAGE
            if source_reference.startswith("upload://")
            else SourceType.LICENSED_IMAGERY,
            source_reference=source_reference,
            license_id=license_id,
            observed_at=None,
            ingested_at=now,
            method=f"onnx_semantic_segmentation:{MODEL_ID}@{MODEL_REVISION[:8]}",
            confidence=mean_top_conf,
            confidence_basis=(
                "Mean pixel softmax probability across detected ADE20K classes (>=0.5% area); "
                "uncalibrated semantic score, not empirical precision/recall or metric accuracy."
                if mean_top_conf is not None
                else None
            ),
            status=EvidenceStatus.ESTIMATED,
            notes=(
                f"Detected ADE20K classes: [{top_summary}]. "
                "Metric width_m, slope_pct, and step_m cannot be measured from monocular imagery and remain null."
            ),
        )

        result = VisionAnalysisResult(
            provider_name=self.provider_name,
            is_mock=False,
            overlay_png=png(overlay),
            model_id=MODEL_ID,
            model_revision=MODEL_REVISION,
            weight_license=WEIGHT_LICENSE,
            image_width=width,
            image_height=height,
            image_format=img_format,
            inference_time_ms=elapsed_ms,
            detected_classes=detected,
            pedestrian_surface_cues=surface_cues,
            potential_obstacle_cues=obstacle_cues,
            uncertainty_note=(
                "Uncalibrated ADE20K semantic segmentation cues only. "
                "Monocular image cannot determine metric sidewalk width, slope percentage, or step height (null). "
                "No precision/recall validation performed on field imagery."
            ),
            derived_evidence=[evidence],
            metric_dimensions_extracted={"width_m": None, "slope_pct": None, "step_m": None},
            raw_persisted=False,
        )
        result._surface_grid = grid
        return result
