"""Unit tests for vision KVKK/privacy auditing, license compliance, and mask benchmarking."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from robotready.models import Evidence, EvidenceStatus, SourceType
from robotready.providers.vision.base import (
    DetectedClassSummary,
    VisionAnalysisResult,
)
from robotready.providers.vision.mock_provider import MockVisionProvider
from robotready.providers.vision.privacy import (
    PERSONAL_AND_VEHICLE_CUE_LABELS,
    ClassIoUMetric,
    LicenseComplianceReport,
    PrivacyAuditSummary,
    SegmentationBenchmarkReport,
    audit_vision_privacy,
    check_vision_license_compliance,
    evaluate_segmentation_masks,
)
from robotready.providers.vision.segformer_onnx import SegFormerONNXProvider


def _make_png_bytes(width: int = 64, height: int = 64) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(110, 120, 130)).save(buf, format="PNG")
    return buf.getvalue()


def _make_vision_result(
    detected_classes: list[DetectedClassSummary],
    *,
    raw_persisted: bool = False,
    is_mock: bool = False,
    weight_license: str = "NVIDIA-NonCommercial-Research",
) -> VisionAnalysisResult:
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    evidence = Evidence(
        id="EV_TEST_VISION_01",
        source_type=SourceType.USER_IMAGE,
        source_reference="upload://test_scene.png",
        license_id="user-provided",
        observed_at=now,
        ingested_at=now,
        method="onnx_semantic_segmentation:test",
        confidence=0.82,
        confidence_basis="Unit test fixture",
        status=EvidenceStatus.ESTIMATED,
    )
    return VisionAnalysisResult(
        provider_name="test_vision_provider",
        is_mock=is_mock,
        model_id="test/segformer",
        model_revision="abc123",
        weight_license=weight_license,
        image_width=128,
        image_height=128,
        image_format="PNG",
        inference_time_ms=12.5,
        detected_classes=detected_classes,
        pedestrian_surface_cues=["sidewalk (40.0% pixels)"],
        potential_obstacle_cues=[],
        uncertainty_note="Uncalibrated semantic cues only.",
        derived_evidence=[evidence],
        raw_persisted=raw_persisted,
    )


def test_personal_and_vehicle_cue_labels_constant() -> None:
    assert isinstance(PERSONAL_AND_VEHICLE_CUE_LABELS, frozenset)
    assert PERSONAL_AND_VEHICLE_CUE_LABELS == frozenset(
        {"person", "car", "bus", "truck", "van", "bicycle", "motorbike"}
    )


def test_privacy_and_benchmark_models_enforce_strict_validation() -> None:
    with pytest.raises(ValidationError):
        PrivacyAuditSummary(
            contains_personal_or_vehicle_cues=False,
            flagged_classes=[],
            flagged_pixel_fraction=0.0,
            raw_persisted=False,
            privacy_recommendation="ok",
            unexpected_extra="forbidden",
        )

    with pytest.raises(ValidationError):
        PrivacyAuditSummary(
            contains_personal_or_vehicle_cues=True,
            flagged_classes=["person"],
            flagged_pixel_fraction=1.2,
            raw_persisted=False,
            privacy_recommendation="warn",
        )

    with pytest.raises(ValidationError):
        PrivacyAuditSummary(
            contains_personal_or_vehicle_cues=False,
            flagged_classes=[],
            flagged_pixel_fraction=float("nan"),
            raw_persisted=False,
            privacy_recommendation="warn",
        )

    with pytest.raises(ValidationError):
        PrivacyAuditSummary(
            contains_personal_or_vehicle_cues=False,
            flagged_classes=[],
            flagged_pixel_fraction=0.0,
            raw_persisted=False,
            privacy_recommendation="   ",
        )

    with pytest.raises(ValidationError):
        LicenseComplianceReport(
            provider_name="p",
            model_id="m",
            weight_license="MIT",
            is_mock=False,
            research_eval_allowed=True,
            commercial_deployment_allowed=True,
            action_required_for_commercial="keep notice",
            extra_field=1,
        )

    with pytest.raises(ValidationError):
        ClassIoUMetric(
            class_id=0,
            label="road",
            intersection_pixels=1,
            union_pixels=2,
            iou=1.5,
        )

    with pytest.raises(ValidationError):
        SegmentationBenchmarkReport(
            evaluated_pixels=4,
            pixel_accuracy=0.5,
            mean_iou=0.5,
            per_class_iou=[],
            evaluation_disclaimer="   ",
        )


def test_audit_vision_privacy_without_cues_on_mock_result() -> None:
    mock_result = MockVisionProvider().analyze_image_bytes(_make_png_bytes())
    summary = audit_vision_privacy(mock_result)

    assert summary.contains_personal_or_vehicle_cues is False
    assert summary.flagged_classes == []
    assert summary.flagged_pixel_fraction == 0.0
    assert summary.raw_persisted is False
    rec_lower = summary.privacy_recommendation.lower()
    assert "kvkk" in rec_lower and "gdpr" in rec_lower
    assert "anonymization" in rec_lower
    assert "not a guaranteed pii scrubber" in rec_lower


def test_audit_vision_privacy_flags_cues_normalizes_and_clamps_fraction() -> None:
    result = _make_vision_result(
        detected_classes=[
            DetectedClassSummary(label="sidewalk", pixel_fraction=0.30),
            DetectedClassSummary(label="Person", pixel_fraction=0.12),
            DetectedClassSummary(label=" car ", pixel_fraction=0.08),
            DetectedClassSummary(label="person", pixel_fraction=0.05),
            DetectedClassSummary(label="bicycle", pixel_fraction=0.03),
        ],
        raw_persisted=False,
    )
    summary = audit_vision_privacy(result)

    assert summary.contains_personal_or_vehicle_cues is True
    assert summary.flagged_classes == ["person", "car", "bicycle"]
    assert summary.flagged_pixel_fraction == 0.28
    assert summary.raw_persisted is False
    rec_lower = summary.privacy_recommendation.lower()
    assert "kvkk" in rec_lower and "gdpr" in rec_lower
    assert "face" in rec_lower and "plate" in rec_lower
    assert "anonymization" in rec_lower
    assert "not a guaranteed pii scrubber" in rec_lower

    # Fraction exceeding 1.0 across cue classes is clamped to 1.0
    over_result = _make_vision_result(
        detected_classes=[
            DetectedClassSummary(label="bus", pixel_fraction=0.65),
            DetectedClassSummary(label="truck", pixel_fraction=0.55),
        ]
    )
    over_summary = audit_vision_privacy(over_result)
    assert over_summary.flagged_pixel_fraction == 1.0
    assert over_summary.flagged_classes == ["bus", "truck"]


def test_audit_vision_privacy_covers_all_cue_labels_and_raw_persisted_warning() -> None:
    all_cues = _make_vision_result(
        detected_classes=[
            DetectedClassSummary(label=lbl, pixel_fraction=0.02)
            for lbl in sorted(PERSONAL_AND_VEHICLE_CUE_LABELS)
        ],
        raw_persisted=True,
    )
    summary_with_cues = audit_vision_privacy(all_cues)
    assert summary_with_cues.contains_personal_or_vehicle_cues is True
    assert set(summary_with_cues.flagged_classes) == PERSONAL_AND_VEHICLE_CUE_LABELS
    assert summary_with_cues.flagged_pixel_fraction == pytest.approx(0.14)
    assert summary_with_cues.raw_persisted is True
    assert "raw_persisted=true" in summary_with_cues.privacy_recommendation.lower()
    assert "anonymization" in summary_with_cues.privacy_recommendation.lower()

    persisted_no_cues = _make_vision_result(
        detected_classes=[DetectedClassSummary(label="sidewalk", pixel_fraction=0.9)],
        raw_persisted=True,
    )
    summary_no_cues = audit_vision_privacy(persisted_no_cues)
    assert summary_no_cues.contains_personal_or_vehicle_cues is False
    assert summary_no_cues.flagged_classes == []
    assert summary_no_cues.flagged_pixel_fraction == 0.0
    assert summary_no_cues.raw_persisted is True
    rec_lower = summary_no_cues.privacy_recommendation.lower()
    assert "kvkk" in rec_lower and "gdpr" in rec_lower
    assert "raw" in rec_lower and "anonymization" in rec_lower
    assert "not a guaranteed pii scrubber" in rec_lower


def test_check_vision_license_compliance_mock_and_simulated() -> None:
    mock_report = check_vision_license_compliance(MockVisionProvider().status_info())
    assert mock_report.provider_name == "mock_simulated"
    assert mock_report.is_mock is True
    assert mock_report.research_eval_allowed is False
    assert mock_report.commercial_deployment_allowed is False
    assert "unit tests only" in mock_report.action_required_for_commercial.lower()

    # Even if a mock provider claims MIT, is_mock=True keeps both flags False
    mock_claiming_mit = check_vision_license_compliance(
        {
            "provider_name": "fake_mock",
            "model_id": "fake-v1",
            "weight_license": "MIT",
            "is_mock": True,
        }
    )
    assert mock_claiming_mit.research_eval_allowed is False
    assert mock_claiming_mit.commercial_deployment_allowed is False

    # Non-mock status with SIMULATED in license string is also disallowed
    simulated_license = check_vision_license_compliance(
        {
            "provider_name": "stub_p",
            "model_id": "stub_m",
            "weight_license": "SIMULATED-TEST-STUB",
            "is_mock": False,
        }
    )
    assert simulated_license.research_eval_allowed is False
    assert simulated_license.commercial_deployment_allowed is False


def test_check_vision_license_compliance_segformer_noncommercial() -> None:
    segformer_status = SegFormerONNXProvider().status_info()
    report = check_vision_license_compliance(segformer_status)

    assert report.provider_name == "segformer_b0_ade20k_onnx"
    assert report.is_mock is False
    assert report.research_eval_allowed is True
    assert report.commercial_deployment_allowed is False
    action_lower = report.action_required_for_commercial.lower()
    assert "mit/apache-2.0/bsd" in action_lower
    assert "cityscapes-commercial" in action_lower

    hyphen_report = check_vision_license_compliance(
        {
            "provider_name": "alt_research",
            "model_id": "alt-model",
            "weight_license": "Custom-Non-Commercial-Research-1.0",
            "is_mock": False,
        }
    )
    assert hyphen_report.research_eval_allowed is True
    assert hyphen_report.commercial_deployment_allowed is False


@pytest.mark.parametrize(
    "license_id",
    ["MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause"],
)
def test_check_vision_license_compliance_permissive_licenses(license_id: str) -> None:
    report = check_vision_license_compliance(
        {
            "provider_name": "commercial_seg",
            "model_id": "street-seg-v2",
            "weight_license": license_id,
            "is_mock": False,
        }
    )
    assert report.is_mock is False
    assert report.research_eval_allowed is True
    assert report.commercial_deployment_allowed is True
    action_lower = report.action_required_for_commercial.lower()
    assert "attribution" in action_lower and "notice" in action_lower


@pytest.mark.parametrize(
    "unknown_license",
    ["GPL-3.0", "CC-BY-NC-4.0", "proprietary-unverified", "MIT-custom", "", None],
)
def test_check_vision_license_compliance_unknown_requires_audit(
    unknown_license: str | None,
) -> None:
    report = check_vision_license_compliance(
        {
            "provider_name": "custom_provider",
            "model_id": "custom-model",
            "weight_license": unknown_license,
            "is_mock": False,
        }
    )
    assert report.research_eval_allowed is False
    assert report.commercial_deployment_allowed is False
    assert "audit" in report.action_required_for_commercial.lower()


def test_evaluate_segmentation_masks_perfect_and_absent_classes() -> None:
    gt = np.array([[0, 0, 1], [1, 2, 2]], dtype=np.uint8)
    pred = np.array([[0, 0, 1], [1, 2, 2]], dtype=np.int32)
    id2label = {0: "road", 1: "sidewalk", 2: "person", 3: "car"}

    report = evaluate_segmentation_masks(pred, gt, id2label)

    assert report.evaluated_pixels == 6
    assert report.pixel_accuracy == 1.0
    assert report.mean_iou == 1.0
    assert report.ignore_index is None
    assert [m.class_id for m in report.per_class_iou] == [0, 1, 2]
    assert all(m.iou == 1.0 for m in report.per_class_iou)
    disclaimer_lower = report.evaluation_disclaimer.lower()
    assert "supplied labeled mask pair" in disclaimer_lower
    assert "do not constitute" in disclaimer_lower
    assert "field validation" in disclaimer_lower


def test_evaluate_segmentation_masks_partial_overlap_and_unmapped_label() -> None:
    # 2x3 mask:
    # gt   = [[0, 0, 1],
    #         [1, 2, 2]]
    # pred = [[0, 1, 1],
    #         [9, 2, 0]]
    # Correct pixels: (0,0)=0, (0,2)=1, (1,1)=2 -> 3/6 = 0.5
    # Class 0 (road): gt={0,1}, pred={0,5} -> inter=1, union=3 -> 1/3
    # Class 1 (sidewalk): gt={2,3}, pred={1,2} -> inter=1, union=3 -> 1/3
    # Class 2 (person): gt={4,5}, pred={4} -> inter=1, union=2 -> 0.5
    # Class 9 (unmapped -> "class_9"): gt={}, pred={3} -> inter=0, union=1 -> 0.0
    gt = np.array([[0, 0, 1], [1, 2, 2]], dtype=np.int64)
    pred = np.array([[0, 1, 1], [9, 2, 0]], dtype=np.int64)
    id2label = {0: "road", 1: "sidewalk", 2: "person"}

    report = evaluate_segmentation_masks(pred, gt, id2label)

    assert report.evaluated_pixels == 6
    assert report.pixel_accuracy == pytest.approx(0.5)
    by_id = {m.class_id: m for m in report.per_class_iou}
    assert list(by_id.keys()) == [0, 1, 2, 9]
    assert by_id[0].label == "road"
    assert (by_id[0].intersection_pixels, by_id[0].union_pixels) == (1, 3)
    assert by_id[0].iou == pytest.approx(1.0 / 3.0)

    assert by_id[1].label == "sidewalk"
    assert (by_id[1].intersection_pixels, by_id[1].union_pixels) == (1, 3)
    assert by_id[1].iou == pytest.approx(1.0 / 3.0)

    assert by_id[2].label == "person"
    assert (by_id[2].intersection_pixels, by_id[2].union_pixels) == (1, 2)
    assert by_id[2].iou == pytest.approx(0.5)

    assert by_id[9].label == "class_9"
    assert (by_id[9].intersection_pixels, by_id[9].union_pixels) == (0, 1)
    assert by_id[9].iou == 0.0

    expected_miou = (1.0 / 3.0 + 1.0 / 3.0 + 0.5 + 0.0) / 4.0
    assert report.mean_iou == pytest.approx(expected_miou)


def test_evaluate_segmentation_masks_ignore_index_and_zero_evaluated_pixels() -> None:
    gt = np.array([[0, 0, 255], [1, 1, 255]], dtype=np.int32)
    pred = np.array([[0, 1, 99], [1, 1, 255]], dtype=np.int32)
    id2label = {0: "road", 1: "sidewalk", 99: "ignored_only_pred"}

    report = evaluate_segmentation_masks(pred, gt, id2label, ignore_index=255)

    assert report.ignore_index == 255
    assert report.evaluated_pixels == 4
    # Valid pixels: (0,0)->0==0, (0,1)->1!=0, (1,0)->1==1, (1,1)->1==1 => 3/4 = 0.75
    assert report.pixel_accuracy == pytest.approx(0.75)
    # Class 0: inter=1, union=2 -> 0.5; Class 1: inter=2, union=3 -> 2/3; Class 99 excluded
    assert [m.class_id for m in report.per_class_iou] == [0, 1]
    assert report.per_class_iou[0].iou == pytest.approx(0.5)
    assert report.per_class_iou[1].iou == pytest.approx(2.0 / 3.0)
    assert report.mean_iou == pytest.approx((0.5 + 2.0 / 3.0) / 2.0)

    # All pixels ignored
    all_ignored_gt = np.full((3, 3), 255, dtype=np.uint8)
    any_pred = np.zeros((3, 3), dtype=np.uint8)
    empty_report = evaluate_segmentation_masks(
        any_pred, all_ignored_gt, id2label, ignore_index=255
    )
    assert empty_report.evaluated_pixels == 0
    assert empty_report.pixel_accuracy is None
    assert empty_report.mean_iou is None
    assert empty_report.per_class_iou == []
    assert empty_report.ignore_index == 255
    assert "field validation" in empty_report.evaluation_disclaimer.lower()


def test_evaluate_segmentation_masks_rejects_invalid_inputs() -> None:
    valid_2x2 = np.zeros((2, 2), dtype=np.int32)
    id2label = {0: "road"}

    # Non-ndarray input
    with pytest.raises(ValueError, match="numpy.ndarray"):
        evaluate_segmentation_masks([[0, 0], [0, 0]], valid_2x2, id2label)  # type: ignore[arg-type]

    # Wrong dimensionality (1D, 3D)
    with pytest.raises(ValueError, match="2D"):
        evaluate_segmentation_masks(np.zeros((4,), dtype=np.int32), valid_2x2, id2label)
    with pytest.raises(ValueError, match="2D"):
        evaluate_segmentation_masks(
            valid_2x2, np.zeros((2, 2, 1), dtype=np.int32), id2label
        )

    # Empty 2D shape
    with pytest.raises(ValueError, match="non-empty"):
        evaluate_segmentation_masks(
            np.zeros((0, 2), dtype=np.int32),
            np.zeros((0, 2), dtype=np.int32),
            id2label,
        )

    # Shape mismatch
    with pytest.raises(ValueError, match="match"):
        evaluate_segmentation_masks(
            np.zeros((2, 3), dtype=np.int32),
            np.zeros((3, 2), dtype=np.int32),
            id2label,
        )

    # Non-integer dtypes (float, bool, str)
    with pytest.raises(ValueError, match="integer-compatible"):
        evaluate_segmentation_masks(
            np.zeros((2, 2), dtype=np.float32), valid_2x2, id2label
        )
    with pytest.raises(ValueError, match="integer-compatible"):
        evaluate_segmentation_masks(
            valid_2x2, np.zeros((2, 2), dtype=bool), id2label
        )
    with pytest.raises(ValueError, match="integer-compatible"):
        evaluate_segmentation_masks(
            np.array([["0", "1"], ["1", "0"]]), valid_2x2, id2label
        )

    # Invalid ignore_index type (bool)
    with pytest.raises(ValueError, match="ignore_index"):
        evaluate_segmentation_masks(valid_2x2, valid_2x2, id2label, ignore_index=True)  # type: ignore[arg-type]

    # Overflowing uint64 class ID
    huge_uint64 = np.array([[0, 2**63 + 1], [1, 2]], dtype=np.uint64)
    with pytest.raises(ValueError, match="uint64"):
        evaluate_segmentation_masks(huge_uint64, valid_2x2.astype(np.uint64), id2label)
