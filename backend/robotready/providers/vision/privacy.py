"""Vision privacy/KVKK auditing, commercial-license compliance, and mask benchmark evaluation.

Provides pure, deterministic helper layers around multi-provider vision outputs
(SegFormer segmentation, YOLOS-Tiny COCO object detection, Depth Anything V2, and
explicitly simulated mocks):
- Personal-data & vehicle cue auditing under KVKK/GDPR (checks both pixel-fraction
  segmentation classes and YOLOS `boxes`, while never claiming segmentation is a PII scrubber).
- Explicit server-policy disabled, simulated-stub, non-commercial research, and
  permissive commercial license compliance classification.
- Deterministic 2D segmentation mask mIoU / pixel-accuracy evaluation on supplied
  labeled mask pairs (strictly benchmark evaluation, not empirical field validation).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from robotready.providers.vision.base import VisionAnalysisResult

__all__ = [
    "PERSONAL_AND_VEHICLE_CUE_LABELS",
    "PERMISSIVE_COMMERCIAL_LICENSES",
    "DEFAULT_SEGMENTATION_EVALUATION_DISCLAIMER",
    "PrivacyAuditSummary",
    "LicenseComplianceReport",
    "ClassIoUMetric",
    "SegmentationBenchmarkReport",
    "audit_vision_privacy",
    "check_vision_license_compliance",
    "evaluate_segmentation_masks",
]

PERSONAL_AND_VEHICLE_CUE_LABELS: frozenset[str] = frozenset(
    {
        "person",
        "car",
        "bus",
        "truck",
        "van",
        "bicycle",
        "motorbike",
        "motorcycle",
    }
)

PERMISSIVE_COMMERCIAL_LICENSES: frozenset[str] = frozenset(
    {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause"}
)

DEFAULT_SEGMENTATION_EVALUATION_DISCLAIMER = (
    "Metrics apply strictly to the supplied labeled mask pair and do not "
    "constitute empirical field validation, calibrated geometric accuracy, "
    "or operational safety certification."
)


def _validate_non_blank(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace-only")
    return stripped


class PrivacyAuditSummary(BaseModel):
    """KVKK/GDPR personal-data and vehicle cue audit for a VisionAnalysisResult."""

    model_config = ConfigDict(extra="forbid")

    contains_personal_or_vehicle_cues: bool
    flagged_classes: list[str]
    flagged_pixel_fraction: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    raw_persisted: bool = False
    privacy_recommendation: str = Field(min_length=1)

    @field_validator("privacy_recommendation")
    @classmethod
    def _check_recommendation_non_blank(cls, value: str) -> str:
        return _validate_non_blank(value, "privacy_recommendation")


class LicenseComplianceReport(BaseModel):
    """Commercial and research compliance classification for a vision provider."""

    model_config = ConfigDict(extra="forbid")

    provider_name: str
    model_id: str
    weight_license: str
    is_mock: bool
    research_eval_allowed: bool
    commercial_deployment_allowed: bool
    action_required_for_commercial: str


class ClassIoUMetric(BaseModel):
    """Per-class intersection-over-union result on evaluated segmentation pixels."""

    model_config = ConfigDict(extra="forbid")

    class_id: int
    label: str
    intersection_pixels: int = Field(ge=0)
    union_pixels: int = Field(ge=0)
    iou: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)


class SegmentationBenchmarkReport(BaseModel):
    """Deterministic mask-pair segmentation benchmark report."""

    model_config = ConfigDict(extra="forbid")

    evaluated_pixels: int = Field(ge=0)
    pixel_accuracy: float | None = Field(
        default=None, ge=0.0, le=1.0, allow_inf_nan=False
    )
    mean_iou: float | None = Field(
        default=None, ge=0.0, le=1.0, allow_inf_nan=False
    )
    per_class_iou: list[ClassIoUMetric]
    ignore_index: int | None = None
    evaluation_disclaimer: str = Field(
        default=DEFAULT_SEGMENTATION_EVALUATION_DISCLAIMER, min_length=1
    )

    @field_validator("evaluation_disclaimer")
    @classmethod
    def _check_disclaimer_non_blank(cls, value: str) -> str:
        return _validate_non_blank(value, "evaluation_disclaimer")


def audit_vision_privacy(result: VisionAnalysisResult) -> PrivacyAuditSummary:
    """Audit a vision analysis output for KVKK/GDPR personal and vehicle cues."""
    flagged_classes: list[str] = []
    seen_classes: set[str] = set()
    pixel_classes_seen: set[str] = set()
    raw_fraction_sum = 0.0

    for detected in result.detected_classes:
        normalized = detected.label.strip().lower()
        if normalized in PERSONAL_AND_VEHICLE_CUE_LABELS:
            pixel_classes_seen.add(normalized)
            if normalized not in seen_classes:
                seen_classes.add(normalized)
                flagged_classes.append(normalized)
            raw_fraction_sum += float(detected.pixel_fraction)

    for box in getattr(result, "boxes", ()):
        normalized = box.label.strip().lower()
        if normalized in PERSONAL_AND_VEHICLE_CUE_LABELS:
            if normalized not in seen_classes:
                seen_classes.add(normalized)
                flagged_classes.append(normalized)
            if normalized not in pixel_classes_seen:
                x1, y1, x2, y2 = box.xyxy
                box_area = max(0.0, float(x2) - float(x1)) * max(
                    0.0, float(y2) - float(y1)
                )
                raw_fraction_sum += box_area

    contains_cues = len(flagged_classes) > 0
    flagged_fraction = min(1.0, max(0.0, round(raw_fraction_sum, 6)))
    raw_persisted = bool(result.raw_persisted)

    if contains_cues and raw_persisted:
        recommendation = (
            f"KVKK/GDPR WARNING: Raw image retention is active (raw_persisted=True) "
            f"while personal/vehicle cues were detected ({', '.join(flagged_classes)}; "
            f"{flagged_fraction * 100:.1f}% pixels). Do not retain or share raw imagery "
            "without face and license-plate anonymization and a verified KVKK/GDPR legal "
            "basis. Semantic segmentation is a coarse cue check, not a guaranteed PII scrubber."
        )
    elif contains_cues:
        recommendation = (
            f"KVKK/GDPR NOTICE: Personal/vehicle cues detected ({', '.join(flagged_classes)}; "
            f"{flagged_fraction * 100:.1f}% pixels) with raw_persisted=False. Do not retain "
            "or transmit raw imagery without face and license-plate anonymization and "
            "KVKK/GDPR legal review. Semantic segmentation is a cue check, not a guaranteed "
            "PII scrubber."
        )
    elif raw_persisted:
        recommendation = (
            "KVKK/GDPR WARNING: Raw image retention is active (raw_persisted=True). "
            "Even though no coarse personal/vehicle cues were flagged, do not retain raw "
            "imagery without face and license-plate anonymization and a verified KVKK/GDPR "
            "legal basis. Semantic segmentation is a cue check, not a guaranteed PII scrubber."
        )
    else:
        recommendation = (
            "KVKK/GDPR INFO: No coarse personal/vehicle cues flagged and raw_persisted=False "
            "(in-memory analysis only). Keep raw uploads unpersisted; never retain raw "
            "imagery without face and license-plate anonymization, because semantic "
            "segmentation is a cue check, not a guaranteed PII scrubber."
        )

    return PrivacyAuditSummary(
        contains_personal_or_vehicle_cues=contains_cues,
        flagged_classes=flagged_classes,
        flagged_pixel_fraction=flagged_fraction,
        raw_persisted=raw_persisted,
        privacy_recommendation=recommendation,
    )


def check_vision_license_compliance(
    provider_status: Mapping[str, Any],
) -> LicenseComplianceReport:
    """Classify research and commercial deployment eligibility from provider status_info()."""
    provider_name = str(provider_status.get("provider_name") or "unknown")
    model_id = str(provider_status.get("model_id") or "unknown")
    raw_license = provider_status.get("weight_license")
    weight_license = (
        str(raw_license).strip() if raw_license is not None else "UNKNOWN"
    )
    if not weight_license:
        weight_license = "UNKNOWN"
    is_mock = bool(provider_status.get("is_mock", False))
    reason = str(provider_status.get("reason") or "").strip().lower()
    license_upper = weight_license.upper()

    if license_upper == "DISABLED" or reason in {"read_only_demo", "research_disabled"}:
        policy_note = (
            "public read-only demo policy (ROBOTREADY_PUBLIC_DEMO=1)"
            if reason == "read_only_demo"
            else "server policy (ROBOTREADY_ALLOW_RESEARCH=0 or server disabled)"
        )
        return LicenseComplianceReport(
            provider_name=provider_name,
            model_id=model_id,
            weight_license=weight_license,
            is_mock=is_mock,
            research_eval_allowed=False,
            commercial_deployment_allowed=False,
            action_required_for_commercial=(
                f"Provider '{provider_name}' is currently disabled by {policy_note}. "
                "Enable inference under an explicit licensing review and verify permissive "
                "(MIT/Apache-2.0/BSD) weights before any commercial deployment."
            ),
        )

    if is_mock or "SIMULATED" in license_upper:
        return LicenseComplianceReport(
            provider_name=provider_name,
            model_id=model_id,
            weight_license=weight_license,
            is_mock=is_mock,
            research_eval_allowed=False,
            commercial_deployment_allowed=False,
            action_required_for_commercial=(
                "Simulated stub is for software unit tests only and cannot be used for "
                "research evaluation or commercial deployment. Replace with a real vision "
                "model using verified permissive weights (MIT/Apache-2.0/BSD)."
            ),
        )

    if "NONCOMMERCIAL" in license_upper or "NON-COMMERCIAL" in license_upper:
        return LicenseComplianceReport(
            provider_name=provider_name,
            model_id=model_id,
            weight_license=weight_license,
            is_mock=is_mock,
            research_eval_allowed=True,
            commercial_deployment_allowed=False,
            action_required_for_commercial=(
                "Commercial deployment is prohibited under the current non-commercial "
                "weights license. Swap checkpoint to MIT/Apache-2.0/BSD weights trained "
                "on Cityscapes-commercial or a permissively licensed street dataset before "
                "any commercial deployment."
            ),
        )

    if weight_license in PERMISSIVE_COMMERCIAL_LICENSES:
        return LicenseComplianceReport(
            provider_name=provider_name,
            model_id=model_id,
            weight_license=weight_license,
            is_mock=is_mock,
            research_eval_allowed=True,
            commercial_deployment_allowed=True,
            action_required_for_commercial=(
                f"Permissive license ({weight_license}) allows research and commercial "
                "deployment provided copyright attribution and license notices are "
                "retained (verify training-dataset terms and KVKK/GDPR privacy controls separately)."
            ),
        )

    return LicenseComplianceReport(
        provider_name=provider_name,
        model_id=model_id,
        weight_license=weight_license,
        is_mock=is_mock,
        research_eval_allowed=False,
        commercial_deployment_allowed=False,
        action_required_for_commercial=(
            f"Unknown or unverified weight license ('{weight_license}'): a formal "
            "legal/license audit is required before research evaluation or commercial "
            "deployment, or replace with MIT/Apache-2.0/BSD weights."
        ),
    )


def _validate_mask_array(mask: Any, name: str) -> np.ndarray:
    if not isinstance(mask, np.ndarray):
        raise ValueError(f"{name} must be a 2D integer numpy.ndarray.")
    if mask.ndim != 2:
        raise ValueError(f"{name} must be a 2D array, got {mask.ndim}D shape {mask.shape}.")
    if mask.size == 0 or mask.shape[0] <= 0 or mask.shape[1] <= 0:
        raise ValueError(f"{name} must have a non-empty 2D shape, got {mask.shape}.")
    if not np.issubdtype(mask.dtype, np.integer):
        raise ValueError(
            f"{name} must have an integer-compatible numpy dtype, got {mask.dtype}."
        )
    if mask.dtype == np.uint64 and int(mask.max()) > int(np.iinfo(np.int64).max):
        raise ValueError(f"{name} contains uint64 class IDs exceeding int64 range.")
    return mask.astype(np.int64, copy=False)


def evaluate_segmentation_masks(
    predicted_mask: np.ndarray,
    ground_truth_mask: np.ndarray,
    id2label: Mapping[int, str],
    ignore_index: int | None = None,
) -> SegmentationBenchmarkReport:
    """Deterministically compute pixel accuracy and per-class/mean IoU on 2D label masks."""
    pred = _validate_mask_array(predicted_mask, "predicted_mask")
    gt = _validate_mask_array(ground_truth_mask, "ground_truth_mask")

    if pred.shape != gt.shape:
        raise ValueError(
            f"Mask shapes must match identically: predicted_mask {pred.shape} != "
            f"ground_truth_mask {gt.shape}."
        )

    normalized_ignore: int | None = None
    if ignore_index is not None:
        if isinstance(ignore_index, bool) or not isinstance(
            ignore_index, (int, np.integer)
        ):
            raise ValueError("ignore_index must be an integer or None.")
        normalized_ignore = int(ignore_index)

    if normalized_ignore is not None:
        valid_mask = gt != normalized_ignore
    else:
        valid_mask = np.ones(gt.shape, dtype=bool)

    evaluated_pixels = int(np.count_nonzero(valid_mask))
    if evaluated_pixels == 0:
        return SegmentationBenchmarkReport(
            evaluated_pixels=0,
            pixel_accuracy=None,
            mean_iou=None,
            per_class_iou=[],
            ignore_index=normalized_ignore,
            evaluation_disclaimer=DEFAULT_SEGMENTATION_EVALUATION_DISCLAIMER,
        )

    pred_valid = pred[valid_mask]
    gt_valid = gt[valid_mask]

    correct_pixels = int(np.count_nonzero(pred_valid == gt_valid))
    pixel_accuracy = min(1.0, max(0.0, round(correct_pixels / evaluated_pixels, 8)))

    present_class_ids = sorted(
        {int(c) for c in np.unique(pred_valid).tolist()}
        | {int(c) for c in np.unique(gt_valid).tolist()}
    )

    per_class_iou: list[ClassIoUMetric] = []
    for cls_id in present_class_ids:
        pred_cls = pred_valid == cls_id
        gt_cls = gt_valid == cls_id
        intersection = int(np.count_nonzero(pred_cls & gt_cls))
        union = int(np.count_nonzero(pred_cls | gt_cls))
        if union <= 0:
            continue
        iou_val = min(1.0, max(0.0, round(intersection / union, 8)))
        label = id2label.get(cls_id, f"class_{cls_id}")
        per_class_iou.append(
            ClassIoUMetric(
                class_id=cls_id,
                label=label,
                intersection_pixels=intersection,
                union_pixels=union,
                iou=iou_val,
            )
        )

    mean_iou: float | None = None
    if per_class_iou:
        mean_val = sum(m.iou for m in per_class_iou if m.iou is not None) / len(
            per_class_iou
        )
        mean_iou = min(1.0, max(0.0, round(mean_val, 8)))

    return SegmentationBenchmarkReport(
        evaluated_pixels=evaluated_pixels,
        pixel_accuracy=pixel_accuracy,
        mean_iou=mean_iou,
        per_class_iou=per_class_iou,
        ignore_index=normalized_ignore,
        evaluation_disclaimer=DEFAULT_SEGMENTATION_EVALUATION_DISCLAIMER,
    )
