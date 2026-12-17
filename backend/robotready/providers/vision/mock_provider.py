"""Deterministic simulated vision stub for unit tests ONLY (M3).

Explicitly marked `is_mock=True`. Must NEVER be reported as real AI model
inference or empirical accuracy validation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from robotready.models import Evidence, EvidenceStatus, SourceType
from robotready.providers.vision.base import (
    DetectedClassSummary,
    VisionAnalysisResult,
    validate_image_bytes,
)


class MockVisionProvider:
    """Explicitly simulated offline vision provider for deterministic tests."""

    provider_name = "mock_simulated"
    is_mock = True

    def is_available(self) -> bool:
        return True

    def status_info(self) -> dict[str, Any]:
        return {
            "provider_name": self.provider_name,
            "available": True,
            "is_mock": True,
            "model_id": "mock-simulated-vision-v0",
            "model_revision": None,
            "weight_license": "SIMULATED-TEST-STUB-NO-MODEL",
            "note": "Simulated test stub only; not real neural network inference.",
        }

    def analyze_image_bytes(
        self,
        raw_bytes: bytes,
        *,
        source_reference: str = "upload://in-memory",
        license_id: str = "user-provided",
    ) -> VisionAnalysisResult:
        _, width, height, img_format = validate_image_bytes(raw_bytes)
        now = datetime.now(timezone.utc)
        ev_id = f"EV_VISION_MOCK_{uuid4().hex[:8]}"

        evidence = Evidence(
            id=ev_id,
            source_type=SourceType.SYNTHETIC,
            source_reference=source_reference,
            license_id=license_id,
            observed_at=None,
            ingested_at=now,
            method="simulated_vision_mock_not_a_model",
            confidence=None,
            confidence_basis=None,
            status=EvidenceStatus.ESTIMATED,
            notes=(
                "SIMULATED MOCK OUTPUT ONLY (not a real model). "
                "Metric width_m, slope_pct, and step_m remain null."
            ),
        )

        return VisionAnalysisResult(
            provider_name=self.provider_name,
            is_mock=True,
            model_id="mock-simulated-vision-v0",
            model_revision=None,
            weight_license="SIMULATED-TEST-STUB-NO-MODEL",
            image_width=width,
            image_height=height,
            image_format=img_format,
            inference_time_ms=0.0,
            detected_classes=[
                DetectedClassSummary(
                    label="sidewalk", pixel_fraction=0.35, mean_confidence=None
                ),
                DetectedClassSummary(
                    label="road", pixel_fraction=0.30, mean_confidence=None
                ),
            ],
            pedestrian_surface_cues=["sidewalk (simulated mock cue)"],
            potential_obstacle_cues=[],
            uncertainty_note=(
                "SIMULATED MOCK OUTPUT FOR DETERMINISTIC TESTS ONLY — NOT REAL MODEL INFERENCE. "
                "Metric width, slope, and step heights cannot be measured from monocular images."
            ),
            derived_evidence=[evidence],
            metric_dimensions_extracted={"width_m": None, "slope_pct": None, "step_m": None},
            raw_persisted=False,
        )
