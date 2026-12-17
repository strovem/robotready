"""Setup and qualitative evaluation script for SegFormer-B0 ONNX (M3).

Downloads:
  - Xenova/segformer-b0-finetuned-ade-512-512 quantized ONNX weights (~4.4 MB)
    and config.json into gitignored `models/weights/segformer_b0_ade20k/`.
  - 5 explicitly licensed/authorized test images into gitignored
    `data/vision_samples/`, recording source URLs, revisions, licenses, and
    real inference outputs in `data/manifests/vision_manifest.json` and
    `docs/evaluation/m3_vision_evaluation.json`.
"""

from __future__ import annotations

import json
import argparse
import hashlib
from tempfile import NamedTemporaryFile
from .assets import SHA256
from datetime import datetime, timezone
from pathlib import Path

import httpx

from robotready.providers.vision.segformer_onnx import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_ONNX_PATH,
    MODEL_ID,
    MODEL_REVISION,
    UPSTREAM_MODEL_ID,
    UPSTREAM_REVISION,
    WEIGHT_LICENSE,
    SegFormerONNXProvider,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
SAMPLES_DIR = REPO_ROOT / "data" / "vision_samples"
VISION_MANIFEST_PATH = REPO_ROOT / "data" / "manifests" / "vision_manifest.json"
EVALUATION_OUTPUT_PATH = REPO_ROOT / "docs" / "evaluation" / "m3_vision_evaluation.json"

ONNX_URL = f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/onnx/model_quantized.onnx"
CONFIG_URL = f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/config.json"

AUTHORIZED_SAMPLE_SPECS = [
    {
        "filename": "picsum_17_footpath.jpg",
        "url": "https://huggingface.co/datasets/hf-internal-testing/fixtures_image_utils/resolve/main/picsum_17_150x500.jpg",
        "source_dataset": "hf-internal-testing/fixtures_image_utils",
        "license_id": "unsplash-license",
        "attribution": "Unsplash / Picsum ID 17 via hf-internal-testing/fixtures_image_utils (PROVENANCE.md GREEN)",
        "expected_qualitative_classes": ["path", "earth", "tree", "grass"],
    },
    {
        "filename": "car_street.png",
        "url": "https://huggingface.co/datasets/hf-internal-testing/fixtures_image_utils/resolve/main/car.png",
        "source_dataset": "hf-internal-testing/fixtures_image_utils",
        "license_id": "apache-2.0",
        "attribution": "ybelkada/segment-anything asset via hf-internal-testing/fixtures_image_utils (PROVENANCE.md GREEN)",
        "expected_qualitative_classes": ["car", "road", "sidewalk", "building"],
    },
    {
        "filename": "picsum_231_landscape.jpg",
        "url": "https://huggingface.co/datasets/hf-internal-testing/fixtures_image_utils/resolve/main/picsum_231_200x300.jpg",
        "source_dataset": "hf-internal-testing/fixtures_image_utils",
        "license_id": "unsplash-license",
        "attribution": "Unsplash / Picsum ID 231 via hf-internal-testing/fixtures_image_utils (PROVENANCE.md GREEN)",
        "expected_qualitative_classes": ["sky", "mountain", "earth", "grass"],
    },
    {
        "filename": "ade_val_00000001.jpg",
        "url": "https://huggingface.co/datasets/hf-internal-testing/fixtures_ade20k/resolve/main/ADE_val_00000001.jpg",
        "source_dataset": "hf-internal-testing/fixtures_ade20k",
        "license_id": "ADE20K-Research-NonCommercial",
        "attribution": "ADE20K Validation Fixture via hf-internal-testing/fixtures_ade20k (non-commercial research fixture)",
        "expected_qualitative_classes": ["building", "sidewalk", "road", "tree", "grass"],
    },
    {
        "filename": "ade_val_00000002.jpg",
        "url": "https://huggingface.co/datasets/hf-internal-testing/fixtures_ade20k/resolve/main/ADE_val_00000002.jpg",
        "source_dataset": "hf-internal-testing/fixtures_ade20k",
        "license_id": "ADE20K-Research-NonCommercial",
        "attribution": "ADE20K Validation Fixture via hf-internal-testing/fixtures_ade20k (non-commercial research fixture)",
        "expected_qualitative_classes": ["building", "road", "sidewalk", "sky"],
    },
]


def _download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    expected = SHA256[dest.name]
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == expected:
        return
    with httpx.stream("GET", url, follow_redirects=True, timeout=30.0) as resp:
        resp.raise_for_status()
        data = resp.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for {dest.name}")
        with NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(dest)


