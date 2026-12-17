"""Unit tests for multi-provider vision KVKK privacy auditing, license compliance, and mask metrics."""

from __future__ import annotations

import numpy as np
import pytest

from robotready.providers.vision.base import DetectedClassSummary, ObjectBox
from robotready.providers.vision.mock_provider import MockVisionProvider
from robotready.providers.vision.privacy import (
    PERSONAL_AND_VEHICLE_CUE_LABELS,
    audit_vision_privacy,
    check_vision_license_compliance,
    evaluate_segmentation_masks,
)


def _sample_result(
    *,
    labels: list[tuple[str, float]],
    boxes: list[ObjectBox] | None = None,
    raw_persisted: bool = False,
):
    mock = MockVisionProvider()
    base = mock.analyze_image_bytes(
        # Build minimal 64x64 PNG in memory
        __import__("io").BytesIO(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00@\x00\x00\x00@\x08\x02\x00\x00\x00%\x0b\xe6\x89"
            b"\x00\x00\x00\x16IDATx\x9c\xed\xc1\x01\r\x00\x00\x00\xc2\xa0\xf7Om\x0e7\xa0\x00\x00\x00\x00\x00\x00\x80\x07\x00@\x00\x01\x94\x04\xd7\x9c\x00\x00\x00\x00IEND\xaeB`\x82"
        ).getvalue()
        if False
        else _make_png()
    )
    return base.model_copy(
        update={
            "detected_classes": [
                DetectedClassSummary(label=lbl, pixel_fraction=frac, mean_confidence=0.9)
                for lbl, frac in labels
            ],
            "boxes": boxes or [],
            "raw_persisted": raw_persisted,
        }
    )


def _make_png() -> bytes:
    from io import BytesIO
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (64, 64), color=(90, 120, 150)).save(buf, format="PNG")
    return buf.getvalue()


def test_audit_vision_privacy_inspects_classes_and_yolos_boxes() -> None:
    assert {"person", "car", "motorbike", "motorcycle"}.issubset(
        PERSONAL_AND_VEHICLE_CUE_LABELS
    )

    clean = _sample_result(labels=[("sidewalk", 0.7), ("road", 0.3)])
    clean_audit = audit_vision_privacy(clean)
    assert clean_audit.contains_personal_or_vehicle_cues is False
    assert clean_audit.flagged_classes == []
    assert clean_audit.flagged_pixel_fraction == 0.0
    assert clean_audit.raw_persisted is False
    assert "not a guaranteed PII scrubber" in clean_audit.privacy_recommendation

    yolos_result = _sample_result(
        labels=[],
        boxes=[
            ObjectBox(label="person", score=0.91, xyxy=(0.1, 0.2, 0.3, 0.6)),
            ObjectBox(label="motorcycle", score=0.82, xyxy=(0.5, 0.5, 0.7, 0.9)),
            ObjectBox(label="bench", score=0.77, xyxy=(0.0, 0.0, 0.2, 0.2)),
        ],
        raw_persisted=True,
    )
    yolos_audit = audit_vision_privacy(yolos_result)
    assert yolos_audit.contains_personal_or_vehicle_cues is True
    assert yolos_audit.flagged_classes == ["person", "motorcycle"]
    assert yolos_audit.flagged_pixel_fraction == pytest.approx(0.08 + 0.08)
    assert yolos_audit.raw_persisted is True
    assert "WARNING" in yolos_audit.privacy_recommendation


def test_check_vision_license_compliance_covers_all_provider_states() -> None:
    mock_report = check_vision_license_compliance(MockVisionProvider().status_info())
    assert mock_report.is_mock is True
    assert mock_report.research_eval_allowed is False
    assert mock_report.commercial_deployment_allowed is False

    noncomm = check_vision_license_compliance(
        {
            "provider_name": "segformer_b0_ade20k_onnx",
            "model_id": "Xenova/segformer-b0-finetuned-ade-512-512",
            "weight_license": "NVIDIA-NonCommercial-Research",
            "is_mock": False,
        }
    )
    assert noncomm.research_eval_allowed is True
    assert noncomm.commercial_deployment_allowed is False
    assert "Cityscapes-commercial" in noncomm.action_required_for_commercial

    apache = check_vision_license_compliance(
        {
            "provider_name": "yolos_tiny",
            "model_id": "Xenova/yolos-tiny",
            "weight_license": "Apache-2.0",
            "is_mock": False,
        }
    )
    assert apache.research_eval_allowed is True
    assert apache.commercial_deployment_allowed is True

    disabled = check_vision_license_compliance(
        {
            "provider_name": "segformer_b0_ade20k_onnx",
            "model_id": "segformer_b0_ade20k_onnx",
            "weight_license": "disabled",
            "reason": "research_disabled",
            "is_mock": False,
        }
    )
    assert disabled.research_eval_allowed is False
    assert disabled.commercial_deployment_allowed is False
    assert "ROBOTREADY_ALLOW_RESEARCH" in disabled.action_required_for_commercial


def test_evaluate_segmentation_masks_and_error_validation() -> None:
    pred = np.array([[0, 1], [1, 2]], dtype=np.int64)
    gt = np.array([[0, 1], [2, 255]], dtype=np.int64)
    report = evaluate_segmentation_masks(
        pred,
        gt,
        {0: "road", 1: "sidewalk", 2: "person"},
        ignore_index=255,
    )
    assert report.evaluated_pixels == 3
    assert report.pixel_accuracy == pytest.approx(2 / 3)
    assert len(report.per_class_iou) == 3
    assert "not" in report.evaluation_disclaimer.lower()

    with pytest.raises(ValueError, match="2D"):
        evaluate_segmentation_masks(np.zeros((2, 2, 1), dtype=np.int64), gt, {})
    with pytest.raises(ValueError, match="integer-compatible"):
        evaluate_segmentation_masks(np.zeros((2, 2), dtype=np.float32), gt, {})