def setup_weights_and_run_evaluation() -> dict:
    """Download model weights + 5 authorized images and record real inference outputs."""
    _download_file(ONNX_URL, DEFAULT_ONNX_PATH)
    _download_file(CONFIG_URL, DEFAULT_CONFIG_PATH)

    provider = SegFormerONNXProvider()
    records: list[dict] = []

    for spec in AUTHORIZED_SAMPLE_SPECS:
        sample_path = SAMPLES_DIR / spec["filename"]
        _download_file(spec["url"], sample_path)
        raw_bytes = sample_path.read_bytes()
        result = provider.analyze_image_bytes(
            raw_bytes,
            source_reference=spec["url"],
            license_id=spec["license_id"],
        )
        records.append(
            {
                "filename": spec["filename"],
                "source_url": spec["url"],
                "source_dataset": spec["source_dataset"],
                "license_id": spec["license_id"],
                "attribution": spec["attribution"],
                "expected_qualitative_classes": spec["expected_qualitative_classes"],
                "inference_time_ms": result.inference_time_ms,
                "image_size": [result.image_width, result.image_height],
                "detected_classes": [d.model_dump() for d in result.detected_classes],
                "pedestrian_surface_cues": result.pedestrian_surface_cues,
                "potential_obstacle_cues": result.potential_obstacle_cues,
                "metric_dimensions_extracted": result.metric_dimensions_extracted,
            }
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    manifest = {
        "manifest_version": "0.1.0",
        "updated_at": now_iso,
        "model": {
            "model_id": MODEL_ID,
            "model_revision": MODEL_REVISION,
            "onnx_url": ONNX_URL,
            "config_url": CONFIG_URL,
            "upstream_model_id": UPSTREAM_MODEL_ID,
            "upstream_revision": UPSTREAM_REVISION,
            "weight_license": WEIGHT_LICENSE,
            "local_onnx_bytes": DEFAULT_ONNX_PATH.stat().st_size,
            "hardware_used": "CPU (onnxruntime CPUExecutionProvider)",
        },
        "images": [
            {
                "filename": spec["filename"],
                "source_url": spec["url"],
                "source_dataset": spec["source_dataset"],
                "license_id": spec["license_id"],
                "attribution": spec["attribution"],
                "expected_qualitative_classes": spec["expected_qualitative_classes"],
            }
            for spec in AUTHORIZED_SAMPLE_SPECS
        ],
    }
    VISION_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    VISION_MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    eval_report = {
        "evaluated_at": now_iso,
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "weight_license": WEIGHT_LICENSE,
        "is_mock": False,
        "note": (
            "Qualitative smoke and 5-image inference log only. No labeled pixel ground-truth "
            "accuracy, precision, recall, or metric width/slope validation is claimed."
        ),
        "samples": records,
    }
    EVALUATION_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVALUATION_OUTPUT_PATH.write_text(
        json.dumps(eval_report, indent=2), encoding="utf-8"
    )
    return eval_report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--detector", action="store_true")
    parser.add_argument("--depth", action="store_true")
    parser.add_argument("--weights-only", action="store_true")
    parser.add_argument("--fixtures", action="store_true", help="Install assets without modifying reports")
    args = parser.parse_args()
    if args.detector:
        from .detector import Detector
        detector = Detector()
        _download_file(f"https://huggingface.co/{detector.model_id}/resolve/{detector.revision}/onnx/model_quantized.onnx", detector.path)
        if reason := detector.diagnostic():
            raise SystemExit(reason)
        print("YOLOS-Tiny CPU ready")
        raise SystemExit(0)
    if args.depth:
        from .depth import MODEL, REV, PATH, DepthProvider
        _download_file(f"https://huggingface.co/{MODEL}/resolve/{REV}/onnx/model_quantized.onnx", PATH)
        if reason := DepthProvider().diagnostic():
            raise SystemExit(reason)
        print("Relative depth CPU ready")
        raise SystemExit(0)
    if args.weights_only or args.fixtures:
        _download_file(ONNX_URL, DEFAULT_ONNX_PATH)
        _download_file(CONFIG_URL, DEFAULT_CONFIG_PATH)
        if reason := SegFormerONNXProvider().diagnostic():
            raise SystemExit(reason)
        if args.fixtures:
            for spec in AUTHORIZED_SAMPLE_SPECS:
                _download_file(spec["url"], SAMPLES_DIR / spec["filename"])
        print("SegFormer CPU ready (research only)")
        raise SystemExit(0)
    report = setup_weights_and_run_evaluation()
    print(
        f"Evaluated {len(report['samples'])} authorized images using {report['model_id']} "
        f"(revision={report['model_revision'][:8]})."
    )
    for item in report["samples"]:
        top3 = [(d["label"], d["pixel_fraction"]) for d in item["detected_classes"][:3]]
        print(
            f"  - {item['filename']}: {item['inference_time_ms']} ms | top3={top3} | "
            f"metrics={item['metric_dimensions_extracted']}"
        )
